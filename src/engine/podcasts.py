"""Storage and scheduling decisions for one-off podcast broadcasts."""
import asyncio
import hashlib
import logging
import subprocess
import json
import re
import time
import uuid
from pathlib import Path


class Podcasts:
    metadata_limits = {"title": 300, "artist": 300, "album": 300, "year": 4,
                       "genre": 100, "season": 4, "episode": 6, "description": 4000}

    def __init__(self, state_file, media_dir, write_json):
        self.state_file = Path(state_file)
        self.media_dir = Path(media_dir)
        self.write_json = write_json
        self.items = []
        self.load()

    def load(self):
        if self.state_file.exists():
            value = json.loads(self.state_file.read_text(encoding="utf-8"))
            if not isinstance(value, list):
                raise ValueError("Invalid podcast database")
            self.items = value
            # A crash during submission is ambiguous: never send it twice.
            for item in self.items:
                if item.get("status") == "dispatching":
                    item["status"] = "uncertain"
            self.save()

    def save(self):
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.write_json(self.state_file, self.items)

    def add(self, path, metadata):
        item = {"id": uuid.uuid4().hex, "path": str(path),
                **{key: metadata.get(key, "") for key in self.metadata_limits},
                "duration": metadata["duration"], "status": "draft", "scheduled_at": None}
        self.items.append(item)
        self.save()
        return item

    def get(self, item_id):
        return next((item for item in self.items if item["id"] == item_id), None)

    def edit(self, item, changes):
        if not changes or set(changes) - self.metadata_limits.keys():
            raise ValueError("Проверьте поля выпуска")
        updated = dict(item)
        for key, value in changes.items():
            if not isinstance(value, str) or len(value) > self.metadata_limits[key]:
                raise ValueError("Проверьте длину и формат полей")
            value = value.strip()
            if key != "description" and re.search(r"[\x00-\x1f\x7f\\]", value):
                raise ValueError("Уберите переносы строк и обратную косую черту")
            if key in ("year", "season", "episode") and value and not re.fullmatch(
                    r"[0-9]{4}" if key == "year" else r"[0-9]+", value):
                raise ValueError("Проверьте год, сезон и номер выпуска")
            updated[key] = value
        if not updated["title"] or not updated["artist"]:
            raise ValueError("Укажите название и автора")
        self.write_json(self.state_file, [updated if row is item else row for row in self.items])
        item.update(updated)

    def audio_path(self, item):
        path = Path(item["path"])
        if (path.parent.resolve() != self.media_dir.resolve() or path.is_symlink()
                or path.suffix.lower() not in (".mp3", ".ogg", ".m4a", ".wav", ".flac")):
            raise ValueError("Недопустимый путь к выпуску")
        return path

    def cover_path(self, item, embedded=False):
        if not re.fullmatch("[0-9a-f]{32}", item["id"]):
            raise ValueError("Недопустимый идентификатор")
        return self.media_dir / (item["id"] + (".embedded.jpg" if embedded else ".jpg"))

    @staticmethod
    def extract_image(path):
        # Only attached artwork, never a random video frame from the recording.
        probe = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file",
                                "-select_streams", "v", "-show_entries", "stream=index:stream_disposition=attached_pic",
                                "-of", "json", str(path)], capture_output=True, timeout=15)
        if probe.returncode:
            return None
        streams = json.loads(probe.stdout).get("streams", [])
        index = next((s["index"] for s in streams if s.get("disposition", {}).get("attached_pic")), None)
        if index is None:
            return None
        result = subprocess.run(["ffmpeg", "-v", "error", "-protocol_whitelist", "file", "-i", str(path),
                                 "-map", f"0:{index}", "-frames:v", "1", "-vf",
                                 "scale=600:600:force_original_aspect_ratio=decrease", "-c:v", "mjpeg",
                                 "-f", "image2pipe", "pipe:1"], capture_output=True, timeout=20)
        return result.stdout if not result.returncode and result.stdout.startswith(b"\xff\xd8") else None

    async def import_cover(self, item, directory):
        try:
            target = self.cover_path(item, True)
            if target.is_file() or item.get("cover_checked"):
                return
            image = await asyncio.to_thread(self.extract_image, self.audio_path(item))
            if self.get(item["id"]) is not item:
                return
            if image:
                target.write_bytes(image)
                if not self.cover_path(item).exists():
                    self.publish_cover(item, directory)
            item["cover_checked"] = True
            self.save()
        except (OSError, ValueError, subprocess.TimeoutExpired):
            logging.exception("Podcast artwork unavailable: %s", item["id"])

    def publish_cover(self, item, directory, image=None):
        original = self.cover_path(item)
        if image is not None:
            original.write_bytes(image)
        else:
            if not original.is_file():
                original = self.cover_path(item, True)
            if not original.is_file():
                return
            image = original.read_bytes()
        directory.mkdir(parents=True, exist_ok=True)
        for path in self.public_covers(item, directory):
            path.write_bytes(image)

    @staticmethod
    def public_covers(item, directory):
        artists = {item["artist"], re.split(r"[,;]", item["artist"], maxsplit=1)[0].strip()}
        for artist in artists:
            if artist:
                key = hashlib.md5(f"{artist} - {item['title']}".lower().encode("utf-8")).hexdigest()
                yield directory / (key + ".jpg")

    def clear_public_covers(self, item, directory):
        # Artist/title cache keys may also belong to other recordings.
        originals = [self.cover_path(item, embedded) for embedded in (False, True)]
        for path in self.public_covers(item, directory):
            if path.is_file() and not path.is_symlink() and any(
                    p.is_file() and not p.is_symlink() and p.read_bytes() == path.read_bytes()
                    for p in originals):
                path.unlink()

    def remove(self, item, directory):
        if item["status"] not in ("draft", "played", "scheduled", "missed"):
            raise ValueError("Выпуск уже передан на воспроизведение")
        audio = self.audio_path(item)
        if any(row is not item and row["path"] == item["path"] for row in self.items):
            raise ValueError("Аудиофайл используется другим выпуском")
        self.clear_public_covers(item, directory)
        for path in (self.cover_path(item), self.cover_path(item, True), audio):
            path.unlink(missing_ok=True)
        remaining = [row for row in self.items if row is not item]
        self.write_json(self.state_file, remaining)
        self.items = remaining

    def play_now(self, item, controller):
        if (item["status"] not in ("draft", "scheduled", "played", "missed")
                or controller.current_on_air_path == item["path"]
                or any(row["status"] in ("dispatching", "queued", "uncertain") for row in self.items)
                or controller.has_pending_priority() or controller.has_pending_jingle()):
            raise ValueError("Уже есть выпуск или вставка на воспроизведение")
        if not self.audio_path(item).is_file():
            raise ValueError("Файл выпуска не найден")
        before = item.copy()
        item.update(status="dispatching", scheduled_at=None)
        self.save()
        rid = controller.push_priority(item["path"], artist=item["artist"], title=item["title"],
                                       album=item["album"], wait_ready=True)
        if not rid:
            if controller.track_delete_guard(item["path"]) is True:
                item.update(before)
            else:
                item["status"] = "uncertain"
            self.save()
            raise ValueError("Не удалось подтвердить запуск. Проверьте эфир")
        item["status"] = "queued"
        self.save()
        active = controller.send_telnet("request.on_air")
        if rid in active.split():
            return True
        if active.startswith("ERROR") or active.splitlines()[-1:] != ["END"]:
            return False
        if 'status="ready"' not in controller.send_telnet(f"request.metadata {rid}"):
            return False
        return controller.skip()

    def schedule(self, item_id, timestamp, now=None):
        item = self.get(item_id)
        now = time.time() if now is None else now
        if not item or item["status"] not in ("draft", "scheduled", "missed", "played"):
            raise ValueError("Подкаст нельзя запланировать")
        timestamp = float(timestamp)
        if not now + 10 <= timestamp <= now + 3 * 366 * 86400:
            raise ValueError("Выберите дату и время в будущем")
        end = timestamp + max(1, item["duration"])
        for other in self.items:
            if other is item or other["status"] != "scheduled":
                continue
            start = other["scheduled_at"]
            if start < end and timestamp < start + max(1, other["duration"]):
                raise ValueError("В это время уже запланирован выпуск: " + other["title"])
        if item["status"] == "played" and not item.get("played_at"):
            item["played_at"] = item.get("scheduled_at")
        item.update(status="scheduled", scheduled_at=timestamp)
        self.save()

    def cancel(self, item_id):
        item = self.get(item_id)
        if not item or item["status"] != "scheduled":
            raise ValueError("Расписание уже нельзя отменить")
        item.update(status="played" if item.get("played_at") else "draft", scheduled_at=None)
        self.save()

    def dispatch_due(self, controller, current_path, now=None):
        now = time.time() if now is None else now
        for item in self.items:
            if item["status"] == "queued" and current_path == item["path"]:
                item.update(status="played", played_at=now, scheduled_at=None)
                self.save()
        if any(item["status"] in ("dispatching", "queued", "uncertain") for item in self.items):
            return
        due = sorted((x for x in self.items if x["status"] == "scheduled" and x["scheduled_at"] <= now),
                     key=lambda x: x["scheduled_at"])
        if not due:
            return
        item = due[0]
        if now - item["scheduled_at"] > 3600 or not Path(item["path"]).is_file():
            item["status"] = "missed"
            self.save()
            return
        if controller.has_pending_priority():
            return
        item["status"] = "dispatching"
        self.save()
        rid = controller.push_priority(item["path"], artist=item["artist"], title=item["title"], album=item["album"])
        item["status"] = "queued" if rid else "uncertain"
        self.save()

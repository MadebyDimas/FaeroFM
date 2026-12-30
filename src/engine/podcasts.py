"""Storage and scheduling decisions for one-off podcast broadcasts."""
import hashlib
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

    def publish_cover(self, item, directory, image=None):
        original = self.media_dir / (item["id"] + ".jpg")
        if image is not None:
            original.write_bytes(image)
        elif original.is_file():
            image = original.read_bytes()
        else:
            return
        directory.mkdir(parents=True, exist_ok=True)
        artists = {item["artist"], re.split(r"[,;]", item["artist"], maxsplit=1)[0].strip()}
        for artist in artists:
            if artist:
                key = hashlib.md5(f"{artist} - {item['title']}".lower().encode("utf-8")).hexdigest()
                (directory / (key + ".jpg")).write_bytes(image)

    def schedule(self, item_id, timestamp, now=None):
        item = self.get(item_id)
        now = time.time() if now is None else now
        if not item or item["status"] not in ("draft", "scheduled", "missed", "played"):
            raise ValueError("Подкаст нельзя запланировать")
        timestamp = float(timestamp)
        if not now + 10 <= timestamp <= now + 3 * 366 * 86400:
            raise ValueError("Выберите дату и время в будущем")
        item.update(status="scheduled", scheduled_at=timestamp)
        self.save()

    def cancel(self, item_id):
        item = self.get(item_id)
        if not item or item["status"] != "scheduled":
            raise ValueError("Расписание уже нельзя отменить")
        item.update(status="draft", scheduled_at=None)
        self.save()

    def dispatch_due(self, controller, current_path, now=None):
        now = time.time() if now is None else now
        for item in self.items:
            if item["status"] == "queued" and current_path == item["path"]:
                item["status"] = "played"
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

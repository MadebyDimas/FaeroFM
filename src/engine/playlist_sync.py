"""Scheduled YouTube playlist import; no work is scheduled until enabled."""
import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path
import pwd
import re
import signal
import shutil
import importlib.util
import sys
import tempfile
import unicodedata
from datetime import datetime
from urllib.parse import parse_qs, urlsplit


VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
PLAYLIST_ID = re.compile(r"^[A-Za-z0-9_-]{8,100}$")
TIME = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
MAX_PER_RUN = 20


def playlist_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError("Укажите ссылку на плейлист YouTube")
    p = urlsplit(value.strip())
    if (p.scheme != "https" or p.hostname not in ("youtube.com", "www.youtube.com", "music.youtube.com")
            or p.username or p.password or p.port not in (None, 443) or p.path != "/playlist"):
        raise ValueError("Нужна ссылка на плейлист YouTube или YouTube Music")
    ids = parse_qs(p.query).get("list", [])
    if len(ids) != 1 or not PLAYLIST_ID.fullmatch(ids[0]):
        raise ValueError("Некорректный идентификатор плейлиста")
    return "https://www.youtube.com/playlist?list=" + ids[0]


def normalize(value):
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    value = re.sub(r"\[(?:official|official video|official music video|official audio|lyrics|lyric video|audio|video)\]|\((?:official|official video|official music video|official audio|lyrics|lyric video|audio|video)\)", " ", value)
    return "".join(ch for ch in value if ch.isalnum())


def library_keys(tracks):
    keys = set()
    station = (os.getenv("FM_NAME") or "FaeroFM").casefold()
    for track in tracks:
        artist = str(track.get("artist") or "").strip()
        title = str(track.get("title") or "").strip()
        if artist and title and artist.casefold() != station:
            keys.add(normalize(artist + " " + title))
            keys.add(normalize(title + " " + artist))
        name = Path(str(track.get("filename") or "")).stem
        if " - " in name:
            keys.add(normalize(name))
    keys.discard("")
    return keys


def library_titles(tracks):
    return {normalize(track.get("title")) for track in tracks if track.get("title")}

def confidently_in_library(entry, track):
    """Skip only when title and artist match, or the full artist-title matches."""
    title = str(entry.get("title") or "")
    if not normalize(title):
        return False
    if normalize(title) in library_keys([track]):
        return True
    track_title = str(track.get("title") or "")
    artists = re.split(r"[,;]", str(track.get("artist") or ""))
    if any(normalize(title) == normalize(artist + " " + track_title) for artist in artists if artist.strip() and track_title):
        return True
    if normalize(title) != normalize(track.get("title")):
        return False
    source = str(entry.get("artist") or entry.get("uploader") or "").strip()
    source = re.sub(r"\s*-\s*topic\s*$", "", source, flags=re.I)
    return bool(normalize(source)) and any(normalize(source) == normalize(artist) for artist in artists)


def download_error(stderr):
    raw = stderr.decode("utf-8", errors="replace")
    text = raw.casefold()
    if "music premium" in text:
        return "Трек доступен только с YouTube Music Premium"
    if "429" in text or "too many requests" in text:
        return "YouTube ограничил частоту запросов"
    if "sign in" in text or "login" in text or "confirm you’re not a bot" in text:
        return "YouTube требует подтверждение или вход"
    if "unavailable" in text or "private video" in text:
        return "Видео недоступно или закрыто"
    if "timed out" in text or "network is unreachable" in text:
        return "Ошибка сети или истекло время ожидания"
    for line in reversed(raw.splitlines()):
        if "ERROR:" in line:
            detail = line.split("ERROR:", 1)[1].strip()
            detail = re.sub(r"https?://\S+", "[ссылка]", detail)
            detail = re.sub(r"/(?:[^\s/]+/)+[^\s]*", "[путь]", detail)
            detail = re.sub(r"[\x00-\x1f\x7f]", " ", detail).strip()
            if detail:
                return "Не удалось скачать: " + detail[:180]
    return "Не удалось скачать трек; точная причина неизвестна"


def install_audio(audio, music_dir, destination):
    fd, temporary = tempfile.mkstemp(prefix=".playlist-", suffix=".part", dir=music_dir)
    try:
        with os.fdopen(fd, "wb") as target, audio.open("rb") as source:
            shutil.copyfileobj(source, target)
            target.flush()
            os.fsync(target.fileno())
        os.chmod(temporary, 0o644)
        try:
            os.link(temporary, destination)
        except FileExistsError:
            return False
        directory_fd = os.open(music_dir, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        return True
    finally:
        os.unlink(temporary)


class PlaylistSync:
    def __init__(self, data_dir, music_dir, get_library):
        self.directory = Path(data_dir) / "playlist-sync"
        self.music_dir = Path(music_dir)
        self.get_library = get_library
        self.config = {"url": "", "times": ["03:00"], "enabled": False, "max_per_run": MAX_PER_RUN}
        self.state = {"processed": {}, "last_slots": {}, "message": "Ожидание", "review": []}
        self.task = None
        self.process = None
        self.load()
        if str(self.state.get("message", "")).startswith(("Загрузка:", "Проверка плейлиста")):
            self.state["message"] = "Предыдущая загрузка была прервана. Запустите проверку ещё раз."

    def load(self):
        for name in ("config", "state"):
            path = self.directory / (name + ".json")
            if path.exists():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if not isinstance(data, dict):
                        raise ValueError("Некорректные данные автозагрузки")
                    if name == "config":
                        url = data.get("url", "")
                        times = data.get("times")
                        enabled = data.get("enabled")
                        max_per_run = data.get("max_per_run", MAX_PER_RUN)
                        if url:
                            url = playlist_url(url)
                        if (not isinstance(times, list) or not 1 <= len(times) <= 1440
                                or not all(isinstance(t, str) and TIME.fullmatch(t) for t in times)
                                or not isinstance(enabled, bool) or (enabled and not url)
                                or type(max_per_run) is not int or not 1 <= max_per_run <= 1000):
                            raise ValueError("Некорректные настройки автозагрузки")
                        data = {"url": url, "times": times, "enabled": enabled, "max_per_run": max_per_run}
                    elif (not isinstance(data.get("processed", {}), dict)
                          or not isinstance(data.get("last_slots", {}), dict)
                          or not isinstance(data.get("review", []), list)):
                        raise ValueError("Некорректная история автозагрузки")
                    getattr(self, name).update(data)
                except (OSError, ValueError, TypeError):
                    logging.exception("Cannot load playlist sync %s", name)
                    self.config["enabled"] = False
                    self.state["message"] = "Ошибка чтения данных автозагрузки; расписание выключено."
                    break

    def save(self, name):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, path = tempfile.mkstemp(prefix=".sync-", dir=self.directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(getattr(self, name), f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(path, self.directory / (name + ".json"))
            directory_fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            if os.path.exists(path):
                os.unlink(path)

    def update_config(self, data):
        url = playlist_url(data.get("url", ""))
        times = data.get("times")
        if not isinstance(times, list) or not 1 <= len(times) <= 1440 or not all(isinstance(t, str) and TIME.fullmatch(t) for t in times):
            raise ValueError("Укажите хотя бы одно время в формате ЧЧ:ММ")
        if not isinstance(data.get("enabled"), bool):
            raise ValueError("Некорректное состояние расписания")
        max_per_run = data.get("max_per_run", self.config.get("max_per_run", MAX_PER_RUN))
        if type(max_per_run) is not int or not 1 <= max_per_run <= 1000:
            raise ValueError("Количество треков должно быть целым числом от 1 до 1000")
        old = self.config
        self.config = {"url": url, "times": sorted(set(times)), "enabled": data["enabled"], "max_per_run": max_per_run}
        try:
            self.save("config")
        except OSError:
            self.config = old
            raise
        return self.status()

    def status(self):
        return {"config": self.config, "running": self.task is not None and not self.task.done(),
                "message": self.state.get("message", "Ожидание"),
                "last_run": self.state.get("last_run"), "processed": len(self.state.get("processed", {})),
                "review": self.state.get("review", []),
                "history": self.state.get("history", []),
                "last_error": self.state.get("last_error", "")}

    def record_event(self, kind, title="", message=""):
        events = self.state.setdefault("history", [])
        events.insert(0, {"time": datetime.now().astimezone().isoformat(timespec="seconds"),
                          "kind": kind, "title": title[:200], "message": message[:250]})
        del events[200:]

    def duplicate_list(self):
        return [{key: pair[key] for key in ("id", "title", "existing_title")}
                for pair in self.state.get("duplicates", {}).values()
                if not pair.get("resolved")]

    def add_duplicate(self, video_id, title, track):
        path = track.get("path")
        if not path:
            return
        key = hashlib.sha256((video_id + "\0" + path).encode()).hexdigest()
        pairs = self.state.setdefault("duplicates", {})
        if key not in pairs:
            pairs[key] = {
                "id": key, "video_id": video_id, "title": title,
                "existing_path": path,
                "existing_title": str(track.get("text") or track.get("title") or Path(path).name),
                "resolved": False,
            }

    def resolve_duplicate(self, key, choice, delete_track):
        pair = self.state.get("duplicates", {}).get(key)
        if not pair or pair.get("resolved"):
            raise ValueError("Пара не найдена или уже проверена")
        if choice not in ("existing", "downloaded", "both"):
            raise ValueError("Некорректный выбор")
        if choice != "both":
            path = (pair["existing_path"] if choice == "existing" else
                    str(self.music_dir / ("youtube-" + pair["video_id"] + ".mp3")))
            name = Path(path).name
            marked_id = None
            old_value = None
            if name.startswith("youtube-") and name.endswith(".mp3"):
                video_id = name[8:-4]
                if VIDEO_ID.fullmatch(video_id):
                    processed = self.state.setdefault("processed", {})
                    marked_id, old_value = video_id, processed.get(video_id)
                    processed[video_id] = "removed_by_user"
                    self.save("state")
            try:
                delete_track(path)
            except Exception:
                if marked_id:
                    if old_value is None:
                        processed.pop(marked_id, None)
                    else:
                        processed[marked_id] = old_value
                    self.save("state")
                raise
            for other in self.state.get("duplicates", {}).values():
                other_download = str(self.music_dir / ("youtube-" + other["video_id"] + ".mp3"))
                if path in (other.get("existing_path"), other_download):
                    other["resolved"] = True
                    other["choice"] = "file_removed"
        pair["resolved"] = True
        pair["choice"] = choice
        self.save("state")

    async def command(self, args, stage, timeout, playlist=False):
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(stage), "LC_ALL": "C.UTF-8",
               "XDG_CONFIG_HOME": str(stage), "XDG_CACHE_HOME": str(stage),
               "PYTHONPATH": str(stage / "vendor"), "PYTHONNOUSERSITE": "1"}
        options = {}
        if os.geteuid() == 0:
            account = pwd.getpwnam("nobody")
            options = {"user": account.pw_uid, "group": account.pw_gid, "extra_groups": []}
        self.process = await asyncio.create_subprocess_exec(
            *args, cwd=stage, env=env, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL if playlist else asyncio.subprocess.PIPE,
            start_new_session=True, limit=2 * 1024 * 1024, **options)
        try:
            if playlist:
                async def read_playlist():
                    entries = []
                    async for line in self.process.stdout:
                        item = json.loads(line)
                        if not isinstance(item, dict):
                            raise ValueError("Некорректный элемент плейлиста")
                        entries.append({"id": item.get("id"), "title": item.get("title"),
                                        "artist": item.get("artist"), "uploader": item.get("uploader")})
                    await self.process.wait()
                    return self.process.returncode, entries, b""
                return await asyncio.wait_for(read_playlist(), timeout)
            stdout, stderr = await asyncio.wait_for(self.process.communicate(), timeout)
            return self.process.returncode, stdout, stderr
        except BaseException:
            if self.process.returncode is None:
                try:
                    os.killpg(self.process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                await self.process.wait()
            raise
        finally:
            self.process = None

    def start(self, url=None, full=False):
        if url is None and not self.config.get("url"):
            raise ValueError("Сначала сохраните ссылку на плейлист")
        selected_url = playlist_url(url if url is not None else self.config["url"])
        if self.task and not self.task.done():
            raise ValueError("Загрузка уже выполняется")
        self.task = asyncio.create_task(self.run(selected_url, full=full, max_per_run=self.config["max_per_run"]))

    async def run(self, url=None, full=False, max_per_run=None):
        selected_url = playlist_url(url if url is not None else self.config["url"])
        limit = self.config["max_per_run"] if max_per_run is None else max_per_run
        self.state["message"] = "Проверка плейлиста"
        self.state["last_run"] = datetime.now().astimezone().isoformat(timespec="seconds")
        self.state["review"] = []
        downloaded = skipped = uncertain = unavailable = failed = 0
        current_title = ""
        try:
            self.save("state")
            package = importlib.util.find_spec("yt_dlp")
            ffprobe = shutil.which("ffprobe")
            if not package or not package.origin or not ffprobe or not shutil.which("ffmpeg"):
                raise RuntimeError("Нужны yt-dlp, ffmpeg и ffprobe")
            with tempfile.TemporaryDirectory(prefix="faerofm-playlist-") as temp:
                stage = Path(temp)
                if os.geteuid() == 0:
                    account = pwd.getpwnam("nobody")
                    os.chown(stage, account.pw_uid, account.pw_gid)
                vendor = stage / "vendor"
                vendor.mkdir(mode=0o755)
                os.chmod(vendor, 0o755)
                shutil.copytree(Path(package.origin).parent, vendor / "yt_dlp",
                                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
                common = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-plugin-dirs", "--no-cache-dir",
                          "--no-cookies", "--no-warnings", "--retries", "1",
                          "--socket-timeout", "20", "--sleep-requests", "1"]
                code, entries, err = await self.command(common + [
                    "--flat-playlist", "--dump-json", "--lazy-playlist",
                    selected_url], stage, 600, playlist=True)
                if code != 0:
                    raise RuntimeError("Не удалось прочитать плейлист; проверьте доступ и ограничения YouTube")
                if not isinstance(entries, list):
                    raise RuntimeError("YouTube не вернул список треков")
                library = self.get_library()
                processed = self.state.setdefault("processed", {})
                for entry in entries:
                    if not full and downloaded >= limit:
                        break
                    if not isinstance(entry, dict):
                        continue
                    video_id, title = entry.get("id"), str(entry.get("title") or "")
                    if not isinstance(video_id, str) or not VIDEO_ID.fullmatch(video_id) or not title:
                        uncertain += 1
                        continue
                    destination = self.music_dir / ("youtube-" + video_id + ".mp3")
                    if destination.exists() or processed.get(video_id) in ("removed_by_user", "premium_only"):
                        skipped += 1
                        continue
                    if any(confidently_in_library(entry, track) for track in library):
                        skipped += 1
                        continue
                    current_title = title
                    matches = [track for track in library
                               if normalize(title) in library_keys([track])
                               or normalize(title) in library_titles([track])]
                    if shutil.disk_usage(self.music_dir).free < 1024 ** 3:
                        raise RuntimeError("Недостаточно свободного места: требуется не менее 1 ГБ")
                    self.state["message"] = "Загрузка: " + title[:150]
                    self.save("state")
                    command = common + [
                        "--no-playlist", "--no-progress", "--no-overwrites", "--max-filesize", "150M",
                        "--extract-audio", "--audio-format", "mp3", "--audio-quality", "192K",
                        "--embed-metadata", "--output", str(stage / (video_id + ".%(ext)s")),
                        "https://www.youtube.com/watch?v=" + video_id]
                    audio = stage / (video_id + ".mp3")
                    for attempt in range(2):
                        result, _, download_stderr = await self.command(command, stage, 900)
                        if result == 0 and audio.is_file() and not audio.is_symlink():
                            break
                        reason = download_error(download_stderr)
                        if "music premium" in download_stderr.decode("utf-8", errors="replace").casefold() or "ограничил частоту" in reason:
                            break
                        if attempt == 0:
                            for temporary in stage.glob(video_id + ".*"):
                                if temporary.is_file() or temporary.is_symlink():
                                    temporary.unlink()
                            await asyncio.sleep(2)
                    if result != 0 or not audio.is_file() or audio.is_symlink():
                        reason = download_error(download_stderr)
                        if result != 0 and "music premium" in download_stderr.decode("utf-8", errors="replace").casefold():
                            unavailable += 1
                            processed[video_id] = "premium_only"
                            self.record_event("error", title, reason)
                            self.save("state")
                            current_title = ""
                            continue
                        if "ограничил частоту" in reason or "подтверждение или вход" in reason:
                            raise RuntimeError(reason)
                        failed += 1
                        self.record_event("error", title, reason)
                        self.save("state")
                        current_title = ""
                        continue
                    result, probe, _ = await self.command([ffprobe, "-v", "error", "-select_streams", "a:0",
                        "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(audio)], stage, 30)
                    if result != 0 or b"audio" not in probe:
                        raise RuntimeError("Скачанный файл не прошёл проверку аудио")
                    transfer = asyncio.create_task(asyncio.to_thread(
                        install_audio, audio, self.music_dir, destination))
                    try:
                        installed = await asyncio.shield(transfer)
                    except asyncio.CancelledError:
                        await transfer
                        raise
                    if not installed:
                        skipped += 1
                        continue
                    processed[video_id] = "downloaded"
                    self.record_event("downloaded", title)
                    for match in matches:
                        self.add_duplicate(video_id, title, match)
                    self.save("state")
                    library.append({"path": str(destination), "filename": destination.name,
                                    "title": title, "text": title})
                    audio.unlink()
                    downloaded += 1
                    current_title = ""
                    await asyncio.sleep(5)
                self.state["message"] = f"Готово: загружено {downloaded}, пропущено {skipped}, не распознано {uncertain}."
                if unavailable:
                    self.state["message"] += f" Недоступно без Music Premium: {unavailable}."
                if failed:
                    self.state["message"] += f" Не удалось загрузить: {failed}; подробности в истории."
                self.state["last_error"] = self.state["message"] if failed else ""
                if not full and downloaded >= limit:
                    self.state["message"] += " Лимит за запуск; остальные будут проверены при следующем запуске."
        except asyncio.CancelledError:
            self.state["message"] = "Загрузка прервана"
            raise
        except Exception as exc:
            logging.exception("Playlist sync failed")
            self.state["message"] = str(exc)[:250]
            self.state["last_error"] = str(exc)[:250]
            self.record_event("error", current_title, self.state["last_error"])
        finally:
            try:
                self.save("state")
            except OSError:
                logging.exception("Cannot save playlist sync state")
                self.config["enabled"] = False
                self.state["message"] = "Ошибка сохранения состояния; расписание выключено."

    async def scheduler(self):
        while True:
            now = datetime.now().astimezone()
            slot = now.strftime("%H:%M")
            day = now.strftime("%Y-%m-%d")
            if self.config.get("enabled") and slot in self.config.get("times", []):
                if self.state.setdefault("last_slots", {}).get(slot) != day and not (self.task and not self.task.done()):
                    try:
                        self.state["last_slots"][slot] = day
                        self.save("state")
                        self.start()
                    except (ValueError, OSError):
                        self.config["enabled"] = False
                        self.state["message"] = "Не удалось запустить проверку; расписание выключено."
                        logging.exception("Cannot start scheduled playlist sync")
            await asyncio.sleep(20)

    async def stop(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

"""Storage and scheduling decisions for one-off podcast broadcasts."""
import json
import time
import uuid
from pathlib import Path


class Podcasts:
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
        item = {"id": uuid.uuid4().hex, "path": str(path), "title": metadata["title"],
                "artist": metadata["artist"], "album": metadata["album"],
                "duration": metadata["duration"], "status": "draft", "scheduled_at": None}
        self.items.append(item)
        self.save()
        return item

    def get(self, item_id):
        return next((item for item in self.items if item["id"] == item_id), None)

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

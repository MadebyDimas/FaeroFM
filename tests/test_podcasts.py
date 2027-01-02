import asyncio
import json
import ast
import hashlib
import re
import subprocess
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock

from aiohttp import FormData, web
from aiohttp.test_utils import TestClient, TestServer
from mutagen import File as MutagenFile
from podcasts import Podcasts


class PodcastTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = self.root / "episode.mp3"
        self.path.write_bytes(b"audio")
        self.store = Podcasts(self.root / "state.json", self.root, self.write)
        self.episode = self.store.add(self.path, {"title": "Тест", "artist": "Автор", "album": "", "duration": 3600})

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def write(path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    def test_schedule_dispatch_once_and_mark_started(self):
        self.store.schedule(self.episode["id"], 2000, now=1000)
        controller = Mock()
        controller.has_pending_priority.return_value = False
        controller.push_priority.return_value = "123"
        self.store.dispatch_due(controller, "/current", now=1999)
        controller.push_priority.assert_not_called()
        self.store.dispatch_due(controller, "/current", now=2000)
        self.store.dispatch_due(controller, "/current", now=2001)
        controller.push_priority.assert_called_once()
        self.assertEqual(self.episode["status"], "queued")
        self.store.dispatch_due(controller, str(self.path), now=2002)
        self.assertEqual(self.episode["status"], "played")
        self.assertIsNone(self.episode["scheduled_at"])
        self.store.schedule(self.episode["id"], 3000, now=2100)
        self.store.cancel(self.episode["id"])
        self.assertEqual(self.episode["status"], "played")

    def test_calendar_prevents_overlap_but_accepts_adjacent_slots(self):
        other = self.store.add(self.root / "next.mp3", {"title": "Next", "duration": 120})
        self.store.schedule(self.episode["id"], 2000, now=1000)
        for at in (1881, 2000, 5599):
            with self.assertRaisesRegex(ValueError, "запланирован"):
                self.store.schedule(other["id"], at, now=1000)
        self.store.schedule(other["id"], 5600, now=1000)
        self.store.schedule(other["id"], 1880, now=1000)
        self.assertEqual(other["scheduled_at"], 1880)

    def test_immediate_play_is_not_submitted_twice(self):
        controller = Mock(current_on_air_path="song")
        controller.has_pending_priority.return_value = False
        controller.has_pending_jingle.return_value = False
        controller.push_priority.return_value = "42"
        controller.send_telnet.side_effect = ["12\nEND\n", 'status="ready"\nEND\n']
        controller.skip.return_value = True
        self.store.schedule(self.episode["id"], 2000, now=1000)
        self.assertTrue(self.store.play_now(self.episode, controller))
        self.assertIsNone(self.episode["scheduled_at"])
        with self.assertRaises(ValueError):
            self.store.play_now(self.episode, controller)
        with self.assertRaises(ValueError):
            self.store.remove(self.episode, self.root / "covers")
        controller.push_priority.assert_called_once()
        controller.skip.assert_called_once()

    def test_remove_permanently_deletes_audio_and_both_covers(self):
        for embedded in [True, False]:
            self.store.cover_path(self.episode, embedded).write_bytes(b'cover')
        directory = self.root / "covers"
        self.store.publish_cover(self.episode, directory)
        self.store.remove(self.episode, directory)
        self.assertFalse((self.root / '.trash').exists())
        self.assertFalse(list(self.root.rglob("*.jpg")))
        self.assertFalse(self.path.exists())
        self.assertEqual(json.loads(self.store.state_file.read_text()), [])

    def test_ambiguous_dispatch_is_never_repeated(self):
        self.store.schedule(self.episode["id"], 2000, now=1000)
        self.episode["status"] = "dispatching"
        self.store.save()
        loaded = Podcasts(self.root / "state.json", self.root, self.write)
        controller = Mock()
        loaded.dispatch_due(controller, "", now=2001)
        self.assertEqual(loaded.items[0]["status"], "uncertain")
        controller.push_priority.assert_not_called()

    def test_missed_or_missing_is_not_sent(self):
        self.store.schedule(self.episode["id"], 2000, now=1000)
        controller = Mock()
        self.store.dispatch_due(controller, "", now=5601)
        self.assertEqual(self.episode["status"], "missed")
        controller.push_priority.assert_not_called()

    def test_existing_priority_waits(self):
        self.store.schedule(self.episode["id"], 2000, now=1000)
        controller = Mock()
        controller.has_pending_priority.return_value = True
        self.store.dispatch_due(controller, "", now=2000)
        self.assertEqual(self.episode["status"], "scheduled")
        controller.push_priority.assert_not_called()

class PodcastApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_upload_metadata_cover_and_schedule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio, image = root / "source.mp3", root / "picture.png"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1",
                            "-metadata", "title=Episode", "-metadata", "artist=Presenter", str(audio)], check=True)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=64x64",
                            "-frames:v", "1", "-threads", "1", str(image)], check=True)
            self.assertIsNone(Podcasts.extract_image(audio))
            tagged = root / "tagged.mp3"
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-i", str(image),
                            "-map", "0:a", "-map", "1:v", "-c", "copy", "-disposition:v",
                            "attached_pic", str(tagged)], check=True)
            podcasts = Podcasts(root / "state.json", root / "media", PodcastTests.write)
            tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8"))
            names = {"receive_audio_upload", "handle_podcast_upload", "handle_podcast_cover",
                     "handle_podcast_schedule", "handle_podcast_metadata"}
            nodes = [node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name in names]
            namespace = {"STATION": "FaeroFM", "web": web, "podcasts": podcasts, "radio": Mock(current_on_air_path=None),
                         "PODCASTS_DIR": root / "media",
                         "SITE_COVERS_DIR": root / "covers", "MutagenFile": MutagenFile,
                         "Path": Path, "re": re, "uuid": uuid, "subprocess": subprocess,
                         "tempfile": tempfile, "hashlib": hashlib, "asyncio": asyncio}
            exec(compile(ast.Module(body=nodes, type_ignores=[]), "server.py", "exec"), namespace)
            app = web.Application(client_max_size=10 * 1024 * 1024)
            app.router.add_post("/upload", namespace["handle_podcast_upload"])
            app.router.add_post("/cover/{id}", namespace["handle_podcast_cover"])
            app.router.add_post("/schedule", namespace["handle_podcast_schedule"])
            app.router.add_post("/metadata/{id}", namespace["handle_podcast_metadata"])
            async with TestClient(TestServer(app)) as client:
                body = FormData()
                body.add_field("file", tagged.read_bytes(), filename="episode.mp3")
                response = await client.post("/upload", data=body)
                self.assertEqual(response.status, 200)
                item_id = (await response.json())["id"]
                item = podcasts.get(item_id)
                self.assertEqual((item["artist"], item["title"]), ("Presenter", "Episode"))
                self.assertGreater(item["duration"], 0)
                embedded = podcasts.cover_path(item, True).read_bytes()
                self.assertTrue(embedded.startswith(b"\xff\xd8"))
                self.assertFalse(podcasts.cover_path(item).exists())
                self.assertEqual(next((root / "covers").glob("*.jpg")).read_bytes(), embedded)
                body = FormData()
                body.add_field("file", image.read_bytes(), filename="picture.png")
                response = await client.post("/cover/" + item_id, data=body)
                self.assertEqual(response.status, 200)
                self.assertTrue(list((root / "covers").glob("*.jpg")))
                self.assertEqual(podcasts.cover_path(item, True).read_bytes(), embedded)
                response = await client.post("/schedule", json={"id": item_id, "scheduled_at": time.time() + 120})
                self.assertEqual(response.status, 200)
                self.assertEqual(item["status"], "scheduled")
                url = "/metadata/" + item_id
                for changes in ({"path": "other"}, {"artist": " "}, {"year": "20"}, {"title": "a\nb"}):
                    self.assertEqual((await client.post(url, json=changes)).status, 400)
                fields = dict(title="Пилот", artist="Автор", album="Радио", year="2026",
                              genre="Интервью", episode="2", season="1", description="Тема\nГости")
                self.assertEqual((await client.post(url, json=fields)).status, 200)
                saved = Podcasts(root / "state.json", root / "media", PodcastTests.write)
                episode = saved.get(item_id)
                self.assertEqual({k: episode[k] for k in fields}, fields)
                key = hashlib.md5("автор - пилот".encode()).hexdigest()
                self.assertEqual((root / "covers" / (key + ".jpg")).read_bytes(),
                                 (root / "media" / (item_id + ".jpg")).read_bytes())
                controller = Mock()
                controller.has_pending_priority.return_value = False
                saved.dispatch_due(controller, "", now=episode["scheduled_at"])
                controller.push_priority.assert_called_once_with(item["path"], artist="Автор", title="Пилот", album="Радио")
                item["status"] = "queued"
                self.assertEqual((await client.post(url, json=fields)).status, 409)


if __name__ == "__main__":
    unittest.main()

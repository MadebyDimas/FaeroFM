import asyncio
import ast
import json
from pathlib import Path
import sys
import tempfile
import unittest
import os
import uuid
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from playlist_sync import PlaylistSync, confidently_in_library, download_error, library_keys, normalize, playlist_url


class PlaylistValidationTests(unittest.TestCase):
    def test_corrupt_state_disables_schedule_without_breaking_panel_startup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            state_dir = root / "playlist-sync"
            state_dir.mkdir()
            config = {"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                      "times": ["03:00"], "enabled": True}
            (state_dir / "config.json").write_text(json.dumps(config))
            (state_dir / "state.json").write_text("{broken")
            with self.assertLogs(level="ERROR"):
                sync = PlaylistSync(root, root, lambda: [])
            self.assertFalse(sync.config["enabled"])
            self.assertIn("расписание выключено", sync.state["message"])
            self.assertEqual((state_dir / "state.json").read_text(), "{broken")

    def test_config_write_failure_does_not_enable_schedule(self):
        with tempfile.TemporaryDirectory() as temp:
            sync = PlaylistSync(temp, temp, lambda: [])
            with patch.object(sync, "save", side_effect=OSError("disk error")):
                with self.assertRaises(OSError):
                    sync.update_config({"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                                        "times": ["03:00"], "enabled": True})
            self.assertFalse(sync.config["enabled"])

    def test_url_accepts_only_youtube_playlists(self):
        self.assertEqual(
            playlist_url("https://music.youtube.com/playlist?list=PL0123456789abcd&si=tracking"),
            "https://www.youtube.com/playlist?list=PL0123456789abcd",
        )
        for value in ("http://youtube.com/playlist?list=PL0123456789abcd",
                      "https://youtube.com.example.org/playlist?list=PL0123456789abcd",
                      "https://youtube.com/watch?list=PL0123456789abcd",
                      "https://youtube.com/playlist?list=one&list=two"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                playlist_url(value)

    def test_many_schedule_times_survive_reload(self):
        with tempfile.TemporaryDirectory() as temp:
            sync = PlaylistSync(temp, temp, lambda: [])
            times = [f"{hour:02d}:15" for hour in range(8)]
            sync.update_config({"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                                "times": times, "enabled": True})
            self.assertEqual(PlaylistSync(temp, temp, lambda: []).config["times"], times)

    def test_limit_validation_and_existing_config_compatibility(self):
        with tempfile.TemporaryDirectory() as temp:
            sync = PlaylistSync(temp, temp, lambda: [])
            settings = {"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                        "times": ["03:00"], "enabled": True}
            sync.update_config(settings)
            self.assertEqual(sync.config["max_per_run"], 20)
            sync.update_config(dict(settings, max_per_run=7))
            self.assertEqual(PlaylistSync(temp, temp, lambda: []).config["max_per_run"], 7)
            sync.update_config(settings)
            self.assertEqual(sync.config["max_per_run"], 7)
            for value in (0, -1, 1001, 1.5, True, "7", None):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    sync.update_config(dict(settings, max_per_run=value))

    def test_metadata_matching_preserves_remix_distinction(self):
        keys = library_keys([{"artist": "Artist", "title": "Song", "filename": "Artist - Song.mp3"}])
        self.assertIn(normalize("Artist - Song (Official Video)"), keys)
        self.assertNotIn(normalize("Artist - Song (Remix)"), keys)

    def test_skip_only_confident_artist_title_matches(self):
        track = {"artist": "Nelly Furtado, Timbaland", "title": "Say It Right"}
        self.assertTrue(confidently_in_library({"title": "Say It Right", "uploader": "Nelly Furtado - Topic"}, track))
        self.assertTrue(confidently_in_library({"title": "Nelly Furtado - Say It Right"}, track))
        self.assertFalse(confidently_in_library({"title": "Say It Right", "uploader": "Swagu - Topic"}, track))
        self.assertFalse(confidently_in_library({"title": "Say It Right"}, track))
        self.assertFalse(confidently_in_library({"title": "Say It Right (Remix)", "uploader": "Nelly Furtado"}, track))

    def test_download_errors_are_human_readable(self):
        self.assertIn("ограничил", download_error(b"HTTP Error 429: Too Many Requests"))
        self.assertIn("подтверждение", download_error(b"Sign in to confirm you're not a bot"))
        self.assertIn("Premium", download_error(b"This video is only available to Music Premium members"))
        self.assertIn("неизвестна", download_error(b"unknown error"))

    def test_duplicate_decisions_survive_restart_and_failed_delete(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sync = PlaylistSync(root / "data", root / "music", lambda: [])
            sync.add_duplicate("AAAAAAAAAAA", "Artist - Song",
                               {"path": "/music/song.mp3", "title": "Song"})
            sync.save("state")
            pair = sync.duplicate_list()[0]
            with self.assertRaises(OSError):
                sync.resolve_duplicate(pair["id"], "downloaded",
                                       lambda path: (_ for _ in ()).throw(OSError("failed")))
            self.assertNotIn("AAAAAAAAAAA", sync.state["processed"])
            self.assertEqual(len(sync.duplicate_list()), 1)
            sync.resolve_duplicate(pair["id"], "downloaded", lambda path: None)
            reloaded = PlaylistSync(root / "data", root / "music", lambda: [])
            self.assertEqual(reloaded.state["processed"]["AAAAAAAAAAA"], "removed_by_user")
            self.assertEqual(reloaded.duplicate_list(), [])

    def test_keep_both_does_not_remove_files(self):
        with tempfile.TemporaryDirectory() as temp:
            sync = PlaylistSync(temp, temp, lambda: [])
            sync.add_duplicate("AAAAAAAAAAA", "Song", {"path": "/music/song.mp3"})
            sync.resolve_duplicate(sync.duplicate_list()[0]["id"], "both",
                                   lambda path: self.fail("must not delete"))
            self.assertEqual(sync.duplicate_list(), [])


class PlaylistRunTests(unittest.IsolatedAsyncioTestCase):
    async def test_transient_failure_retries_then_continues_after_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music = root / "music"
            music.mkdir()
            sync = PlaylistSync(root / "data", music, lambda: [])
            sync.update_config({"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                                "times": ["03:00"], "enabled": False})
            calls = {}
            async def fake_command(args, stage, timeout, playlist=False):
                if playlist:
                    return 0, [{"id": "AAAAAAAAAAA", "title": "Retry"},
                               {"id": "BBBBBBBBBBB", "title": "Failure"},
                               {"id": "CCCCCCCCCCC", "title": "Next"}], b""
                if "--extract-audio" in args:
                    vid = args[-1].split("=")[-1]
                    calls[vid] = calls.get(vid, 0) + 1
                    if vid == "BBBBBBBBBBB" or (vid == "AAAAAAAAAAA" and calls[vid] == 1):
                        return 1, b"", b"ERROR: temporary failure"
                    (stage / (vid + ".mp3")).write_bytes(b"audio")
                    return 0, b"", b""
                return 0, b"audio\n", b""
            sync.command = fake_command
            with patch("playlist_sync.os.geteuid", return_value=1000), \
                    patch("playlist_sync.asyncio.sleep", new=AsyncMock()):
                await sync.run(full=True)
            self.assertEqual(calls, {"AAAAAAAAAAA": 2, "BBBBBBBBBBB": 2, "CCCCCCCCCCC": 1})
            self.assertTrue((music / "youtube-AAAAAAAAAAA.mp3").exists())
            self.assertTrue((music / "youtube-CCCCCCCCCCC.mp3").exists())
            self.assertIn("Не удалось загрузить: 1", sync.state["message"])
            self.assertIn("temporary failure", sync.state["history"][0]["message"] if sync.state["history"][0]["kind"] == "error" else next(e["message"] for e in sync.state["history"] if e["kind"] == "error"))
    async def test_premium_track_is_reported_and_next_track_is_downloaded(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music = root / "music"
            music.mkdir()
            sync = PlaylistSync(root / "data", music, lambda: [])
            sync.update_config({"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                                "times": ["03:00"], "enabled": False})
            async def fake_command(args, stage, timeout, playlist=False):
                if playlist:
                    return 0, [{"id": "AAAAAAAAAAA", "title": "Premium track"},
                               {"id": "BBBBBBBBBBB", "title": "Available track"}], b""
                if "--extract-audio" in args:
                    if args[-1].endswith("AAAAAAAAAAA"):
                        return 1, b"", b"This video is only available to Music Premium members"
                    (stage / "BBBBBBBBBBB.mp3").write_bytes(b"audio")
                    return 0, b"", b""
                return 0, b"audio\n", b""
            sync.command = fake_command
            with patch("playlist_sync.os.geteuid", return_value=1000), \
                    patch("playlist_sync.asyncio.sleep", new=AsyncMock()):
                await sync.run()
            self.assertEqual((music / "youtube-BBBBBBBBBBB.mp3").read_bytes(), b"audio")
            self.assertIn("Music Premium: 1", sync.state["message"])
            self.assertTrue(any(e["kind"] == "error" and "Premium" in e["message"] for e in sync.state["history"]))
            self.assertEqual(sync.state["processed"]["AAAAAAAAAAA"], "premium_only")
            self.assertEqual(sync.state["last_error"], "")
            async def no_download(args, stage, timeout, playlist=False):
                if playlist:
                    return 0, [{"id": "AAAAAAAAAAA", "title": "Premium track"}], b""
                self.fail("Known Premium-only track must not be downloaded again")
            sync.command = no_download
            with patch("playlist_sync.os.geteuid", return_value=1000):
                await sync.run()
            self.assertEqual(sum(e["kind"] == "error" for e in sync.state["history"]), 1)

    async def test_one_off_uses_own_url_without_changing_schedule(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sync = PlaylistSync(root / "data", root, lambda: [])
            sync.update_config({"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                                "times": ["03:00", "15:00"], "enabled": True})
            before = dict(sync.config)
            commands = []

            async def fake_command(args, stage, timeout, playlist=False):
                commands.append(args)
                return 0, [], b""

            sync.command = fake_command
            with patch("playlist_sync.os.geteuid", return_value=1000):
                sync.start("https://music.youtube.com/playlist?list=PLabcdefgh123456")
                with self.assertRaises(ValueError):
                    sync.start("https://youtube.com/playlist?list=PLabcdefgh123456")
                await sync.task
            self.assertEqual(commands[0][-1], "https://www.youtube.com/playlist?list=PLabcdefgh123456")
            self.assertEqual(sync.config, before)
            self.assertEqual(PlaylistSync(root / "data", root, lambda: []).config, before)

    async def test_full_import_skips_known_tracks_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music = root / "music"
            music.mkdir()
            existing = music / "youtube-AAAAAAAAAAA.mp3"
            existing.write_bytes(b"existing")
            old = music / "Artist - Song.mp3"
            old.write_bytes(b"old")
            sync = PlaylistSync(root / "data", music, lambda: [
                {"artist": "Artist", "title": "Song", "filename": "Artist - Song.mp3", "path": str(old)}
            ])
            sync.update_config({"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                                "times": ["03:00", "15:00"], "enabled": False})
            commands = []

            async def fake_command(args, stage, timeout, playlist=False):
                commands.append(args)
                if "--flat-playlist" in args:
                    return 0, [
                        {"id": "AAAAAAAAAAA", "title": "Existing"},
                        {"id": "BBBBBBBBBBB", "title": "Artist - Song (Official Video)"},
                        {"id": "CCCCCCCCCCC", "title": "Another - Track"},
                        {"id": "DDDDDDDDDDD", "title": "Song"},
                    ], b""
                if "--extract-audio" in args:
                    video_id = args[-1].split("=")[-1]
                    (stage / (video_id + ".mp3")).write_bytes(b"audio")
                    return 0, b"", b""
                return 0, b"audio\n", b""

            sync.command = fake_command
            with patch("playlist_sync.os.geteuid", return_value=1000), \
                    patch("playlist_sync.asyncio.sleep", new=AsyncMock()):
                await sync.run()
            self.assertEqual(existing.read_bytes(), b"existing")
            self.assertEqual((music / "youtube-CCCCCCCCCCC.mp3").read_bytes(), b"audio")
            self.assertNotIn("BBBBBBBBBBB", sync.state["processed"])
            self.assertEqual(sync.state["processed"]["CCCCCCCCCCC"], "downloaded")
            self.assertEqual(sum(event["kind"] == "downloaded" for event in sync.status()["history"]), 2)
            self.assertEqual(sync.state["processed"]["DDDDDDDDDDD"], "downloaded")
            self.assertEqual(len(sync.duplicate_list()), 1)
            self.assertEqual(sum("--extract-audio" in args for args in commands), 2)
            pair = next(p for p in sync.duplicate_list() if p["title"] == "Song")
            sync.resolve_duplicate(pair["id"], "downloaded", lambda path: Path(path).unlink())
            self.assertEqual(sync.state["processed"]["DDDDDDDDDDD"], "removed_by_user")
            with patch("playlist_sync.os.geteuid", return_value=1000), \
                    patch("playlist_sync.asyncio.sleep", new=AsyncMock()):
                await sync.run()
            self.assertFalse((music / "youtube-DDDDDDDDDDD.mp3").exists())
            self.assertEqual(sum("--extract-audio" in args for args in commands), 2)
            self.assertFalse(sync.config["enabled"])

    async def test_import_reaches_new_track_after_600_existing_entries(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music = root / "music"
            music.mkdir()
            (music / "youtube-AAAAAAAAAAA.mp3").write_bytes(b"existing")
            sync = PlaylistSync(root / "data", music, lambda: [])
            sync.update_config({"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                                "times": ["03:00"], "enabled": False})
            commands = []

            async def fake_command(args, stage, timeout, playlist=False):
                commands.append(args)
                if playlist:
                    return 0, ([{"id": "AAAAAAAAAAA", "title": "Existing"}] * 600
                               + [{"id": "CCCCCCCCCCC", "title": "Artist - New"}]), b""
                if "--extract-audio" in args:
                    (stage / "CCCCCCCCCCC.mp3").write_bytes(b"audio")
                    return 0, b"", b""
                return 0, b"audio\n", b""

            sync.command = fake_command
            with patch("playlist_sync.os.geteuid", return_value=1000):
                await sync.run()
            self.assertEqual((music / "youtube-CCCCCCCCCCC.mp3").read_bytes(), b"audio")
            self.assertNotIn("--playlist-end", commands[0])
            self.assertIn("--dump-json", commands[0])

    async def test_streamed_playlist_reads_more_than_500_entries(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = Path(temp)
            sync = PlaylistSync(stage / "data", stage, lambda: [])
            script = ("import json\n"
                      "for i in range(650):\n"
                      " print(json.dumps({'id':str(i),'title':'Track','extra':'x'*1024}))\n")
            with patch("playlist_sync.os.geteuid", return_value=1000):
                code, entries, _ = await sync.command([sys.executable, "-c", script], stage, 30, playlist=True)
            self.assertEqual(code, 0)
            self.assertEqual(len(entries), 650)
            self.assertEqual(entries[-1], {"id": "649", "title": "Track", "artist": None, "uploader": None})

    async def test_download_limit_continues_on_next_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music = root / "music"
            music.mkdir()
            sync = PlaylistSync(root / "data", music, lambda: [])
            sync.update_config({"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                                "times": ["03:00"], "enabled": False})
            entries = [{"id": f"{i:011d}", "title": f"Artist - Track {i}"} for i in range(21)]

            async def fake_command(args, stage, timeout, playlist=False):
                if playlist:
                    return 0, entries, b""
                if "--extract-audio" in args:
                    video_id = args[-1].split("=")[-1]
                    (stage / (video_id + ".mp3")).write_bytes(b"audio")
                    return 0, b"", b""
                return 0, b"audio\n", b""

            sync.command = fake_command
            with patch("playlist_sync.os.geteuid", return_value=1000), \
                    patch("playlist_sync.asyncio.sleep", new=AsyncMock()):
                await sync.run()
                self.assertEqual(len(list(music.glob("*.mp3"))), 20)
                self.assertIn("Лимит за запуск", sync.state["message"])
                await sync.run()
            self.assertEqual(len(list(music.glob("*.mp3"))), 21)
            self.assertEqual(len(sync.state["processed"]), 21)

    async def test_full_mode_downloads_more_than_twenty(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music = root / "music"
            music.mkdir()
            sync = PlaylistSync(root / "data", music, lambda: [])
            sync.update_config({"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                                "times": ["03:00"], "enabled": False})
            async def fake_command(args, stage, timeout, playlist=False):
                if playlist:
                    return 0, [{"id": f"{i:011d}", "title": f"Track {i}"} for i in range(21)], b""
                if "--extract-audio" in args:
                    video_id = args[-1].split("=")[-1]
                    (stage / (video_id + ".mp3")).write_bytes(b"audio")
                    return 0, b"", b""
                return 0, b"audio\n", b""
            sync.command = fake_command
            with patch("playlist_sync.os.geteuid", return_value=1000), \
                    patch("playlist_sync.asyncio.sleep", new=AsyncMock()):
                await sync.run(full=True)
            self.assertEqual(len(list(music.glob("*.mp3"))), 21)
            self.assertNotIn("Лимит", sync.state["message"])

    async def test_configured_limit_is_used(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music = root / "music"
            music.mkdir()
            sync = PlaylistSync(root / "data", music, lambda: [])
            sync.update_config({"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                                "times": ["03:00"], "enabled": False, "max_per_run": 2})
            async def fake_command(args, stage, timeout, playlist=False):
                if playlist:
                    return 0, [{"id": f"{i:011d}", "title": f"Track {i}"} for i in range(3)], b""
                if "--extract-audio" in args:
                    video_id = args[-1].split("=")[-1]
                    (stage / (video_id + ".mp3")).write_bytes(b"audio")
                    return 0, b"", b""
                return 0, b"audio\n", b""
            sync.command = fake_command
            with patch("playlist_sync.os.geteuid", return_value=1000), \
                    patch("playlist_sync.asyncio.sleep", new=AsyncMock()):
                sync.start()
                await sync.task
            self.assertEqual(len(list(music.glob("*.mp3"))), 2)
            self.assertIn("Лимит", sync.state["message"])

    async def test_failed_playlist_does_not_touch_music(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music = root / "music"
            music.mkdir()
            sync = PlaylistSync(root / "data", music, lambda: [])
            sync.update_config({"url": "https://youtube.com/playlist?list=PL0123456789abcd",
                                "times": ["03:00"], "enabled": False})

            async def failed(*args, **kwargs):
                return 1, b"", b"HTTP 429"

            sync.command = failed
            with patch("playlist_sync.os.geteuid", return_value=1000):
                await sync.run()
            self.assertEqual(list(music.iterdir()), [])
            self.assertIn("Не удалось прочитать", sync.state["message"])
            self.assertEqual(sync.state["history"][0]["kind"], "error")
            self.assertEqual(sync.state["last_error"], sync.state["message"])
            self.assertFalse(sync.config["enabled"])


class PlaylistApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_duplicate_delete_is_permanent_and_checks_engine(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music = root / "music"
            music.mkdir()
            old = music / "song.mp3"
            old.write_bytes(b"old")
            new = music / "youtube-AAAAAAAAAAA.mp3"
            new.write_bytes(b"new")
            sync = PlaylistSync(root / "data", music, lambda: [])
            sync.add_duplicate("AAAAAAAAAAA", "Song", {"path": str(old), "title": "Song"})
            pair = sync.duplicate_list()[0]
            radio = SimpleNamespace(library=[{"path": str(old)}, {"path": str(new)}],
                                    queue=[], track_delete_guard=lambda path: False,
                                    rescan=AsyncMock(), reload_library_in_engine=lambda: None)
            tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8"))
            handlers = [n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)
                        and n.name == "handle_playlist_duplicate_resolve"]
            namespace = {"web": web, "playlist_sync": sync, "radio": radio, "Path": Path,
                         "MUSIC_DIR": music, "os": os, "uuid": uuid, "logging": logging, "asyncio": asyncio}
            exec(compile(ast.Module(body=handlers, type_ignores=[]), "server.py", "exec"), namespace)
            app = web.Application()
            app.router.add_post("/resolve", namespace["handle_playlist_duplicate_resolve"])
            async with TestClient(TestServer(app)) as client:
                response = await client.post("/resolve", json={"id": pair["id"], "choice": "downloaded"})
                self.assertEqual(response.status, 400)
                self.assertEqual(new.read_bytes(), b"new")
                self.assertNotIn("AAAAAAAAAAA", sync.state["processed"])
                radio.track_delete_guard = lambda path: True
                response = await client.post("/resolve", json={"id": pair["id"], "choice": "downloaded"})
                self.assertEqual(response.status, 200)
                self.assertFalse(new.exists())
                radio.rescan.assert_awaited_once()
                self.assertEqual(old.read_bytes(), b"old")
                self.assertFalse((root / ".faerofm-duplicate-trash").exists())
                self.assertEqual(sync.state["processed"]["AAAAAAAAAAA"], "removed_by_user")

    async def test_config_validation_and_manual_start(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music = root / "music"
            music.mkdir()
            sync = PlaylistSync(root / "data", music, lambda: [])
            started = asyncio.Event()

            selected_urls = []
            async def run_stub(url, full=False, max_per_run=None):
                selected_urls.append(url)
                started.set()

            sync.run = run_stub
            source = (Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8")
            tree = ast.parse(source)
            names = {"handle_playlist_sync_status", "handle_playlist_sync_config", "handle_playlist_sync_run"}
            handlers = [node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name in names]
            self.assertEqual(len(handlers), 3)
            namespace = {"web": web, "playlist_sync": sync}
            exec(compile(ast.Module(body=handlers, type_ignores=[]), "server.py", "exec"), namespace)
            app = web.Application()
            app.router.add_get("/api/playlist-sync", namespace["handle_playlist_sync_status"])
            app.router.add_post("/api/playlist-sync/config", namespace["handle_playlist_sync_config"])
            app.router.add_post("/api/playlist-sync/run", namespace["handle_playlist_sync_run"])
            async with TestClient(TestServer(app)) as client:
                response = await client.post("/api/playlist-sync/config", json={
                    "url": "https://example.com/playlist?list=PL0123456789abcd", "times": ["03:00"], "enabled": False
                })
                self.assertEqual(response.status, 400)
                response = await client.post("/api/playlist-sync/config", json={
                    "url": "https://music.youtube.com/playlist?list=PL0123456789abcd", "times": ["03:00", "15:00"], "enabled": False
                })
                self.assertEqual(response.status, 200)
                self.assertFalse((await response.json())["config"]["enabled"])
                response = await client.post("/api/playlist-sync/run")
                self.assertEqual(response.status, 200)
                await asyncio.wait_for(started.wait(), 2)
                await sync.stop()
                before = dict(sync.config)
                started.clear()
                response = await client.post("/api/playlist-sync/run", json={"url": "https://youtube.com/playlist?list=PLabcdefgh123456"})
                self.assertEqual(response.status, 200)
                await asyncio.wait_for(started.wait(), 2)
                await sync.stop()
                self.assertEqual(selected_urls[-1], "https://www.youtube.com/playlist?list=PLabcdefgh123456")
                self.assertEqual(sync.config, before)
                response = await client.post("/api/playlist-sync/run", json={"url": None})
                self.assertEqual(response.status, 400)


if __name__ == "__main__":
    unittest.main()

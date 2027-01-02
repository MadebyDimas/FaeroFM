"""Full aiohttp routes on disposable media, without starting the broadcast loop."""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from aiohttp import FormData
from aiohttp.test_utils import TestClient, TestServer

import studio_tools


ENGINE = Path(__file__).resolve().parents[1] / "src/engine"


class StationTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.sample = Path(work.name) / "tone.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "sine=frequency=600:duration=4", str(cls.sample)], check=True)

    async def asyncSetUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        for name in ("config", "media/Music", "media/Jingles", "media/Podcasts"):
            (root / name).mkdir(parents=True)
        self.music = root / "media/Music"
        for name in ("Artist - Jingle Bells.wav", "Band - Winter.wav", "Singer - Summer.wav"):
            shutil.copyfile(self.sample, self.music / name)
        shutil.copyfile(self.sample, root / "media/Jingles/Station.wav")
        spec = importlib.util.spec_from_file_location("station_test_server", ENGINE / "server.py")
        self.server = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, FM_CONTAINER="0", FAEROFM_ROOT_DIR=str(root),
                        FAEROFM_SITE_DIR=str(root / "site")):
            await asyncio.to_thread(spec.loader.exec_module, self.server)
        self.radio = self.server.radio
        self.radio.precache_queue_covers = AsyncMock()
        self.radio.send_telnet = Mock(return_value="ok\nEND\n")
        self.client = TestClient(TestServer(self.server.make_app()))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def get(self, path):
        response = await self.client.get("/api/" + path)
        self.assertEqual(response.status, 200, path)
        return await response.json()

    async def post(self, path, data, status=200):
        response = await self.client.post("/api/" + path, json=data)
        self.assertEqual(response.status, status, await response.text())
        return await response.json()

    async def test_library_classification_and_persistence(self):
        tracks = await self.get("station/1/requests")
        self.assertEqual({t["title"] for t in tracks}, {"Jingle Bells", "Winter", "Summer"})
        self.assertEqual(len(self.radio.music_snapshot()), 3)
        jingles = (await self.get("jingles"))["jingles"]
        self.assertEqual([j["filename"] for j in jingles], ["Station.wav"])
        self.assertEqual((await self.post("station/1/rescan", {}))["count"], 3)
        await self.post("jingles/config", {"enabled": False, "interval": 8})
        self.assertFalse((await self.get("sound/config"))["jingle_enabled"])
        self.radio.record_track_play(tracks[0]["path"])
        restored = await asyncio.to_thread(self.server.RadioController)
        self.assertEqual(restored.get_track_stats(tracks[0]["path"])["play_count"], 1)
        self.assertEqual(restored.sound_config["jingle_interval"], 8)
        self.assertEqual(restored.queue, self.radio.queue)

    async def test_rescan_does_not_block_diagnostics(self):
        started, release = threading.Event(), threading.Event()
        read = self.radio.read_library
        def slow():
            started.set()
            release.wait(3)
            return read()
        self.radio.read_library = slow
        job = asyncio.create_task(self.radio.rescan())
        try:
            self.assertTrue(await asyncio.to_thread(started.wait, 2))
            snapshot = await asyncio.wait_for(self.get("studio/diagnostics"), 1)
            self.assertFalse(job.done())
            self.assertEqual(snapshot["tracks"], 3)
            self.assertGreater(snapshot["music_free"], 0)
        finally:
            release.set()
            await job

    async def test_transition_plays_and_does_not_touch_queue_or_sources(self):
        keys = list(self.radio.library_by_id)
        before = self.radio.music_snapshot(), json.dumps(self.radio.queue)
        for params in ({}, {"first":keys[0], "second":keys[0]},
                       {"first":keys[0], "second":keys[1], "seconds":31}):
            await self.post("studio/transition", params, 400)
        response = await self.client.post("/api/studio/transition",
            json={"first":keys[0], "second":keys[1], "seconds":1})
        self.assertEqual(response.status, 200)
        self.assertEqual(response.content_type, "audio/mpeg")
        self.assertEqual(response.headers["X-Overlap"], "1.00")
        decoded = await asyncio.to_thread(subprocess.check_output, ["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1",
                                           "-ar", "8000", "-f", "s16le", "-"], input=await response.read())
        self.assertAlmostEqual(len(decoded)/16000, 7, delta=0.1)
        self.assertEqual(before, (self.radio.music_snapshot(), json.dumps(self.radio.queue)))
        self.radio.send_telnet.assert_not_called()

    async def test_transition_uses_beat_grid_and_silence_marks(self):
        a, b = self.radio.library[:2]
        info = dict(duration=100, eligible=True, bpm=120, cue_in=1, cue_out=99, silence_edges=[2, 98])
        with patch.object(studio_tools, "cached", return_value=info):
            command, overlap = studio_tools.preview_command(a, b, self.music, self.radio.sound_config, None)
        self.assertEqual(overlap, 4)
        self.assertEqual([float(command[i+1]) for i,s in enumerate(command) if s == "-ss"], [88, 2])

    async def test_queue_and_orders(self):
        self.radio.drop_prepared_fallback = Mock(return_value=True)
        api = "station/1/"
        await self.post(api+"request", {"title":"unknown"}, 404)
        for name in ("Winter", "Summer"):
            self.assertTrue((await self.post(api+"request", {"title":name}))["success"])
        orders = await self.get(api+"queue?orders_only=1")
        self.assertEqual([x["title"] for x in orders], ["Winter", "Summer"])
        key = orders[0]["id"]
        await self.post(api+"queue/move", {"id":key, "direction":"left"}, 400)
        await self.post(api+"queue/move", {"id":key, "direction":"down"})
        self.assertEqual((await self.get(api+"queue"))[1]["id"], key)
        await self.post(api+"queue/shuffle", {})
        self.radio.inflight_paths.add(orders[0]["path"])
        await self.post(api+"queue/remove/"+key, {}, 409)
        self.radio.inflight_paths.clear()
        self.assertTrue((await self.post(api+"queue/remove/"+key, {}))["success"])

    async def test_upload_preview_and_delete(self):
        form = FormData()
        form.add_field("file", self.sample.read_bytes(), filename="Uploaded.wav")
        result = await self.client.post("/api/media/upload", data=form)
        self.assertEqual(result.status, 200)
        key = next(t["request_id"] for t in self.radio.library if t["filename"] == "Uploaded.wav")
        for action in ("preview", "download"):
            response = await self.client.get("/api/media/"+action+"/"+key)
            self.assertEqual(await response.read(), self.sample.read_bytes())
        self.radio.track_delete_guard = Mock(return_value=False)
        await self.post("media/delete/"+key, {}, 409)
        self.radio.track_delete_guard.return_value = True
        await self.post("media/delete/"+key, {})
        self.assertFalse((self.music / "Uploaded.wav").exists())

    async def test_ui_refresh_without_controller_restart(self):
        controller = self.server.radio
        old = self.server.STUDIO_REVISION
        templates = self.music.parent / "updated"
        shutil.copytree(ENGINE / "templates", templates)
        self.server.TEMPLATES_DIR = templates
        (templates / "tools.js").write_text("// updated")
        page = await (await self.client.get("/")).text()
        new = self.server.STUDIO_REVISION
        self.assertNotEqual(old, new)
        self.assertIn("/studio/tools.js?v=" + new, page)
        response = await self.client.get("/studio/tools.js?v=" + new)
        self.assertEqual(await response.text(), "// updated")
        self.assertEqual((await self.client.get("/studio/tools.js?v=" + old)).headers["Cache-Control"], "no-store")
        self.assertIs(controller, self.server.radio)
        controller.send_telnet.assert_not_called()

    async def test_ui_assets_and_validation(self):
        page = await (await self.client.get("/")).text()
        for name in ("diagnostics", "transition", "calendar"):
            self.assertNotIn('id="tab-'+name+'"', page)
            self.assertNotIn("switchTab('" + name + "')", page)
        stats = page.split('id="tab-ipstats"', 1)[1].split('</section>', 1)[0]
        self.assertIn('id="station-summary"', stats)
        self.assertIn('id="ipstats-table-body"', stats)
        self.assertIn('id="schedule-dialog"', page)
        for name in self.server.STUDIO_ASSETS:
            response = await self.client.get("/studio/"+name+"?v="+self.server.STUDIO_REVISION)
            self.assertIn("immutable", response.headers["Cache-Control"])
            await response.read()
        self.assertEqual((await self.client.get("/studio/missing.js")).status, 404)
        await self.post("sound/config", {"fade_in":-1}, 400)
        await self.post("sound/config", {"jingle_interval":1.2}, 400)
        await self.post("station/1/request", {"request_id":[]}, 400)
        for path in ("nowplaying/1", "nowplaying/1?studio=1", "station/1/history", "podcasts",
                     "playlist-sync", "playlist-sync/duplicates"):
            await self.get(path)

    async def test_log_tail(self):
        log = self.music.parent / "test.log"
        log.write_text("x"*300000 + "\n" + "".join(f"{i}\n[server:3]\n" for i in range(100)))
        self.server.LIQUIDSOAP_LOG_FILE = log
        result = await self.get("logs/liquidsoap")
        self.assertEqual(result["log"].splitlines(), list(map(str, range(20,100))))

    def fake_icecast(self):
        response = MagicMock(status=200)
        response.json = AsyncMock(return_value={"icestats":{"source":{
            "listenurl":"http://localhost/radio.mp3", "listeners":3, "listener_peak":7}}})
        response.text = AsyncMock(return_value="""<icestats><source>
          <listener><ID>1</ID><IP>127.0.0.1</IP></listener>
          <listener><ID>2</ID><IP>192.0.2.2</IP><UserAgent>VLC</UserAgent>
          <Connected>75</Connected></listener></source></icestats>""")
        factory = MagicMock()
        session = MagicMock()
        factory.return_value.__aenter__.return_value = session
        session.get.return_value.__aenter__.return_value = response
        self.server.ClientSession = factory
        return response

    def fake_decoder(self, track):
        def answer(cmd, **kwargs):
            if cmd.startswith("library.drop_pending "):
                return "removed=0\nEND\n"
            if cmd.startswith(("priority.push ", "requests.push ", "jingles.push ")):
                return "22\nEND\n"
            if cmd.startswith("request.metadata "):
                return f'filename="{track["path"]}"\nstatus="ready"\nEND\n'
            if cmd in ("request.all", "request.on_air"):
                return "11\nEND\n"
            if cmd.endswith(".queue"):
                return "END\n"
            return "ok\nEND\n"
        self.radio.send_telnet.side_effect = answer

    async def test_actual_output_drives_history_and_jingle_is_not_a_song(self):
        self.fake_icecast()
        r = self.radio
        r.sync_icecast_and_playlists = AsyncMock()
        async def tick(row, rid, **extra):
            self.fake_decoder(row)
            meta = dict(filename=row["path"], rid=str(rid), artist=row["artist"], title=row["title"], **extra)
            r.send_telnet_batch = Mock(return_value={"studio.metadata":json.dumps(meta), "request.on_air":str(rid)})
            with patch.object(asyncio, "sleep", AsyncMock(side_effect=asyncio.CancelledError)):
                with self.assertRaises(asyncio.CancelledError):
                    await r.poll_status_loop()
        a, b = r.library[:2]
        await tick(a, 11)
        self.assertEqual(r.now_playing_cache["song"]["title"], "Jingle Bells")
        self.assertTrue(r.now_playing_cache["is_online"])
        self.assertEqual((r.listeners, r.listener_peak), (3,7))
        await tick(r.jingles[0], 12, type="jingle")
        self.assertEqual(r.now_playing_cache["song"]["path"], a["path"])
        self.assertFalse(r.history)
        await tick(b, 13)
        await tick(b, 13)
        self.assertEqual([row["song"]["path"] for row in r.history], [a["path"]])
        self.assertEqual(r.get_track_stats(b["path"])["play_count"], 1)
        self.assertEqual(r.current_on_air_path, b["path"])

    async def test_queue_controls_and_decoder_guards(self):
        r = self.radio
        api = "station/1/"
        a, b = r.queue[:2]
        self.fake_decoder(a)
        self.assertFalse(r.track_delete_guard(a["path"]))
        self.assertTrue(r.track_delete_guard(b["path"]))
        self.assertFalse(r.has_pending_priority())
        self.assertFalse(r.has_pending_request())
        self.assertEqual(r.get_pending_requests_count(), 0)
        self.assertFalse(r.has_pending_jingle())
        self.assertTrue((await self.post(api+"queue/reorder", {"order":[b["id"],b["id"]]}))["success"])
        self.assertEqual(r.queue[0]["path"], b["path"])
        self.assertTrue((await self.post(api+"queue/play_now/"+b["id"], {}))["success"])
        self.assertIn(b["path"], r.inflight_paths)
        self.assertTrue((await self.post(api+"skip", {}))["success"])
        self.assertTrue((await self.post(api+"queue/clear", {}))["success"])
        r.send_telnet.side_effect = None
        r.send_telnet.return_value = "ERROR"
        self.assertIsNone(r.track_delete_guard(a["path"]))
        await self.post(api+"request", {"title":"Summer"}, 503)
        self.assertFalse(r.push_request(a["path"]))
        self.assertFalse(r.push_priority(b["path"]))
        self.assertFalse(r.skip())

    async def test_reconcile_releases_only_stale_requests(self):
        r = self.radio
        first, stale = r.queue[:2]
        r.inflight_paths.update((first["path"], stale["path"]))
        r.send_telnet.side_effect = ["15\nEND", f'filename="{stale["path"]}"\nEND', "ok\nEND", "9\nEND"]
        r.reconcile_waiting_track()
        self.assertEqual(r.inflight_paths, {first["path"]})
        r.send_telnet.side_effect = ["ERROR", "9\nEND", "status=loading\nEND"]
        self.assertFalse(r.refresh_inflight_paths())
        self.assertFalse(r.refresh_inflight_paths())
        self.assertEqual(r.inflight_paths, {first["path"]})

    async def test_icecast_clients_and_playlist_metadata(self):
        response = self.fake_icecast()
        self.server.resolve_ip_location = lambda ip: "Test"
        clients = await self.get("station/1/listeners")
        self.assertEqual(len(clients), 1)
        self.assertEqual(clients[0]["connected_str"], "1 мин 15 сек")
        self.assertTrue((await self.post("station/1/listener/kick/2", {}))["success"])
        response.status = 503
        with self.assertRaises(RuntimeError):
            await self.radio.fetch_detailed_listeners()
        self.assertFalse(await self.radio.kick_listener("2"))
        self.server.SITE_DIR.mkdir(exist_ok=True)
        self.radio.resolve_cover_url = AsyncMock()
        await self.radio.sync_icecast_and_playlists(self.radio.library[0])
        for name in ("playlist.m3u", "playlist.pls"):
            text = (self.server.SITE_DIR / name).read_text()
            self.assertIn("Artist - Jingle Bells", text)
            self.assertIn(self.server.STREAM_URL, text)

    async def test_cover_and_recent_orders(self):
        response = self.fake_icecast()
        response.json.return_value = {"resultCount":1,"results":[{"artworkUrl100":"http://example.invalid/100x100bb"}]}
        response.read = AsyncMock(return_value=b"image"*120)
        row = self.radio.library[0]
        path = self.server.SITE_REQUESTS_LOG
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps([dict(artist=row["artist"], title=row["title"], time=42)]))
        order, = await self.get("station/1/orders")
        self.assertEqual(order["media_id"], row["request_id"])
        for _ in range(2):
            url = await self.radio.resolve_cover_url(row["artist"], row["title"], "a"*32)
            self.assertTrue(url.endswith("/cache/covers/"+"a"*32+".jpg"))
        response.read.assert_awaited_once()

    async def test_jingle_lifecycle_and_station_controls(self):
        self.fake_decoder(self.radio.library[0])
        form = FormData()
        form.add_field("file", self.sample.read_bytes(), filename="Short.wav")
        res = await self.client.post("/api/jingles/upload", data=form)
        self.assertEqual(res.status, 200)
        row = next(j for j in (await self.get("jingles"))["jingles"] if j["filename"] == "Short.wav")
        preview = await self.client.get("/api/jingles/preview/"+row["id"])
        self.assertEqual(await preview.read(), self.sample.read_bytes())
        self.assertTrue((await self.post("jingles/play", {"id":row["id"]}))["success"])
        self.assertTrue((await self.post("jingles/delete/"+row["id"], {}))["success"])
        self.assertFalse(Path(row["path"]).exists())
        self.server.restart_service = Mock()
        await self.post("sound/config", {"crossfade_duration":3.5})
        self.server.restart_service.assert_called_once_with("faerofm-engine")
        self.assertIn("cross(duration=3.5", self.server.LIQ_FILE.read_text())

    async def test_calendar_api_and_persisted_reschedule(self):
        form = FormData()
        form.add_field("file", self.sample.read_bytes(), filename="Episode.wav")
        res = await self.client.post("/api/podcasts/upload", data=form)
        key = (await res.json())["id"]
        at = int(time.time()) + 86400
        await self.post("podcasts/schedule", {"id":key, "scheduled_at":1}, 400)
        for timestamp in (at, at+3600):
            await self.post("podcasts/schedule", {"id":key, "scheduled_at":timestamp})
            item, = (await self.get("podcasts"))["items"]
            self.assertEqual(item["scheduled_at"], timestamp)
            self.assertNotIn("path", item)
            self.assertEqual(json.loads(self.server.podcasts.state_file.read_text())[0]["scheduled_at"], timestamp)
        preview = await self.client.get("/api/podcasts/"+key+"/preview")
        self.assertEqual(await preview.read(), self.sample.read_bytes())
        await self.post("podcasts/cancel", {"id":key})
        self.assertIsNone((await self.get("podcasts"))["items"][0]["scheduled_at"])
        await self.post("podcasts/"+key+"/delete", {})
        self.assertEqual((await self.get("podcasts"))["items"], [])

    async def test_external_change_reconciles_queue_and_empty_mount_is_ignored(self):
        r = self.radio
        removed = r.queue[0]["path"]
        Path(removed).unlink()
        r.inflight_paths.add(removed)
        self.assertTrue(await r.refresh_library_after_external_change())
        self.assertNotIn(removed, [row["path"] for row in r.queue])
        self.assertNotIn(removed, r.inflight_paths)
        for row in r.library:
            Path(row["path"]).unlink()
        self.assertFalse(await r.refresh_library_after_external_change())
        self.assertEqual(len(r.library), 2)

    async def test_decoder_transport_and_partial_failure(self):
        del self.radio.send_telnet
        with patch.object(self.server.socket, "socket") as factory:
            sock = factory.return_value
            sock.recv.side_effect = [b"ok\n", b"END\n", b"1\nEND\r\n", b"2\nEND\n", TimeoutError()]
            self.assertEqual(self.radio.send_telnet("studio.skip"), "ok\nEND\n")
            self.assertEqual(self.radio.send_telnet_batch(["a","b"]), {"a":"1\nEND\r\n","b":"2\nEND\n"})
            self.assertTrue(self.radio.send_telnet("test").startswith("ERROR"))
            self.assertEqual(sock.close.call_count, 3)
        parse = self.radio.parse_metadata_output
        self.assertEqual(parse('--- 1 ---\nartist="a"\n--- 2 ---\ntitle="b"\nEND'), {"title":"b"})
        self.assertEqual(parse("--- 1 ---"), {})

    async def test_devices_and_dates_in_listener_history(self):
        cases = {"VLC":"VLC", "foobar2000":"foobar", "Winamp":"Winamp", "FFmpeg":"FFmpeg",
                 "mpv":"mpv", "iTunes":"Apple", "iPhone":"iOS", "Android Chrome":"Chrome",
                 "Android":"Android", "Windows edg/":"Edge", "Windows Chrome":"Chrome",
                 "Windows Firefox":"Firefox", "Windows":"Windows", "Macintosh Chrome":"Chrome",
                 "Macintosh Safari":"Safari", "Macintosh":"macOS", "Linux Firefox":"Firefox",
                 "Linux Chrome":"Chrome", "Linux":"Linux", "AIMP/5":"AIMP", "-":"Аудиоплеер"}
        for agent, label in cases.items():
            self.assertIn(label, self.server.clean_user_agent(agent))
        parse = self.server.parse_access_date
        self.assertEqual(parse("01/Jan/2020:00:00:00 -0200")[0], parse("01/Jan/2020:02:00:00 +0000")[0])
        for bad in ("", "bad", "01/Jan/2020:00:00:00 +2500", "01/Jan/2020:00:00:00 ZZ"):
            self.assertEqual(parse(bad)[0], 0)
        resolve = self.server.resolve_ip_location
        self.assertIn("Локальн", resolve("192.168.1.1"))
        self.assertIn("Localhost", resolve("::1"))
        self.assertIn("VPN", resolve("172.20.0.2"))
        with patch.object(subprocess, "check_output", return_value="GeoIP Country Edition: Test"):
            self.assertEqual(resolve("192.0.2.5"), "Test")

    async def test_watcher_waits_for_stable_copy_and_runs_one_analyzer(self):
        r = self.radio
        self.server.CONTAINER = True
        r.music_snapshot = Mock(side_effect=[("A",), ("B",), ("B",), ("B",)])
        r.refresh_library_after_external_change = AsyncMock(return_value=True)
        process = Mock(returncode=None)
        with patch.object(asyncio, "create_subprocess_exec", AsyncMock(return_value=process)) as spawn, \
             patch.object(asyncio, "sleep", AsyncMock(side_effect=[None,None,None,asyncio.CancelledError])):
            with self.assertRaises(asyncio.CancelledError):
                await r.watch_music_library()
            self.assertFalse(await r.start_automix_analysis_if_idle())
            r.refresh_library_after_external_change.assert_awaited_once()
            spawn.assert_awaited_once()

    async def test_concurrent_delete_cannot_resurrect_track(self):
        r = self.radio
        start, finish = threading.Event(), threading.Event()
        read = r.read_library
        def paused():
            tracks = read()
            start.set()
            finish.wait(3)
            return tracks
        r.read_library = paused
        key = r.library[0]["request_id"]
        task = asyncio.create_task(r.rescan())
        try:
            self.assertTrue(await asyncio.to_thread(start.wait, 1))
            self.assertTrue(r.delete_track(key))
        finally:
            finish.set()
            await task
        self.assertNotIn(key, r.library_by_id)

    async def test_corrupt_local_caches_do_not_prevent_startup(self):
        for file in self.server.DATA_DIR.glob("*.json"):
            file.write_text("broken")
        self.server.CONFIG_FILE.write_text("broken")
        with self.assertLogs(level="ERROR"):
            restored = await asyncio.to_thread(self.server.RadioController)
        self.assertEqual(len(restored.library), 3)
        self.assertEqual(len(restored.jingles), 1)
        self.assertTrue(restored.queue)
        self.assertEqual(restored.sound_config, self.server.DEFAULT_SOUND_CONFIG)

    async def test_container_service_state_and_startup_cleanup(self):
        self.server.CONTAINER = True
        writer = Mock()
        with patch.object(asyncio, "open_connection", AsyncMock(side_effect=[(None,writer),OSError()])):
            services = (await self.get("services/status"))["services"]
        writer.close.assert_called_once()
        self.assertEqual(services, {"icecast2":True, "faerofm-engine":False, "faerofm-panel":True})
        self.radio.poll_status_loop = AsyncMock()
        self.radio.watch_music_library = AsyncMock()
        self.server.playlist_sync.scheduler = AsyncMock()
        jobs = {}
        await self.server.start_background_tasks(jobs)
        await self.server.cleanup_background_tasks(jobs)
        self.assertTrue(all(job.done() for job in jobs.values()))

    async def test_library_deletion_requires_positive_acknowledgement(self):
        row = self.radio.library[0]
        endpoint = "station/1/library/delete/"+row["request_id"]
        self.radio.send_telnet.return_value = "ERROR"
        await self.post(endpoint, {}, 503)
        self.assertTrue(Path(row["path"]).exists())
        self.radio.send_telnet.return_value = "END"
        await self.post(endpoint, {})
        self.assertFalse(Path(row["path"]).exists())
        await self.post(endpoint, {}, 404)

    async def test_default_images_and_cached_cover(self):
        self.server.DEFAULT_COVER_PATH = self.music.parent/"cover.png"
        self.server.DEFAULT_COVER_PATH.write_bytes(b"cover")
        self.server.SITE_COVERS_DIR.mkdir(parents=True)
        self.server.SITE_DIR.joinpath("files").mkdir()
        self.server.SITE_DIR.joinpath("files/station.png").write_bytes(b"logo")
        for url, expected in [("/Cover.png", b"cover"), ("/studio-logo.png", b"logo")]:
            self.assertEqual(await (await self.client.get(url)).read(), expected)
        self.assertEqual((await self.client.get("/api/art?h=bad")).status, 400)
        self.assertEqual((await self.client.get("/api/media/preview/missing")).status, 404)
        self.assertEqual((await self.client.get("/api/media/download/missing")).status, 404)

    async def test_bad_upload_cleans_up_only_new_files(self):
        before = self.radio.music_snapshot()
        for name in ("bad.txt", "bad.wav"):
            form = FormData()
            form.add_field("file", self.sample.read_bytes(), filename="Artist - Jingle Bells.wav")
            form.add_field("file", b"bad", filename=name)
            self.assertEqual((await self.client.post("/api/media/upload", data=form)).status, 400)
            self.assertEqual(self.radio.music_snapshot(), before)

    async def test_cover_cache_prevents_duplicate_lookups(self):
        response = self.fake_icecast()
        response.json.return_value = {"resultCount":1, "results":[{"artworkUrl100":"https://example.invalid/image"}]}
        response.read = AsyncMock(return_value=b"test"*160)
        for _ in range(2):
            result = await self.client.get("/api/art?artist=Test&title=Tone&h="+"c"*32)
            self.assertEqual(await result.read(), b"test"*160)
        response.read.assert_awaited_once()
        del self.radio.precache_queue_covers
        await self.radio.precache_queue_covers()
        fetched = response.read.await_count
        self.assertGreater(fetched, 1)
        await self.radio.precache_queue_covers()
        self.assertEqual(response.read.await_count, fetched)

    async def test_duplicate_catalog_links_both_files(self):
        sync = self.server.playlist_sync
        existing = self.radio.library[0]
        video = "AAAAAAAAAAA"
        shutil.copyfile(self.sample, self.music / f"youtube-{video}.mp3")
        await self.radio.rescan()
        sync.add_duplicate(video, "Test", dict(path=existing["path"], title="Test"))
        pair, = await self.get("playlist-sync/duplicates")
        self.assertEqual(pair["existing_media_id"], existing["request_id"])
        self.assertIn(pair["downloaded_media_id"], self.radio.library_by_id)
        sync.task = Mock()
        sync.task.done.return_value = False
        await self.post("playlist-sync/duplicates/resolve", {"id":pair["id"], "choice":"downloaded"}, 409)
        self.assertTrue(Path(existing["path"]).exists())

    async def test_live_logs_and_diagnostic_fallbacks(self):
        self.server.CONTAINER = True
        self.server.PANEL_LOG = self.music.parent/"panel.log"
        self.server.PANEL_LOG.write_text("ready\n")
        self.assertEqual((await self.get("logs/panel"))["log"], "ready")
        self.server.ICECAST_LOG_FILE = self.music.parent/"missing.log"
        self.assertIn("еще не создан", (await self.get("logs/icecast"))["log"])
        metrics = studio_tools.metrics(self.music, self.music/"missing", self.music)
        self.assertIsNone(metrics["memory"])
        self.assertIsNone(metrics["data_free"])
        with patch.object(studio_tools, "metrics", side_effect=[{"cpu_us":10000}, {"cpu_us":110000}]):
            with patch.object(studio_tools, "time", Mock(monotonic=Mock(side_effect=[1,2]))):
                self.assertIsNone((await self.get("studio/diagnostics"))["cpu"])
                self.assertEqual((await self.get("studio/diagnostics"))["cpu"], 10)

    async def test_preview_rejects_missing_files_and_handles_timeout(self):
        first, second = self.radio.library[:2]
        params = {"first":first["request_id"],"second":second["request_id"]}
        with patch.object(studio_tools, "render", AsyncMock(side_effect=asyncio.TimeoutError)):
            await self.post("studio/transition", params, 503)
        Path(first["path"]).unlink()
        await self.post("studio/transition", params, 400)

    async def test_invalid_controls_do_not_modify_the_station(self):
        before = json.dumps(self.radio.queue)
        for endpoint, params in [
            ("station/1/queue/move", {}), ("station/1/queue/reorder", {"ids":[1]}),
            ("jingles/config", {"enabled":"yes"}), ("sound/config", {"compressor_ratio":0}),
            ("playlist-sync/run", {"full":"yes"}), ("playlist-sync/run", {"url":True}),
            ("playlist-sync/config", {"times":["27:00"]}), ("media/trim/unknown", {"gain_db":"nan"}),
            ("media/trim/unknown", {"normalize":42}), ("station/1/request", []),
        ]:
            await self.post(endpoint, params, 400)
        for endpoint in ("jingles/delete/absent","podcasts/absent/delete","media/delete/absent"):
            await self.post(endpoint, {}, 404)
        self.assertEqual(json.dumps(self.radio.queue), before)
        self.radio.send_telnet.assert_not_called()

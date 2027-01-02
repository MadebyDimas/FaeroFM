import importlib.util
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parents[1] / f"docker/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


worker = load("worker")
station = load("station")


class WorkerTests(unittest.TestCase):
    def test_restart_marker_terminates_only_child(self):
        child = MagicMock()
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired("icecast", 15), -9]
        with patch.object(sys, "argv", [worker.__file__, "icecast2"]), \
             patch.object(Path, "exists", return_value=True), \
             patch.object(Path, "stat", side_effect=[MagicMock(st_mtime_ns=1), MagicMock(st_mtime_ns=2)]), \
             patch.object(subprocess, "Popen", return_value=child), self.assertRaises(SystemExit) as stopped:
            runpy.run_path(worker.__file__, run_name="__main__")
        self.assertEqual(stopped.exception.code, -9)
        child.terminate.assert_called_once()
        child.kill.assert_called_once()

    def test_prepare_uses_private_runtime_and_separate_passwords(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def local(path):
                return root / str(path).lstrip("/")
            for name in ("run", "branding", "data", "config", "opt", "site", "var",
                         "srv/radio/Music", "srv/radio/Jingles", "srv/radio/Automix", "srv/radio/Podcasts"):
                local(name).mkdir(parents=True, exist_ok=True)
            old_mask = os.umask(0o077)
            self.addCleanup(os.umask, old_mask)
            with patch.object(station, "Path", side_effect=local), patch.object(station, "SITE", root), \
                 patch.object(station, "CONFIG", root/"config"), patch.object(station, "EXTERNAL", False), \
                 patch.object(station, "RUN", root/"run/station"), patch.object(os, "chown"), \
                 patch.dict(os.environ, {}, clear=True), patch.object(subprocess, "run") as run:
                station.prepare()
                run.assert_called_once_with(["nginx","-t"], check=True)
                path = root/"run/station/env.json"
                env = json.loads(path.read_text())
                self.assertEqual(path.stat().st_mode & 0o077, 0)
                self.assertNotEqual(env["ICECAST_SOURCE_PASS"], env["ICECAST_ADMIN_PASS"])
                os.environ["FM_STUDIO_PASSWORD"] = "short"
                with self.assertRaisesRegex(ValueError, "Studio password"):
                    station.prepare()
                os.environ["ICECAST_ADMIN_PASS"] = env["ICECAST_SOURCE_PASS"]
                with self.assertRaisesRegex(ValueError, "Icecast"):
                    station.prepare()

    def test_revision_and_password_persistence(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(station, "CONFIG", Path(tmp)):
            path = Path(tmp) / "test_password.txt"
            self.assertIsNone(worker.revision(path))
            value = station.password("TEST_PASSWORD")
            self.assertEqual(value, station.password("TEST_PASSWORD"))
            self.assertIsNotNone(worker.revision(path))
            with patch.dict(os.environ, TEST_PASSWORD="override"):
                self.assertEqual(station.password("TEST_PASSWORD"), "override")

    def test_compaction_only_above_threshold(self):
        with patch.object(worker.socket, "create_connection") as connect, patch.object(Path, "read_text") as read:
            read.return_value = "RssAnon: 393216 kB"
            worker.compact(1)
            connect.assert_not_called()
            read.return_value = "RssAnon: 393217 kB"
            sock = connect.return_value.__enter__.return_value
            sock.recv.return_value = b"Done!"
            worker.compact(1)
            sock.sendall.assert_called_once_with(b"runtime.gc.compact\nquit\n")

    def test_liquidsoap_config_checked_before_start(self):
        with patch.object(Path, "is_file", return_value=True), patch.dict(os.environ), \
             patch.object(worker.subprocess, "run") as run:
            command = worker.liquidsoap()
            run.assert_called_once_with(["liquidsoap", "--check", command[-1]], check=True)
            self.assertEqual(command[0], "liquidsoap")

    def test_icecast_external_config(self):
        with patch.object(Path, "exists", return_value=True):
            self.assertEqual(worker.icecast(), ["icecast2", "-c", "/etc/icecast2/station.xml"])

    def test_health_requires_stream(self):
        for available in (False, True):
            page = MagicMock()
            page.__enter__.return_value.status = 200
            stream = io.BytesIO(json.dumps({"icestats":{"source":{"a":1} if available else None}}).encode())
            with patch.object(station.socket, "create_connection") as connect, \
                 patch.object(station, "EXTERNAL", False), patch.object(station, "urlopen", side_effect=[page, stream]):
                if available:
                    station.check()
                else:
                    with self.assertRaisesRegex(RuntimeError, "Waiting for stream"):
                        station.check()
                self.assertEqual(connect.call_count, 2)

    def test_launch_keeps_studio_credentials_in_engine_only(self):
        env = dict(FM_STUDIO_USER="test", FM_STUDIO_PASSWORD="test", ICECAST_SOURCE_PASS="source",
                   ICECAST_ADMIN_PASS="admin")
        for role in ("nginx", "php", "engine", "liquidsoap"):
            with patch.dict(os.environ, env, clear=True), patch.object(Path, "read_text", return_value=json.dumps(env)), \
                 patch.object(Path, "is_file", return_value=True), patch.object(os, "execlp", side_effect=SystemExit), \
                 patch.object(os, "execl", side_effect=SystemExit):
                with self.assertRaises(SystemExit):
                    station.launch(role)
                self.assertEqual("FM_STUDIO_PASSWORD" in os.environ, role == "engine")
                self.assertEqual("ICECAST_SOURCE_PASS" in os.environ, role == "engine")

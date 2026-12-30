import ast
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
from typing import Optional
import unittest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer


class JingleSafetyTests(unittest.TestCase):
    def test_manual_jingle_rejects_pending_or_playing_jingles(self):
        tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8"))
        controller = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                          and node.name == "RadioController")
        method = next(node for node in controller.body if isinstance(node, ast.FunctionDef)
                      and node.name == "push_jingle")
        scope = {"STATION": "FaeroFM", "Path": Path, "Optional": Optional, "time": time}
        exec(compile(ast.Module(body=[method], type_ignores=[]), "server.py", "exec"), scope)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "jingle.mp3"
            path.touch()
            calls = []
            radio = SimpleNamespace(jingles=[{"id": "one", "path": str(path)}],
                                    send_telnet=lambda command, **kw: calls.append(command) or "1\nEND",
                                    track_delete_guard=lambda path: True)
            self.assertFalse(scope["push_jingle"](radio, "one", force=True))
            self.assertEqual(calls, ["jingles.queue"])
            radio.send_telnet = lambda command, **kw: "END"
            radio.track_delete_guard = lambda path: False
            self.assertFalse(scope["push_jingle"](radio, "one", force=True))
            radio.track_delete_guard = lambda path: None
            self.assertFalse(scope["push_jingle"](radio, "one", force=True))
            radio.track_delete_guard = lambda path: True
            radio.send_telnet = lambda command, **kw: (
                "23\nEND" if command.startswith("jingles.push ")
                else 'status="ready"\nEND' if command.startswith("request.metadata ")
                else "END")
            self.assertTrue(scope["push_jingle"](radio, "one", force=True))
            self.assertGreater(radio.last_jingle_timestamp, 0)

    def test_arbitrary_file_is_not_played_as_jingle(self):
        tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8"))
        controller = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                          and node.name == "RadioController")
        method = next(node for node in controller.body if isinstance(node, ast.FunctionDef)
                      and node.name == "push_jingle")
        scope = {"STATION": "FaeroFM", "Path": Path, "Optional": Optional, "time": time}
        exec(compile(ast.Module(body=[method], type_ignores=[]), "server.py", "exec"), scope)
        with tempfile.TemporaryDirectory() as temp:
            outside = Path(temp) / "unrelated.mp3"
            outside.write_bytes(b"not a jingle")
            radio = SimpleNamespace(jingles=[], scan_jingles=lambda: None)
            self.assertFalse(scope["push_jingle"](radio, str(outside), force=True))


class JingleDeleteApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_playing_jingle_is_not_deleted(self):
        tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8"))
        handler = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
                       and node.name == "handle_jingle_delete")
        removed = []
        radio = SimpleNamespace(jingles=[{"id": "one", "path": "/jingles/one.mp3"}],
                                track_delete_guard=lambda path: False,
                                delete_jingle=lambda value: removed.append(value) or True)
        scope = {"web": web, "radio": radio}
        exec(compile(ast.Module(body=[handler], type_ignores=[]), "server.py", "exec"), scope)
        app = web.Application()
        app.router.add_post("/delete/{id}", scope["handle_jingle_delete"])
        async with TestClient(TestServer(app)) as client:
            response = await client.post("/delete/one")
            self.assertEqual(response.status, 409)
            self.assertEqual(removed, [])
            radio.track_delete_guard = lambda path: None
            response = await client.post("/delete/one")
            self.assertEqual(response.status, 503)
            self.assertEqual(removed, [])
            radio.track_delete_guard = lambda path: True
            response = await client.post("/delete/one")
            self.assertEqual(response.status, 200)
            self.assertEqual(removed, ["one"])

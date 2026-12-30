import ast
from pathlib import Path
import re
from types import SimpleNamespace
import unittest

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer


class MetadataApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_validation_and_live_track_guard(self):
        tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8"))
        handler = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
                       and node.name == "handle_media_edit")
        calls = []
        radio = SimpleNamespace(library_by_id={"id": {"path": "/track"}},
                                track_delete_guard=lambda path: False,
                                edit_track_tags=lambda *args: calls.append(args) or True)
        namespace = {"web": web, "radio": radio, "re": re}
        exec(compile(ast.Module(body=[handler], type_ignores=[]), "server.py", "exec"), namespace)
        app = web.Application()
        app.router.add_post("/edit/{id}", namespace["handle_media_edit"])
        async with TestClient(TestServer(app)) as client:
            response = await client.post("/edit/id", json={"title": "Test", "year": "2020"})
            self.assertEqual(response.status, 409)
            self.assertEqual(calls, [])
            radio.track_delete_guard = lambda path: True
            response = await client.post("/edit/id", json={"title": "Test", "year": "oops"})
            self.assertEqual(response.status, 400)
            response = await client.post("/edit/id", json={"title": "Test", "year": "2020"})
            self.assertEqual(response.status, 200)
            self.assertTrue((await response.json())["success"])
            self.assertEqual(len(calls), 1)

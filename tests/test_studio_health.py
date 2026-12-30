import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

from aiohttp import web


class StudioHealthTests(unittest.IsolatedAsyncioTestCase):
    async def test_source_and_playlist_warnings(self):
        tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8"))
        handler = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
                       and node.name == "handle_studio_health")
        payload = {"icestats": {"source": {"listenurl": "http://localhost/radio.mp3"}}}

        class Response:
            status = 200
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                pass
            async def json(self, **kwargs):
                return payload

        class Session:
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                pass
            def get(self, *args, **kwargs):
                return Response()

        sync = SimpleNamespace(state={"last_error": ""}, task=None)
        namespace = {"web": web, "ClientSession": Session, "playlist_sync": sync}
        exec(compile(ast.Module(body=[handler], type_ignores=[]), "server.py", "exec"), namespace)
        import json
        result = await namespace["handle_studio_health"](None)
        self.assertEqual(json.loads(result.text)["warnings"], [])
        payload["icestats"]["source"] = []
        sync.state["last_error"] = "YouTube недоступен"
        result = await namespace["handle_studio_health"](None)
        warnings = json.loads(result.text)["warnings"]
        self.assertEqual(len(warnings), 2)
        self.assertIn("YouTube", warnings[1])

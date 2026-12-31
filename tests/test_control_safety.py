import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer


tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8"))


class OrderWaitTests(unittest.IsolatedAsyncioTestCase):
    async def test_estimates_include_unlisted_tracks_and_stop_at_unknown_duration(self):
        handler = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
                       and node.name == "handle_station_queue")
        radio = SimpleNamespace(now_playing_cache={"remaining": 75, "is_online": True}, queue=[
            {"id": "rotation", "duration": 60, "source": "Ротация медиатеки"},
            {"id": "one", "duration": 120, "is_request": True},
            {"id": "two", "duration": 0, "is_request": True},
            {"id": "three", "duration": 90, "is_request": True},
        ])
        scope = {"web": web, "radio": radio}
        exec(compile(ast.Module(body=[handler], type_ignores=[]), "server.py", "exec"), scope)
        req = SimpleNamespace(query={"orders_only": "1"})
        async def read():
            return json.loads((await scope["handle_station_queue"](req)).text)
        self.assertEqual([row["estimated_wait_seconds"] for row in await read()], [135, 255, None])
        radio.now_playing_cache["is_online"] = False
        self.assertIsNone((await read())[0]["estimated_wait_seconds"])
        req.query.clear()
        self.assertEqual(await read(), radio.queue)


class QueueClearTests(unittest.TestCase):
    def test_clear_retains_queue_if_engine_rejects(self):
        controller = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                          and node.name == "RadioController")
        method = next(node for node in controller.body if isinstance(node, ast.FunctionDef)
                      and node.name == "clear_queue")
        scope = {}
        exec(compile(ast.Module(body=[method], type_ignores=[]), "server.py", "exec"), scope)
        calls = []
        def telnet(command):
            calls.append(command)
            return "ok\nEND" if command == "requests.clear_pending" else "ERROR\nEND"
        radio = SimpleNamespace(queue=[{"id": "keep"}], last_pushed_path="keep",
                                send_telnet=telnet, save_cache=lambda: None)
        self.assertFalse(scope["clear_queue"](radio))
        self.assertEqual(radio.queue, [{"id": "keep"}])
        self.assertEqual(calls, ["requests.clear_pending", "priority.clear_pending"])


class ServiceRestartApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_known_services_can_restart(self):
        handler = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
                       and node.name == "handle_restart_service")
        calls = []
        scope = {"web": web, "CONTAINER": False, "subprocess": SimpleNamespace(Popen=lambda args: calls.append(args))}
        restart = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "restart_service")
        exec(compile(ast.Module(body=[restart, handler], type_ignores=[]), "server.py", "exec"), scope)
        app = web.Application()
        app.router.add_post("/restart", scope["handle_restart_service"])
        async with TestClient(TestServer(app)) as client:
            response = await client.post("/restart", json={"service": "unrelated.service"})
            self.assertEqual(response.status, 400)
            self.assertEqual(calls, [])
            response = await client.post("/restart", json={"service": "faerofm-engine"})
            self.assertEqual(response.status, 200)
            self.assertEqual(calls, [["systemctl", "restart", "faerofm-engine"]])

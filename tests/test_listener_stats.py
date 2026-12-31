import ast
import asyncio
import gzip
import functools
import ipaddress
import hashlib
import json
import io
import os
from pathlib import Path
import re
import tempfile
import time
from datetime import datetime, timedelta, timezone
from typing import Tuple
import unittest
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer


source = (Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8")
module = ast.parse(source)
function = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == "_read_ip_stats_sync")
history = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == "_listener_history")
namespace = {
    "functools": functools,
    "STREAM_PROXY": "10.100.0.1",
    "os": os, "gzip": gzip, "re": re, "time": time, "Path": Path,
    "parse_access_date": lambda value: (float(value), value),
    "resolve_ip_location": lambda value: "test",
    "clean_user_agent": lambda value: value,
}
identity = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == "listener_identity")
namespace.update(ipaddress=ipaddress, hashlib=hashlib, json=json)
exec(compile(ast.Module(body=[identity, history, function], type_ignores=[]), "server.py", "exec"), namespace)


class ListenerStatsTests(unittest.TestCase):
    def test_history_cache_does_not_accumulate_active_sessions(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, FM_BITRATE="128"), patch('time.time', return_value=1000):
            (Path(temp) / "access.log").write_text('203.0.113.1 - - [995] "GET /radio.mp3 HTTP/1.1" 200 50 "-" "player" 5\n')
            fn = namespace["_read_ip_stats_sync"]
            live = fn([{"ip":"203.0.113.1", "connected":10}], log_dir=temp)
            self.assertEqual(live["items"][0]["bytes"], 160050)
            with patch("builtins.open", side_effect=AssertionError("log read twice")):
                ended = fn([], log_dir=temp)
            self.assertEqual(ended["items"][0]["bytes"], 50)
            self.assertFalse(ended["items"][0]["is_online"])

    def test_only_the_stream_proxy_can_supply_listener_addresses(self):
        agent = "FM-Client/203.0.113.5 VLC"
        identify = namespace["listener_identity"]
        with patch.dict(namespace, STREAM_PROXY=None):
            self.assertEqual(identify("10.100.0.1", agent), ("10.100.0.1", agent))
        with patch.dict(namespace, STREAM_PROXY="192.0.2.10"):
            self.assertEqual(identify("192.0.2.10", agent), ("203.0.113.5", "VLC"))
        self.assertEqual(identify("192.168.1.2", agent), ("192.168.1.2", agent))
        self.assertEqual(identify("10.100.0.1", "FM-Client/2001:db8::5 VLC"), ("2001:db8::5", "VLC"))
        with tempfile.TemporaryDirectory() as temp:
            log = ''.join(f'10.100.0.1 - - [{time.time()-60}] "GET /radio.mp3 HTTP/1.1" 200 2048 "-" "{ua}" 10\n'
                          for ua in (agent, "FM-Client/203.0.113.6 Safari", "old player"))
            (Path(temp) / "access.log").write_text(log)
            result = namespace["_read_ip_stats_sync"]([], log_dir=temp)
            self.assertEqual(result["total_connections"], 3)
            self.assertEqual(result["unattributed_connections"], 1)
            self.assertEqual({i["ip"] for i in result["items"]}, {"203.0.113.5", "203.0.113.6"})

    def test_missing_current_log_is_not_reported_as_empty_statistics(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(FileNotFoundError):
                namespace["_read_ip_stats_sync"]([], log_dir=temp)

    def test_multiple_sessions_and_history(self):
        now = time.time()
        log = (f'203.0.113.1 - - [{now - 3600}] '
               '"GET /radio.mp3 HTTP/1.1" 200 1000 "-" "player" 10\n').encode()
        clients = [
            {"ip": "203.0.113.1", "id": "1", "connected": 10},
            {"ip": "203.0.113.1", "id": "2", "connected": 20},
            {"ip": "203.0.113.2", "id": "3", "connected": 5},
        ]
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / "access.log").write_bytes(log)
            result = namespace["_read_ip_stats_sync"](clients, log_dir=temp)
        self.assertEqual(result["online_count"], 3)
        self.assertEqual(result["online_ips"], 2)
        self.assertEqual(result["total_connections"], 4)
        self.assertEqual(result["total_unique"], 2)
        first = next(item for item in result["items"] if item["ip"] == "203.0.113.1")
        self.assertEqual(first["connections"], 3)
        self.assertEqual(first["seconds"], 40)
        self.assertEqual(first["active_sessions"], 2)
        self.assertIsNone(first["client_id"])

    def test_periods_include_all_supported_archives_without_head_probes(self):
        now = time.time()
        def line(ip, age, method="GET", size=1000):
            return (f'{ip} - - [{now - age * 86400}] '
                    f'"{method} /radio.mp3 HTTP/1.1" 200 {size} "-" "player" 10\n').encode()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "access.log").write_bytes(line("203.0.113.1", 1) +
                                                line("203.0.113.1", 1, "HEAD"))
            (root / "access.log.20261129_225011").write_bytes(line("203.0.113.2", 6))
            with gzip.open(root / "access.log.2.gz", "wb") as archive:
                archive.write(line("203.0.113.3", 20))
            # Compression may briefly leave both variants; count that archive once.
            (root / "access.log.2").write_bytes(line("203.0.113.3", 20))
            (root / "access.log.20261101_000000").write_bytes(line("203.0.113.4", 31))
            (root / "access.log.unrelated").write_bytes(line("203.0.113.5", 1))
            seven = namespace["_read_ip_stats_sync"]([], 7, temp)
            thirty = namespace["_read_ip_stats_sync"]([], 30, temp)
        self.assertEqual(seven["total_connections"], 2)
        self.assertEqual(thirty["total_connections"], 3)
        self.assertEqual(seven["total_unique"], 2)
        self.assertEqual(thirty["total_unique"], 3)
        self.assertEqual(thirty["period_days"], 30)

    def test_access_date_respects_logged_timezone(self):
        fn = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == "parse_access_date")
        scope = {"datetime": datetime, "timedelta": timedelta, "timezone": timezone, "Tuple": Tuple,
                 "re": re, "_MONTHS": {"Nov": 11}}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "server.py", "exec"), scope)
        first, _ = scope["parse_access_date"]("28/Nov/2026:10:00:00 +0200")
        second, _ = scope["parse_access_date"]("28/Nov/2026:08:00:00 +0000")
        self.assertEqual(first, second)


class ListenerStatsApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_supported_periods_are_accepted(self):
        handler = next(node for node in module.body if isinstance(node, ast.AsyncFunctionDef)
                       and node.name == "handle_station_ip_stats")
        class Radio:
            async def fetch_detailed_listeners(self):
                return []
        scope = {"web": web, "asyncio": asyncio, "radio": Radio(), "ip_stats_lock": asyncio.Lock(),
                 "_read_ip_stats_sync": lambda clients, days: {"period_days": days}}
        exec(compile(ast.Module(body=[handler], type_ignores=[]), "server.py", "exec"), scope)
        app = web.Application()
        app.router.add_get("/stats", scope["handle_station_ip_stats"])
        async with TestClient(TestServer(app)) as client:
            response = await client.get("/stats?days=30")
            self.assertEqual((await response.json())["period_days"], 30)
            response = await client.get("/stats?days=7")
            self.assertEqual((await response.json())["period_days"], 7)
            response = await client.get("/stats?days=999")
            self.assertEqual(response.status, 400)


if __name__ == "__main__":
    unittest.main()

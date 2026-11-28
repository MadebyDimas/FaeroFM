import ast
import gzip
import io
import os
from pathlib import Path
import re
import time
import unittest
from unittest.mock import patch


source = Path(__file__).with_name("server.py").read_text(encoding="utf-8")
module = ast.parse(source)
function = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == "_read_ip_stats_sync")
namespace = {
    "os": os, "gzip": gzip, "re": re, "time": time,
    "parse_access_date": lambda value: (1, value),
    "resolve_ip_location": lambda value: "test",
    "clean_user_agent": lambda value: value,
}
exec(compile(ast.Module(body=[function], type_ignores=[]), "server.py", "exec"), namespace)


class ListenerStatsTests(unittest.TestCase):
    def test_missing_current_log_is_not_reported_as_empty_statistics(self):
        with patch("builtins.open", side_effect=FileNotFoundError), patch("os.path.exists", return_value=False):
            with self.assertRaises(FileNotFoundError):
                namespace["_read_ip_stats_sync"]([])

    def test_multiple_sessions_and_history(self):
        log = (b'203.0.113.1 - - [28/Nov/2026:10:00:00 +0000] '
               b'"GET /radio.mp3 HTTP/1.1" 200 1000 "-" "player" 10\n')
        clients = [
            {"ip": "203.0.113.1", "id": "1", "connected": 10},
            {"ip": "203.0.113.1", "id": "2", "connected": 20},
            {"ip": "203.0.113.2", "id": "3", "connected": 5},
        ]
        with patch("builtins.open", return_value=io.BytesIO(log)), patch("os.path.exists", return_value=False):
            result = namespace["_read_ip_stats_sync"](clients)
        self.assertEqual(result["online_count"], 3)
        self.assertEqual(result["online_ips"], 2)
        self.assertEqual(result["total_unique"], 2)
        first = next(item for item in result["items"] if item["ip"] == "203.0.113.1")
        self.assertEqual(first["connections"], 3)
        self.assertEqual(first["seconds"], 40)
        self.assertEqual(first["active_sessions"], 2)
        self.assertIsNone(first["client_id"])


if __name__ == "__main__":
    unittest.main()

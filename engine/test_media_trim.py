import ast
import asyncio
import hashlib
import math
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
import uuid

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer


class MediaTrimTests(unittest.IsolatedAsyncioTestCase):
    async def test_trim_creates_copy_without_changing_original(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "original.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=440:duration=3", str(source)], check=True)
            before = hashlib.sha256(source.read_bytes()).digest()
            radio = SimpleNamespace(library_by_id={"id": {"path": str(source), "duration": 3}})
            tree = ast.parse(Path(__file__).with_name("server.py").read_text(encoding="utf-8"))
            handler = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
                           and node.name == "handle_media_trim")
            namespace = {"web": web, "radio": radio, "MUSIC_DIR": root, "Path": Path,
                         "math": math, "os": os, "tempfile": tempfile, "uuid": uuid,
                         "asyncio": asyncio, "trim_lock": asyncio.Lock()}
            exec(compile(ast.Module(body=[handler], type_ignores=[]), "server.py", "exec"), namespace)
            app = web.Application()
            app.router.add_post("/trim/{id}", namespace["handle_media_trim"])
            async with TestClient(TestServer(app)) as client:
                invalid = await client.post("/trim/id", json={"start": 2, "end": 4})
                self.assertEqual(invalid.status, 400)
                response = await client.post("/trim/id", json={"start": 1, "end": 2})
                self.assertEqual(response.status, 200)
                result = await response.json()
                output = root / result["filename"]
                self.assertTrue(output.is_file())
                self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), before)
                duration = float(subprocess.check_output([
                    "ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1", str(output)]))
                self.assertGreater(duration, 0.9)
                self.assertLess(duration, 1.2)
                self.assertEqual(list(root.glob(".trim-*.part")), [])

import ast
import asyncio
import hashlib
import logging
import math
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock
import uuid

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer


class MediaTrimTests(unittest.IsolatedAsyncioTestCase):
    async def test_waveform_uses_real_audio_and_is_cached(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "original.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=440:duration=3", str(source)], check=True)
            before = hashlib.sha256(source.read_bytes()).digest()
            radio = SimpleNamespace(library_by_id={"id": {"path": str(source), "duration": 3}})
            tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8"))
            handler = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
                           and node.name == "handle_media_waveform")
            import logging
            cache = {}
            namespace = {"web": web, "radio": radio, "MUSIC_DIR": root, "Path": Path,
                         "math": math, "asyncio": asyncio, "waveform_lock": asyncio.Lock(),
                         "waveform_cache": cache, "logging": logging}
            exec(compile(ast.Module(body=[handler], type_ignores=[]), "server.py", "exec"), namespace)
            app = web.Application()
            app.router.add_get("/waveform/{id}", namespace["handle_media_waveform"])
            async with TestClient(TestServer(app)) as client:
                response = await client.get("/waveform/id")
                image = await response.read()
                self.assertEqual(response.status, 200)
                self.assertTrue(image.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertEqual(len(cache), 1)
                response = await client.get("/waveform/id")
                self.assertEqual(await response.read(), image)
                self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), before)

    async def test_trim_replaces_original_without_creating_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "original.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=440:duration=3", str(source)], check=True)
            before = hashlib.sha256(source.read_bytes()).digest()
            radio = SimpleNamespace(library_by_id={"id": {"path": str(source), "duration": 3}},
                                    track_delete_guard=lambda path: True, queue=[],
                                    rescan=AsyncMock(), save_cache=lambda: None,
                                    reload_library_in_engine=lambda: None)
            tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8"))
            handler = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
                           and node.name == "handle_media_trim")
            namespace = {"web": web, "radio": radio, "MUSIC_DIR": root, "Path": Path,
                         "math": math, "os": os, "tempfile": tempfile, "uuid": uuid,
                         "asyncio": asyncio, "trim_lock": asyncio.Lock(), "logging": logging}
            exec(compile(ast.Module(body=[handler], type_ignores=[]), "server.py", "exec"), namespace)
            app = web.Application()
            app.router.add_post("/trim/{id}", namespace["handle_media_trim"])
            async with TestClient(TestServer(app)) as client:
                invalid = await client.post("/trim/id", json={"start": 2, "end": 4})
                self.assertEqual(invalid.status, 400)
                radio.track_delete_guard = lambda path: False
                blocked = await client.post("/trim/id", json={"start": 1, "end": 2})
                self.assertEqual(blocked.status, 409)
                self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), before)
                radio.track_delete_guard = lambda path: True
                response = await client.post("/trim/id", json={"start": 1, "end": 2})
                self.assertEqual(response.status, 200)
                result = await response.json()
                output = root / result["filename"]
                self.assertTrue(output.is_file())
                self.assertEqual(output, source)
                self.assertNotEqual(hashlib.sha256(source.read_bytes()).digest(), before)
                duration = float(subprocess.check_output([
                    "ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1", str(output)]))
                self.assertGreater(duration, 0.9)
                self.assertLess(duration, 1.2)
                self.assertEqual(list(root.iterdir()), [source])

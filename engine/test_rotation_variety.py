import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace
import tempfile
import time
import unittest
import urllib.parse
import uuid


class RotationVarietyTests(unittest.TestCase):
    def test_artist_spacing_and_small_library_fallback(self):
        tree = ast.parse(Path(__file__).with_name("server.py").read_text())
        controller = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "RadioController")
        method = next(n for n in controller.body if isinstance(n, ast.FunctionDef) and n.name == "populate_queue")
        scope = {"Path": Path, "Dict": dict, "Any": object, "urllib": urllib,
                 "uuid": uuid, "asyncio": asyncio, "time": time}
        exec(compile(ast.Module(body=[method], type_ignores=[]), "server.py", "exec"), scope)
        with tempfile.TemporaryDirectory() as temp:
            tracks = []
            for i, artist in enumerate(("Artist A", "Artist A", "Artist B")):
                path = Path(temp) / f"{i}.mp3"
                path.touch()
                tracks.append({"path": str(path), "filename": path.name, "artist": artist,
                               "title": str(i), "request_id": str(i)})
            radio = SimpleNamespace(library=tracks, queue=[], history=[], current_on_air_path="",
                                    rotation_order=[t["path"] for t in tracks], rotation_played=set(),
                                    rotation_prepare=lambda: None, save_cache=lambda: None)
            scope["populate_queue"](radio)
            self.assertEqual([t["artist"] for t in radio.queue], ["Artist A", "Artist B", "Artist A"])

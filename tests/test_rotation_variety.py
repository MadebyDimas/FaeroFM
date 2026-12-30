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
    def test_removed_track_is_not_immediately_reselected(self):
        tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text())
        controller = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "RadioController")
        names = {"populate_queue", "remove_from_queue", "rotation_mark_played"}
        methods = [n for n in controller.body if isinstance(n, ast.FunctionDef) and n.name in names]
        scope = {"STATION": "FaeroFM", "Path": Path, "Dict": dict, "Any": object, "urllib": urllib,
                 "uuid": uuid, "asyncio": asyncio, "time": time}
        exec(compile(ast.Module(body=methods, type_ignores=[]), "server.py", "exec"), scope)
        with tempfile.TemporaryDirectory() as temp:
            tracks = []
            for i in range(20):
                path = Path(temp) / f"{i}.mp3"
                path.touch()
                tracks.append({"path": str(path), "filename": path.name, "artist": str(i),
                               "title": str(i), "request_id": str(i)})
            radio = SimpleNamespace(library=tracks, queue=[], history=[], current_on_air_path="",
                                    rotation_order=[t["path"] for t in tracks], rotation_played=set(),
                                    rotation_prepare=lambda: None, save_cache=lambda: None)
            radio.rotation_mark_played = lambda path: scope["rotation_mark_played"](radio, path)
            radio.populate_queue = lambda: scope["populate_queue"](radio)
            radio.populate_queue()
            removed = radio.queue[4]
            self.assertTrue(scope["remove_from_queue"](radio, removed["id"]))
            self.assertEqual(len(radio.queue), 15)
            self.assertNotIn(removed["path"], [item["path"] for item in radio.queue])
            self.assertIn(removed["path"], radio.rotation_played)
            self.assertEqual(len(radio.library), 20)

    def test_artist_spacing_and_small_library_fallback(self):
        tree = ast.parse((Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text())
        controller = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "RadioController")
        method = next(n for n in controller.body if isinstance(n, ast.FunctionDef) and n.name == "populate_queue")
        scope = {"STATION": "FaeroFM", "Path": Path, "Dict": dict, "Any": object, "urllib": urllib,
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

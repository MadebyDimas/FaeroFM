import ast
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
import urllib.parse

from mutagen import File as MutagenFile


class LibraryScanTests(unittest.TestCase):
    def test_untagged_wav_has_duration_in_library_and_jingles(self):
        source = (Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        controller = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                          and node.name == "RadioController")
        methods = [node for node in controller.body if isinstance(node, ast.FunctionDef)
                   and node.name in ("scan_library", "scan_jingles")]
        self.assertEqual(len(methods), 2)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            music, jingles = root / "music", root / "jingles"
            music.mkdir()
            jingles.mkdir()
            for target in (music / "test.wav", jingles / "test.wav"):
                subprocess.run([
                    "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=551:sample_rate=44100:duration=3",
                    "-y", str(target)
                ], check=True)
            scope = {"STATION": "FaeroFM", "os": os, "Path": Path, "hashlib": hashlib, "urllib": urllib,
                     "MutagenFile": MutagenFile, "MUSIC_DIR": music, "JINGLES_DIR": jingles,
                     "JINGLES_CACHE_FILE": root / "jingles.json",
                     "atomic_write_json": lambda *args: None}
            exec(compile(ast.Module(body=methods, type_ignores=[]), "server.py", "exec"), scope)
            radio = SimpleNamespace(save_cache=lambda: None)
            self.assertTrue(scope["scan_library"](radio))
            scope["scan_jingles"](radio)
            self.assertEqual(radio.library[0]["duration"], 3)
            self.assertEqual(radio.jingles[0]["duration"], 3)

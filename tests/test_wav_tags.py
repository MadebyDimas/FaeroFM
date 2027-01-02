"""Exercise WAV metadata without importing the production server."""
import ast
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

from mutagen import File as MutagenFile
from mutagen.id3 import TIT2, TPE1, TALB, TDRC


class WavTagsTests(unittest.TestCase):
    def test_edit_wav_tags_survive_reopening(self):
        source = (Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        controller = next(node for node in tree.body
                          if isinstance(node, ast.ClassDef) and node.name == "RadioController")
        method = next(node for node in controller.body
                      if isinstance(node, ast.FunctionDef) and node.name == "edit_track_tags")
        module = ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[]))
        namespace = dict(Path=Path, MutagenFile=MutagenFile, TIT2=TIT2,
                         TPE1=TPE1, TALB=TALB, TDRC=TDRC)
        exec(compile(module, "server.py", "exec"), namespace)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "track.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=440:duration=1", str(path)], check=True)
            item = {"path": str(path), "song": {"custom_fields": {}}}
            radio = SimpleNamespace(library_by_id={"id": item}, library_revision=0, save_cache=lambda: None)
            self.assertTrue(namespace["edit_track_tags"](radio, "id", "Title",
                                                           "Artist", "Album", "2020"))
            reopened = MutagenFile(str(path))
            self.assertEqual(str(reopened.tags["TIT2"]), "Title")
            self.assertEqual(str(reopened.tags["TPE1"]), "Artist")
            self.assertEqual(str(reopened.tags["TALB"]), "Album")
            self.assertEqual(str(reopened.tags["TDRC"]), "2020")


if __name__ == "__main__":
    unittest.main()

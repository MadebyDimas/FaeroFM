"""Test config generation without importing the production server or its paths."""
import ast
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest import mock
import generate_config


class GeneratedConfigTests(unittest.TestCase):
    def test_generator_rejects_bad_password_before_loading_server(self):
        with mock.patch.dict(os.environ, {"ICECAST_SOURCE_PASS": 'unsafe"pass'}, clear=True):
            with mock.patch.dict("sys.modules", {"server": None}):
                self.assertEqual(generate_config.main(), 1)

    def test_generator_calls_server_for_valid_password(self):
        radio = mock.Mock()
        with mock.patch.dict(os.environ, {"ICECAST_SOURCE_PASS": "A" * 24}, clear=True):
            with mock.patch.dict("sys.modules", {"server": types.SimpleNamespace(radio=radio)}):
                self.assertEqual(generate_config.main(), 0)
        radio.generate_radio_liq.assert_called_once_with()

    def test_generated_config_is_private_even_when_replacing_existing_file(self):
        source = (Path(__file__).resolve().parents[1] / "src/engine").joinpath("server.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        controller = next(node for node in tree.body
                          if isinstance(node, ast.ClassDef) and node.name == "RadioController")
        method = next(node for node in controller.body
                      if isinstance(node, ast.FunctionDef) and node.name == "generate_radio_liq")
        module = ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[]))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "radio.liq"
            path.write_text("old content")
            path.chmod(0o644)
            namespace = {"STATION": "Test Radio", "DESCRIPTION": "Test station", "SITE_URL": "https://radio.example.org", "os": os, "tempfile": tempfile, "LIQ_FILE": path, "BASE_DIR": Path(directory), "MUSIC_DIR": Path(directory) / "Music",
                         "ICECAST_SOURCE_PASS": "test-only-placeholder"}
            exec(compile(module, "server.py", "exec"), namespace)
            controller = type("Controller", (), {"sound_config": {}})()
            namespace["generate_radio_liq"](controller)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn("test-only-placeholder", path.read_text())
            self.assertIn('name="Test Radio"', path.read_text())
            self.assertIn('url="https://radio.example.org"', path.read_text())
            self.assertIn(f'music_dir = "{directory}/Music"', path.read_text())
            self.assertIn(f'%include "{directory}/automix.liq"', path.read_text())
            self.assertEqual(list(Path(directory).iterdir()), [path])


if __name__ == "__main__":
    unittest.main()

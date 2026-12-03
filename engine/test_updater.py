import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest


spec = importlib.util.spec_from_file_location(
    "station_updater", Path(__file__).resolve().parents[1] / "deploy/update.py")
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)


class UpdaterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.engine = self.root / "engine-live"
        self.site = self.root / "site-live"
        self.engine.mkdir()
        self.site.mkdir()
        self.old_globals = updater.REPO, updater.ENGINE, updater.SITE, updater.STATE
        updater.REPO, updater.ENGINE, updater.SITE = self.repo, self.engine, self.site
        updater.STATE = self.engine / "data/updater-state.json"
        self.addCleanup(self.restore_globals)
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        (self.repo / "engine").mkdir()
        (self.repo / "site").mkdir()
        (self.repo / "engine/server.py").write_text("version = 1\n")
        (self.repo / "site/image.png").write_bytes(b"\x89PNG\xff\x00old")
        self.git("add", ".")
        self.git("commit", "-qm", "old")
        self.old = self.git("rev-parse", "HEAD").strip()
        (self.engine / "server.py").write_text("version = 1\n")
        (self.site / "image.png").write_bytes(b"\x89PNG\xff\x00old")
        (self.repo / "engine/server.py").write_text("version = 2\n")
        (self.repo / "site/image.png").write_bytes(b"\x89PNG\xff\x00new")
        self.git("add", ".")
        self.git("commit", "-qm", "new")
        self.new = self.git("rev-parse", "HEAD").strip()

    def restore_globals(self):
        updater.REPO, updater.ENGINE, updater.SITE, updater.STATE = self.old_globals

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, text=True)

    def test_updates_binary_and_code_without_touching_data(self):
        extra = self.engine / "data.json"
        extra.write_text("preserve")
        changes, conflicts = updater.plan_update(self.old, self.new)
        self.assertEqual(conflicts, [])
        self.assertEqual(len(changes), 2)
        updater.validate(changes)
        for _, target, before, after in changes:
            updater.replace_file(target, before, after)
        self.assertEqual((self.site / "image.png").read_bytes(), b"\x89PNG\xff\x00new")
        self.assertEqual(extra.read_text(), "preserve")

    def test_customized_file_is_not_overwritten(self):
        (self.engine / "server.py").write_text("custom = True\n")
        _, conflicts = updater.plan_update(self.old, self.new)
        self.assertEqual(conflicts, ["engine/server.py"])
        self.assertEqual((self.engine / "server.py").read_text(), "custom = True\n")

    def test_known_intermediate_version_is_safe_to_update(self):
        (self.repo / "engine/server.py").write_text("version = 3\n")
        self.git("add", ".")
        self.git("commit", "-qm", "third")
        newest = self.git("rev-parse", "HEAD").strip()
        (self.engine / "server.py").write_text("version = 2\n")
        changes, conflicts = updater.plan_update(self.old, newest)
        self.assertEqual(conflicts, [])
        entry = next(item for item in changes if item[0] == "engine/server.py")
        updater.replace_file(entry[1], entry[2], entry[3])
        self.assertEqual((self.engine / "server.py").read_text(), "version = 3\n")

    def test_symlinks_and_concurrent_changes_are_rejected(self):
        target = self.engine / "server.py"
        changes, _ = updater.plan_update(self.old, self.new)
        entry = next(item for item in changes if item[1] == target)
        target.write_text("new local content\n")
        with self.assertRaises(RuntimeError):
            updater.replace_file(target, entry[2], entry[3])
        target.unlink()
        target.symlink_to(self.site / "image.png")
        with self.assertRaises(RuntimeError):
            updater.plan_update(self.old, self.new)

    def test_runtime_and_test_files_are_not_managed(self):
        self.assertIsNone(updater.managed("engine/test_panel.js"))
        self.assertIsNone(updater.managed("site/cache/secrets.json"))
        self.assertIsNone(updater.managed("site/forclient/app.zip"))

    def test_baseline_survives_checkout_advancing(self):
        self.assertEqual(updater.read_baseline(self.old), self.old)
        updater.write_baseline(self.old)
        self.assertEqual(updater.read_baseline(self.new), self.old)
        changes, conflicts = updater.plan_update(updater.read_baseline(self.new), self.new)
        self.assertEqual(len(changes), 2)
        self.assertFalse(conflicts)
        updater.write_baseline(self.new)
        self.assertEqual(updater.read_baseline(self.old), self.new)

    def test_invalid_state_and_state_symlink_are_rejected(self):
        updater.STATE.parent.mkdir()
        updater.STATE.write_text('{"revision":"not-a-commit"}')
        with self.assertRaises(RuntimeError):
            updater.read_baseline(self.old)
        updater.STATE.unlink()
        updater.STATE.symlink_to(self.site / "image.png")
        with self.assertRaises(RuntimeError):
            updater.write_baseline(self.new)

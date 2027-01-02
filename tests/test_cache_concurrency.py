import concurrent.futures
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which("php"), "PHP CLI required")
class CacheTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / "cache"
        self.cache.mkdir()
        (self.cache / "tracks").mkdir()
        shutil.copytree(Path(__file__).resolve().parents[1] / "src/web/public/api/lib",
                        self.root / "api/lib")

    def php(self, script, arg=0):
        return subprocess.check_output(["php", "-r", 'require "api/lib/status.php";' + script, str(arg)],
                                       cwd=self.root, text=True)

    def test_snapshot_is_always_complete(self):
        self.php('fm_json_write("cache/sample", ["data"=>str_repeat("a", 100000)]);')
        script = """
        for ($i=0; $i<60; $i++) {
            if ($argv[1] % 2) {
                if (!fm_json_write("cache/sample", ["data"=>str_repeat("b", 100000)])) exit(1);
            } else {
                $r = json_decode(file_get_contents("cache/sample"), true, 512, JSON_THROW_ON_ERROR);
                if (strlen($r["data"]) !== 100000) exit(2);
            }
        }
        """
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda i: self.php(script, i), range(6)))
        self.assertEqual(self.php('echo (int)fm_json_write("cache/sample", [NAN]);'), "0")
        self.assertEqual(len(json.loads((self.cache / "sample").read_text())["data"]), 100000)
        self.assertFalse(list(self.cache.glob(".fm-*")))

    def test_concurrent_orders_and_votes(self):
        (self.cache / "requests_list.json").write_text('[{"request_id":"one"}]')
        script = """
        if (!fm_append_request_log(["time"=>time(), "n"=>$argv[1]])) exit(1);
        $vote = rate_track("one", 4, "192.0.2." . ($argv[1] % 8 + 1));
        echo (int)$vote["success"];
        """
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda i: self.php(script, i), range(24)))
        self.assertEqual(results.count("1"), 8)
        self.assertEqual(len(json.loads((self.cache / "requests_log.json").read_text())), 24)
        self.assertEqual(json.loads(self.php("echo json_encode(get_all_ratings());"))["one"]["votes"], 8)

    def test_interrupted_vote_is_recovered_on_next_write(self):
        (self.cache / "requests_list.json").write_text('[{"request_id":"one"}]')
        pending = self.cache / ".ratings-pending.json"
        pending.write_text(json.dumps({"ratings":{"one":{"rating":3,"votes":1,"points":3}},
                                       "ratings_votes":{"192.0.2.1":{"one":3}}}))
        self.assertEqual(self.php('echo get_user_votes("192.0.2.1")["one"];'), "3")
        self.assertEqual(self.php('echo (int)rate_track("one", 4, "192.0.2.1")["success"];'), "0")
        self.assertEqual(self.php('echo rate_track("one", 5, "192.0.2.2")["rating"];'), "4")
        self.assertFalse(pending.exists())
        self.assertEqual(len(json.loads((self.cache / "ratings_votes.json").read_text())), 2)

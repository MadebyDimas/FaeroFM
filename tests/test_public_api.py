import base64
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which("php"), "PHP CLI is required")
class PublicApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="fm-api-test-")
        root = Path(cls.temp.name)
        shutil.copyfile(Path(__file__).resolve().parents[1] / "src/web/public/api/requests.php", root / "requests.php")
        (root / "requests_helper.php").write_text("""<?php
function get_client_ip() { return '127.0.0.1'; }
function get_all_requestable_tracks() {
    return [['request_id' => 'track1', 'artist' => 'Test', 'title' => 'Song', 'album' => 'Album']];
}
function get_all_ratings() { return []; }
function get_user_votes($ip) { return []; }
function get_upcoming_requests_queue($include = true) { return []; }
function get_weekly_top_requests($limit, $ip) { return []; }
function check_request_eligibility($id, $ip, $artist, $title) { return ['success' => true, 'can_request' => false]; }
function submit_checked_request($id, $ip) { return ['success' => false, 'message' => 'test']; }
function rate_track($id, $score, $ip) { return ['success' => false, 'message' => 'test']; }
""", encoding="utf-8")
        cls.api = root / "requests.php"

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def call_api(self, params, method="GET"):
        payload = base64.b64encode(json.dumps(params).encode()).decode()
        script = """
        $_SERVER['REQUEST_METHOD'] = $argv[1];
        $_GET = $argv[1] === 'GET' ? json_decode(base64_decode($argv[2]), true) : [];
        $_POST = $argv[1] === 'POST' ? json_decode(base64_decode($argv[2]), true) : [];
        register_shutdown_function(function() {
            $status = http_response_code();
            fwrite(STDERR, 'STATUS:' . ($status ? $status : 200));
        });
        require $argv[3];
        """
        proc = subprocess.run(["php", "-r", script, method, payload, str(self.api)],
                              capture_output=True, text=True, check=True)
        status = int(proc.stderr.rsplit("STATUS:", 1)[1])
        return status, json.loads(proc.stdout)

    def test_catalog_and_legacy_aliases(self):
        for params in ({}, {"action": "list"}, {"action": "list", "search": "test", "per_page": "5"}):
            with self.subTest(params=params):
                status, data = self.call_api(params)
                self.assertEqual(status, 200)
                self.assertTrue(data["success"])
                self.assertEqual(data["total"], 1)
                self.assertEqual(data["pages"], data["total_pages"])
                self.assertEqual(data["limit"], data["per_page"])

    def test_unknown_action_returns_json_error(self):
        status, data = self.call_api({"action": "unknown"})
        self.assertEqual(status, 400)
        self.assertFalse(data["success"])

    def test_structured_parameters_return_json_error(self):
        for key in ("action", "q", "request_id", "artist", "rating", "page"):
            with self.subTest(key=key):
                status, data = self.call_api({key: ["unexpected"]})
                self.assertEqual(status, 400)
                self.assertFalse(data["success"])

    def test_existing_actions_accept_get_and_post(self):
        for method in ("GET", "POST"):
            for action in ("queue", "top", "top_week", "top10", "rating", "ratings",
                           "check", "can_request", "status", "submit", "rate"):
                with self.subTest(method=method, action=action):
                    status, data = self.call_api({"action": action, "request_id": "track1"}, method)
                    self.assertEqual(status, 200)
                    self.assertIn("success", data)

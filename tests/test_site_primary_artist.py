import json
from pathlib import Path
import subprocess
import unittest


class SitePrimaryArtistTests(unittest.TestCase):
    def test_primary_artist_does_not_split_slashes(self):
        metadata = Path(__file__).resolve().parents[1] / "src/web/public/api/lib/metadata.php"
        script = """require $argv[1]; $values = json_decode($argv[2], true);
        echo json_encode(array_map('primary_artist', $values), JSON_UNESCAPED_UNICODE);"""
        values = ["ТНМК, Олег Михайлюта, Олександр Сидоренко", "AC/DC", "Daft Punk", "Artist; Guest"]
        output = subprocess.check_output(
            ["php", "-r", script, str(metadata), json.dumps(values, ensure_ascii=False)], text=True)
        self.assertEqual(json.loads(output), ["ТНМК", "AC/DC", "Daft Punk", "Artist"])

    def test_history_shows_primary_artist_without_changing_title(self):
        metadata = Path(__file__).resolve().parents[1] / "src/web/public/api/lib/metadata.php"
        script = """require $argv[1]; echo display_history_track($argv[2]);"""
        output = subprocess.check_output([
            "php", "-r", script, str(metadata),
            "Время и Стекло, Олексій Потапенко — Дим - версия"], text=True)
        self.assertEqual(output, "Время и Стекло — Дим - версия")

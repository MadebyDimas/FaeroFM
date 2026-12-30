import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('station', Path(__file__).resolve().parents[1] / 'deploy/docker/station.py')
station = importlib.util.module_from_spec(spec)
spec.loader.exec_module(station)


class StationConfig(unittest.TestCase):
    def test_local(self):
        self.assertEqual(station.urls({'FM_WEB_PORT': '8989'})['FM_STREAM_URL'], 'http://127.0.0.1:8989/radio.mp3')

    def test_domain(self):
        values = station.urls({'FM_DOMAIN': 'radio.example.org'})
        self.assertEqual(values['FM_SITE_URL'], 'https://radio.example.org')
        self.assertEqual(values['FM_STREAM_URL'], 'https://radio.example.org/radio.mp3')

    def test_separate_urls(self):
        values = station.urls({'FM_SITE_URL': 'http://radio.lan/', 'FM_STREAM_URL': 'https://audio.example.org/'})
        self.assertEqual(values['FM_STREAM_URL'], 'https://audio.example.org/')
        self.assertEqual(values['FM_SITE_URL'], 'http://radio.lan')

    def test_invalid(self):
        for domain in ['https://radio.local', 'a.local/path', 'test:99999', 'bad"name', 'user@radio.local']:
            with self.assertRaises(ValueError):
                station.urls({'FM_DOMAIN': domain})

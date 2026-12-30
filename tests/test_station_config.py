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

    def test_custom_identity(self):
        self.assertEqual(station.identity({'FM_NAME': 'Радио Север'})['FM_DESCRIPTION'], 'Радио Север')
        for name in ['bad"name', "bad'name", 'bad\nname', '<script>', 'a#{x}']:
            with self.assertRaises(ValueError):
                station.identity({'FM_NAME': name})

    def test_account_requires_full_configuration(self):
        env = {'FM_ACCOUNT_URL': 'https://id.example.org', 'FM_DOMAIN': 'radio.example.org'}
        with self.assertRaises(ValueError):
            station.identity(env)
        station.identity(dict(env, ID_API_URL='https://id.example.org/v1/account', ID_CLIENT_KEY='test'))

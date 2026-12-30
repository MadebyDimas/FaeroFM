"""Read-only smoke checks for a local Compose station with test media."""
import json
import sys
from urllib.error import HTTPError
from urllib.request import urlopen


def check(site, studio):
    def fetch(url):
        with urlopen(url, timeout=8) as response:
            return response.read()

    services = json.loads(fetch(studio + '/api/services/status'))['services']
    assert services and all(services.values()), services
    status = json.loads(fetch(site + '/api/status.php'))
    assert status['status'] == 'online', status['status']
    assert json.loads(fetch(site + '/api/requests.php'))['total'] > 0
    assert status['stream_url'].encode() in fetch(site + '/playlist.m3u')
    assert status['stream_url'].encode() in fetch(site + '/')
    with urlopen(site + '/radio.mp3', timeout=5) as response:
        assert response.headers.get_content_type() == 'audio/mpeg'
    for path in ['/cache/requests_log.json', '/api/config.php', '/api/lib/status.php', '/.env']:
        try:
            fetch(site + path)
        except HTTPError as error:
            assert error.code in (403, 404), path
        else:
            raise AssertionError(path)
    print('Compose smoke checks passed')


if __name__ == '__main__':
    check(*(sys.argv[1:] or ['http://127.0.0.1:8080', 'http://127.0.0.1:7492']))

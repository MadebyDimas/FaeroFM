"""Read-only smoke checks for a local Compose station with test media."""
from http.cookiejar import CookieJar
from urllib.parse import urlencode
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen, build_opener, HTTPCookieProcessor


def check(site, studio):
    def fetch(url):
        with urlopen(url, timeout=8) as response:
            return response.read()

    address = studio + '/api/services/status'
    try:
        fetch(address)
    except HTTPError as error:
        assert error.code == 401
    else:
        raise AssertionError('Unauthenticated Studio')
    password = os.getenv('FM_STUDIO_PASSWORD') or Path('Data/Config/fm_studio_password.txt').read_text().strip()
    client = build_opener(HTTPCookieProcessor(CookieJar()))
    payload = urlencode({'username': os.getenv('FM_STUDIO_USER') or 'admin', 'password': password}).encode()
    with client.open(Request(studio+'/login', data=payload, headers={'Origin': studio}), timeout=8) as response:
        assert b'/logout' in response.read()
    with client.open(address, timeout=8) as response:
        services = json.load(response)['services']
    client.open(Request(studio+'/logout', data=b'', headers={'Origin': studio}), timeout=8).close()
    try:
        client.open(address, timeout=8)
    except HTTPError as error:
        assert error.code == 401
    else:
        raise AssertionError('Logout failed')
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

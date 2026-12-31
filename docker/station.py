"""Container bootstrap and s6 service entry points."""
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit
from urllib.request import urlopen

RUN = Path('/run/station')
CONFIG = Path('/opt/faerofm/config')
SITE = Path('/var/www/fm.faero.top')
EXTERNAL = os.getenv('FM_EXTERNAL_NGINX') == '1'


def urls(env):
    domain = env.get('FM_DOMAIN', '').strip()
    if domain and not re.fullmatch(r'[A-Za-z0-9.-]+(:[0-9]+)?', domain):
        raise ValueError('FM_DOMAIN must be a hostname without scheme or path')
    local = 'http://127.0.0.1:' + env.get('FM_WEB_PORT', '8080')
    site = (env.get('FM_SITE_URL') or ('https://' + domain if domain else local)).rstrip('/')
    stream = env.get('FM_STREAM_URL') or site + '/radio.mp3'
    for value in (site, stream):
        if not re.fullmatch(r'https?://[A-Za-z0-9.-]+(?::[0-9]+)?(?:/[A-Za-z0-9._/-]*)?', value):
            raise ValueError('Invalid public URL')
        parsed = urlsplit(value)
        if not parsed.hostname or parsed.port == 0:
            raise ValueError('Invalid hostname or port')
    if urlsplit(site).path:
        raise ValueError('FM_SITE_URL must not include a path')
    return {'FM_SITE_URL': site, 'FM_STREAM_URL': stream}


def password(name):
    supplied = os.getenv(name)
    if supplied:
        return supplied
    file = CONFIG / (name.lower() + '.txt')
    if not file.exists():
        with file.open('x') as output:
            output.write(secrets.token_hex(24) + '\n')
    return file.read_text().strip()


def identity(env):
    name = env.get('FM_NAME') or 'FaeroFM'
    if not re.fullmatch(r'[^\W_][\w .+()-]{0,63}', name):
        raise ValueError('Invalid FM_NAME')
    values = {'FM_NAME': name, 'FM_DESCRIPTION': env.get('FM_DESCRIPTION') or name,
              'FM_GENRE': env.get('FM_GENRE') or 'Radio'}
    values['FM_ICY_NAME'] = env.get('FM_ICY_NAME') or name
    for text in values.values():
        if not text.isprintable() or len(text) > 240 or any(c in text for c in '"\\#'):
            raise ValueError('Invalid station metadata')
    if not EXTERNAL:
        account = [env.get(k) for k in ('FM_ACCOUNT_URL', 'ID_API_URL', 'ID_CLIENT_KEY')]
        if any(account) and not (all(account) and re.fullmatch(r'https://[a-zA-Z0-9.-]+(:[0-9]+)?', account[0])
                                 and account[1].startswith('https://') and urls(env)['FM_SITE_URL'].startswith('https://')):
            raise ValueError('FaeroAccount requires HTTPS site, account origin, API and client key')
    return values


def broadcast_settings(env):
    values = {}
    for key, default, maximum in (('FM_BITRATE', 192, 320), ('FM_REQUEST_MINUTES', 20, 1440),
                                  ('FM_REPEAT_MINUTES', 60, 1440), ('FM_GLOBAL_COOLDOWN', 0, 86400)):
        raw = env.get(key) or str(default)
        if not re.fullmatch(r'[0-9]{1,5}', raw) or int(raw) > maximum:
            raise ValueError(f'{key}: expected 0..{maximum}')
        values[key] = str(int(raw))
    if int(values['FM_BITRATE']) not in (64, 80, 96, 112, 128, 160, 192, 224, 256, 320):
        raise ValueError('Unsupported FM_BITRATE')
    proxy = env.get('FM_STREAM_PROXY')
    if proxy:
        values['FM_STREAM_PROXY'] = str(ipaddress.ip_address(proxy))
    if EXTERNAL and env.get('FM_SUGGEST_URL'):
        endpoint = urlsplit(env['FM_SUGGEST_URL'])
        if endpoint.scheme not in ('http', 'https') or not endpoint.hostname or endpoint.username or endpoint.port == 0:
            raise ValueError('Invalid FM_SUGGEST_URL')
    return values


def branding():
    for src, dest in [('logo.png', 'station.png'), ('cover.png', 'Cover.png'), ('theme.css', 'theme.css')]:
        path = Path('/branding') / src
        if not path.exists():
            continue
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 8*1024**2:
            raise ValueError('Invalid asset: ' + src)
        content = path.read_bytes()
        if src.endswith('.png') and not content.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError('Expected PNG: ' + src)
        target = SITE/'site/files'/dest
        target.write_bytes(content)
        target.chmod(0o644)


def prepare():
    public = urls(os.environ) | identity(os.environ) | broadcast_settings(os.environ)
    if not EXTERNAL:
        branding()
    RUN.mkdir(exist_ok=True)
    RUN.chmod(0o755)
    Path('/run/php').mkdir(exist_ok=True)
    for folder in ('Music', 'Jingles', 'Podcasts', 'Automix'):
        if not (Path('/srv/radio') / folder).is_dir():
            raise ValueError('Missing media mount: ' + folder)
    os.umask(0o077)
    source = password('ICECAST_SOURCE_PASS')
    admin = password('ICECAST_ADMIN_PASS')
    legacy = EXTERNAL and os.getenv('FAEROFM_LEGACY_SOURCE') == '1'
    if not legacy and (not re.fullmatch('[A-Za-z0-9]{16,}', source) or source == admin or len(admin) < 16):
        raise ValueError('Invalid or duplicate Icecast credentials')
    studio_user = (os.getenv('FM_STUDIO_USER') or 'admin').strip()
    if not re.fullmatch(r'[\w.-]{1,64}', studio_user):
        raise ValueError('Invalid FM_STUDIO_USER')
    studio = password('FM_STUDIO_PASSWORD')
    if len(studio.encode()) < 12 or len(studio.encode()) > 72 or any(c in studio for c in '\r\n'):
        raise ValueError('Use a Studio password of 12 to 72 bytes')
    public['FM_STUDIO_USER'] = studio_user
    public['FM_STUDIO_PASSWORD'] = studio
    if not EXTERNAL:
        for directory in (CONFIG, Path('data')):
            directory.chmod(0o700)
        for folder in (SITE/'site/cache', SITE/'site/cache/covers', SITE/'site/cache/tracks', SITE/'var'):
            folder.mkdir(exist_ok=True)
            os.chown(folder, 33, 33)
            folder.chmod(0o755)
        os.chown('/var/log/icecast2', 100, 101)
        proxy = os.getenv('FM_TRUSTED_PROXY')
        directive = f'set_real_ip_from {ipaddress.ip_address(proxy)}; real_ip_header X-Real-IP;' if proxy else ''
        (RUN/'proxy.conf').write_text(directive)
        subprocess.run(['nginx', '-t'], check=True)
    else:
        # Host nginx enforces Studio sessions and handles HTTPS and FastCGI in this mode.
        Path('/etc/services.d/nginx/down').touch()
    (RUN/'env.json').write_text(json.dumps(dict(public, ICECAST_SOURCE_PASS=source, ICECAST_ADMIN_PASS=admin)))
    (RUN/'ready').unlink(missing_ok=True)


def check():
    for port in (7492, 8004):
        socket.create_connection(('127.0.0.1', port), 2).close()
    if EXTERNAL:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(2)
            sock.connect('/run/php/fm.faero.top.sock')
    else:
        with urlopen('http://127.0.0.1:8080/', timeout=3) as response:
            if response.status != 200:
                raise RuntimeError('Web server unavailable')
    with urlopen('http://127.0.0.1:8000/status-json.xsl', timeout=2) as response:
        if not json.load(response)['icestats'].get('source'):
            raise RuntimeError('Waiting for stream')


def launch(role):
    env = json.loads((RUN/'env.json').read_text())
    for key in ('ICECAST_SOURCE_PASS', 'ICECAST_ADMIN_PASS', 'FM_STUDIO_PASSWORD', 'FM_STUDIO_USER'):
        os.environ.pop(key, None)
    if role != 'php':
        os.environ.pop('ID_CLIENT_KEY', None)
    if role != 'engine':
        env.pop('FM_STUDIO_PASSWORD', None)
        env.pop('FM_STUDIO_USER', None)
    if role == 'nginx':
        os.execlp('nginx', 'nginx', '-g', 'daemon off;')
    if role == 'php':
        env.pop('ICECAST_SOURCE_PASS')
        os.environ.update(env)
        os.execlp('php-fpm8.4', 'php-fpm8.4', '-F')
    if role == 'engine':
        os.environ.update(env)
        os.execl('/venv/bin/python', '/venv/bin/python', 'engine/server.py')
    if role == 'icecast':
        if not EXTERNAL:
            os.environ.update(env)
        uid, gid = (119, 124) if EXTERNAL else (100, 101)
        os.setgroups([])
        os.setgid(gid)
        os.setuid(uid)
        os.execlp('python3', 'python3', 'worker.py', 'icecast2')
    if role == 'liquidsoap':
        while not (RUN/'ready').is_file():
            time.sleep(0.5)
        os.environ.update(MALLOC_CONF='narenas:2,dirty_decay_ms:1000,muzzy_decay_ms:1000,background_thread:true',
                          OCAMLRUNPARAM='s=2M,o=30')
        os.execlp('python3', 'python3', 'worker.py', 'faerofm-engine')
    raise ValueError(role)


if __name__ == '__main__':
    action = sys.argv[1]
    if action == 'prepare':
        prepare()
    elif action == 'check':
        check()
    else:
        launch(action)

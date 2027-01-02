"""Local Studio sessions. Only nginx exposes the Studio port."""
import asyncio
import hashlib
import hmac
import html
from pathlib import Path
import secrets
import time
from collections import deque
from aiohttp import web

COOKIE = 'station_studio'
TTL = 12 * 3600


def install(app, name, password, user='admin', *, site_dir=Path('/var/www/fm.faero.top/site')):
    if not isinstance(user, str) or not user or len(user) > 64 or any(c.isspace() for c in user):
        raise ValueError('Invalid Studio username')
    salt = secrets.token_bytes(16)
    def digest(value):
        return hashlib.scrypt(value.encode(), salt=salt, n=16384, r=8, p=1)
    expected = digest(password)
    sessions = {}
    attempts = deque()
    templates = Path(__file__).parent / 'templates'
    fonts = site_dir / 'fonts/fira-sans-condensed'
    assets = {key: fonts / f'FiraSansCondensed-{key.title()}.woff2' for key in ('regular', 'medium')}
    logo = site_dir / 'files/station.png'
    if not logo.is_file() and name == 'FaeroFM':
        logo = site_dir / 'files/img/logo-mobile.gif'
    brand = html.escape(name)
    if logo.is_file():
        assets['logo'] = logo
        brand = f'<img src="/login?asset=logo" alt="{brand}">'
    def page(error='', status=200, submitted=''):
        template = ((templates / 'login.html').read_text(encoding='utf-8')
                    .replace('@@STYLES@@', (templates / 'studio.css').read_text(encoding='utf-8'))
                    .replace('@@NAME@@', html.escape(name)).replace('@@BRAND@@', brand))
        nonce = secrets.token_urlsafe(24)
        headers = {'Cache-Control': 'no-store', 'Content-Security-Policy':
                   "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; font-src 'self'; "
                   f"script-src 'nonce-{nonce}'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"}
        text = (template.replace('@@NONCE@@', nonce).replace('@@ERROR@@', html.escape(error))
                .replace('@@USER@@', html.escape(submitted[:64]) if isinstance(submitted, str) else ''))
        return web.Response(content_type='text/html', status=status, headers=headers, text=text)

    async def check(request):
        token = request.cookies.get(COOKIE)
        return web.Response(status=204 if sessions.get(token, 0) > time.monotonic() else 401)

    async def login(request):
        if request.method == 'GET':
            if 'asset' in request.query:
                path = assets.get(request.query['asset'])
                if not path or not path.is_file():
                    raise web.HTTPNotFound()
                return web.FileResponse(path, headers={'X-Content-Type-Options': 'nosniff'})
            return page()
        origin = request.headers.get('Origin', '')
        if origin not in ('http://' + request.host, 'https://' + request.host):
            raise web.HTTPForbidden()
        if request.path == '/logout':
            sessions.pop(request.cookies.get(COOKIE), None)
            response = web.HTTPSeeOther('/login')
            response.del_cookie(COOKIE)
            raise response
        now = time.monotonic()
        while attempts and attempts[0] <= now - 60:
            attempts.popleft()
        if len(attempts) >= 8:
            return page('Повторите через минуту.', 429)
        attempts.append(now)
        data = await request.post()
        value = data.get('password', '')
        submitted = data.get('username', '')
        user_ok = isinstance(submitted, str) and hmac.compare_digest(submitted.encode(), user.encode())
        if not isinstance(value, str) or not hmac.compare_digest(await asyncio.to_thread(digest, value), expected) or not user_ok:
            return page('Проверьте логин и пароль.', 401, submitted)
        for token in list(sessions):
            if sessions[token] <= now:
                del sessions[token]
        token = secrets.token_urlsafe(32)
        sessions[token] = now + TTL
        response = web.HTTPSeeOther('/')
        response.set_cookie(COOKIE, token, httponly=True, samesite='Strict', secure=origin.startswith('https:'), max_age=TTL)
        raise response

    app.router.add_get('/_session', check)
    app.router.add_get('/login', login)
    app.router.add_post('/login', login)
    app.router.add_post('/logout', login)

"""Local Studio sessions. Only nginx exposes the Studio port."""
import asyncio
import hashlib
import hmac
import html
import secrets
import time
from collections import deque
from aiohttp import web

COOKIE = 'station_studio'
TTL = 12 * 3600


def install(app, name, password, user='admin'):
    if not isinstance(user, str) or not user or len(user) > 64 or any(c.isspace() for c in user):
        raise ValueError('Invalid Studio username')
    salt = secrets.token_bytes(16)
    def digest(value):
        return hashlib.scrypt(value.encode(), salt=salt, n=16384, r=8, p=1)
    expected = digest(password)
    sessions = {}
    attempts = deque()
    headers = {'Cache-Control': 'no-store', 'Content-Security-Policy':
               "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"}

    def page(error='', status=200):
        return web.Response(content_type='text/html', status=status, headers=headers, text=f'''<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(name)} Studio</title><style>body{{background:#132338;color:white;font:16px system-ui}}
form{{max-width:320px;margin:12vh auto;padding:28px;background:#203750;border-radius:16px}}
input,button{{display:block;width:100%;box-sizing:border-box;margin:8px 0 18px;padding:12px;border:0;border-radius:6px}}
button{{background:#7addcf;font-weight:bold}}p{{color:#ffbfaa}}</style>
<form action="/login" method="post"><h2>{html.escape(name)} Studio</h2><p>{error}</p>
<label>Логин<input name="username" autocomplete="username" required></label>
<label>Пароль<input type="password" name="password" autocomplete="current-password" required></label>
<button>Войти</button></form></html>''')

    async def check(request):
        token = request.cookies.get(COOKIE)
        return web.Response(status=204 if sessions.get(token, 0) > time.monotonic() else 401)

    async def login(request):
        if request.method == 'GET':
            return page()
        origin = request.headers.get('Origin', '')
        if origin not in ('http://' + request.host, 'https://' + request.host):
            raise web.HTTPForbidden()
        if request.path == '/logout':
            sessions.pop(request.cookies.get(COOKIE), None)
            response = web.HTTPSeeOther('/login')
            response.del_cookie(COOKIE)
            return response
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
            return page('Проверьте логин и пароль.', 401)
        for token in list(sessions):
            if sessions[token] <= now:
                del sessions[token]
        token = secrets.token_urlsafe(32)
        sessions[token] = now + TTL
        response = web.HTTPSeeOther('/')
        response.set_cookie(COOKIE, token, httponly=True, samesite='Strict', secure=origin.startswith('https:'), max_age=TTL)
        return response

    app.router.add_get('/_session', check)
    app.router.add_get('/login', login)
    app.router.add_post('/login', login)
    app.router.add_post('/logout', login)

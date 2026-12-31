from pathlib import Path
import sys
import unittest

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/engine'))
import studio_auth


class StudioAuthTests(unittest.IsolatedAsyncioTestCase):
    async def test_custom_username_and_logout(self):
        app = web.Application()
        studio_auth.install(app, 'Radio', 'test-pass-123456', 'root')
        async with TestClient(TestServer(app)) as client:
            host = str(client.make_url('/')).rstrip('/')
            page = await client.get('/login')
            self.assertIn('Вход в студию', await page.text())
            self.assertIn("frame-ancestors 'none'", page.headers['Content-Security-Policy'])
            self.assertEqual((await client.get('/login?asset=unknown')).status, 404)
            response = await client.post('/login', data={'username': '"><script>', 'password': 'private-value'},
                                         headers={'Origin': host})
            body = await response.text()
            self.assertIn('&quot;&gt;&lt;script&gt;', body)
            self.assertNotIn('private-value', body)
            for username in ('admin', 'root'):
                response = await client.post('/login', data={'username': username, 'password': 'wrong-password'},
                                             headers={'Origin': host})
                self.assertEqual(response.status, 401)
            response = await client.post('/login', data={'username': 'root', 'password': 'test-pass-123456'},
                                         headers={'Origin': host}, allow_redirects=False)
            self.assertEqual(response.status, 303)
            self.assertEqual((await client.get('/_session')).status, 204)
            await client.post('/logout', headers={'Origin': host}, allow_redirects=False)
            self.assertEqual((await client.get('/_session')).status, 401)


if __name__ == '__main__':
    unittest.main()

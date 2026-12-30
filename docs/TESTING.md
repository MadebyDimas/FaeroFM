# Тесты

```sh
find web/public -name '*.php' -print0 | xargs -0 -n1 php -l
python3 -m py_compile engine/*.py
PYTHONPATH=engine python3 -m unittest discover -s tests -v -p 'test_*.py'
node tests/test_panel.js
node tests/test_site_history.js
node tests/test_site_media_session.js
```

Тесты требуют ffmpeg, Liquidsoap, Node.js, `aiohttp`, `mutagen`, `yt-dlp`, зависимости automix и `audioop-lts` на Python 3.13.
Тест переходов не заменяет прослушивание эфира.

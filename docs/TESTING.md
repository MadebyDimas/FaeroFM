# Локальная сборка и тесты

```sh
git clone https://github.com/MadebyDimas/FaeroFM.git
cd FaeroFM
cp .env.example .env
mkdir Music Jingles Podcasts
# Добавьте несколько треков в Music/
docker compose up -d --build --wait
sudo python3 tests/compose_smoke.py
```

Оставьте `FM_BUILD_CONTEXT` незаданным для сборки из текущего каталога. В `src/engine` находятся движок и Studio, в `src/web` — сайт и API, в `docker` — конфигурация контейнера.

## Тесты

```sh
find src/web/public -name '*.php' -print0 | xargs -0 -n1 php -l
python3 -m py_compile src/engine/*.py
PYTHONPATH=src/engine python3 -m unittest discover -s tests -v -p 'test_*.py'
node tests/test_panel.js
node tests/test_site_history.js
node tests/test_site_media_session.js
```

Тесты требуют ffmpeg, Liquidsoap, Node.js, `aiohttp`, `mutagen`, `yt-dlp`, зависимости automix и `audioop-lts` на Python 3.13.
Тест переходов не заменяет прослушивание эфира.

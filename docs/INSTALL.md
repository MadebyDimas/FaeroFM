# Установка и обновление

## Docker Compose

Для Linux x86-64 используйте актуальный Docker Engine (25+) и Compose. Из корня проекта выполните `./deploy/docker/init.sh` или скопируйте `.env.example` в `.env`. Пример для сайта за HTTPS-прокси:

```dotenv
FM_DOMAIN=radio.example.org
FM_MUSIC_DIR=/srv/radio/Music
FM_JINGLES_DIR=/srv/radio/Jingles
```

Положите несколько треков в каталог музыки. Studio может изменять содержимое подключённых папок. Для локальной проверки оставьте `FM_DOMAIN` пустым. Адрес потока по умолчанию — `/radio.mp3` на сайте. Для отдельного потока задайте `FM_STREAM_URL`, для HTTP или нестандартного порта сайта — `FM_SITE_URL` (имеет приоритет над доменом). DNS и сертификат настройте отдельно.

Запуск: `docker compose up -d --build --wait`. При переходе с прежней версии сначала остановите старый проект командой `docker compose down` со старым файлом Compose, сохраните `.env` и каталоги данных. Пароли Icecast из `.env` имеют приоритет над автоматически созданными. Не запускайте две станции с общей медиатекой и очередью.

### Сеть и интеграции

Nginx внутри контейнера публикует сайт на 127.0.0.1:8080, Studio на 127.0.0.1:7492. Логин Studio — `admin`, пароль — `sudo cat storage/config/fm_studio_password.txt` или заданный вручную `FM_STUDIO_PASSWORD`. Для удалённого доступа используйте `ssh -L 7492:127.0.0.1:7492 user@server`. Проверка: `sudo python3 tests/compose_smoke.py` (при ручном пароле передайте его через окружение).

Проксируйте только сайт, отключите буферизацию для `/radio.mp3`. Для лимитов заказов задайте `FM_TRUSTED_PROXY` равным IP доверенного прокси, видимому контейнеру. Прокси должен перезаписывать X-Real-IP. FaeroAccount и предложения через Telegram в автономной поставке отключены.

### Данные и обновление

Храните приватно `.env`, `storage/config` (включая пароли), `storage/data`, `storage/cache`, `storage/var` и выбранные каталоги медиа. Журналы находятся в `storage/logs`, `storage/icecast-logs` и `docker compose logs`. Для обновления выполните `docker compose build`, затем `docker compose up -d --wait`. При пересоздании станции поток прервётся. Внутри контейнера s6 перезапускает отдельные службы.

## Ручная установка без Docker

Историческая инструкция для Debian 12; установка на чистом сервере **ещё не проверена**.

## Обновление

При обновлении используются `web/public`, `web/app` и `engine`. Музыка, джинглы, `radio.liq`, настройки и очередь хранятся отдельно. Пример структуры для другой установки приведён ниже.

### Установка без контейнеров

1. Установите nginx, PHP-FPM с curl и mbstring, Python 3 с venv, Icecast2,
   Liquidsoap, ffmpeg и Git. В Python нужны `aiohttp` и `mutagen`; для
   анализа автомикса — `numpy` и `librosa`, для автозагрузки — `yt_dlp`.
2. Скопируйте `engine/` в `/opt/faerofm/engine/`, а `web/app/` — в `/var/www/fm.faero.top/app/`, `web/public/` — в веб-корень
   `/var/www/fm.faero.top/site/`. Создайте
   `/opt/faerofm/data`, `/opt/faerofm/config`, `/var/log/faerofm`, `/home/faero-fm/logs`,
   `cache/covers` в веб-корне и каталоги `Music` и `Jingles` в
   `/srv/radio/`. Свяжите `/opt/faerofm/media` с `/srv/radio` до генерации конфигурации. Дайте процессам нужные права.
3. Настройте Icecast с уникальными паролями и потоком `/radio.mp3`.
   Создайте `/etc/faerofm/secrets.env` с правами `0600` и
   `/etc/fm.faero.top/secrets.php` по примерам в `deploy/examples/`.
   Admin-пароли должны совпадать с Icecast. Source-пароль для генератора —
   не менее 16 латинских букв и цифр.
4. Настройте nginx и PHP-FPM. Запретите доступ к `/cache/`, кроме
   `/cache/covers/`, а также к скрытым и служебным файлам. Проксируйте
   только поток Icecast, не его `/admin/`. Для HTTPS-сайта нужен HTTPS-поток.
5. Проверьте примеры служб в `deploy/systemd/`, адаптируйте их под сервер
   и запустите Icecast, движок и панель. Примеры служб работают от root.

Пример создания Python-окружения для панели:

```sh
python3 -m venv /opt/faerofm/venv
/opt/faerofm/venv/bin/pip install aiohttp mutagen
```

Для своей станции вручную настройте домены и пути, проверьте ссылки, поток,
обложки и права на материалы. Подробности — в [LICENSING.md](LICENSING.md).

**Не открывайте порты панели `7492` и Liquidsoap telnet `8004` в интернет.**
Для доступа к панели используйте SSH-туннель:

```sh
ssh -L 7492:127.0.0.1:7492 user@server
```

После запуска проверьте службы, сайт, `/api/status.php`, поток и заказ трека.

## Тесты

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

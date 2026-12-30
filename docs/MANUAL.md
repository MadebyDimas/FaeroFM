# Ручная установка без Docker

Историческая инструкция для Debian 12; установка на чистом сервере **ещё не проверена**.

## Структура проекта

При обновлении используются `src/web/public`, `src/web/app` и `src/engine`. Музыка, джинглы, `radio.liq`, настройки и очередь хранятся отдельно. Пример структуры для другой установки приведён ниже.

## Установка

1. Установите nginx, PHP-FPM с curl и mbstring, Python 3 с venv, Icecast2,
   Liquidsoap, ffmpeg и Git. В Python нужны `aiohttp` и `mutagen`; для
   анализа автомикса — `numpy` и `librosa`, для автозагрузки — `yt_dlp`.
2. Скопируйте `src/engine/` в `/opt/faerofm/engine/`, а `src/web/app/` — в `/var/www/fm.faero.top/app/`, `src/web/public/` — в веб-корень
   `/var/www/fm.faero.top/site/`. Создайте
   `/opt/faerofm/data`, `/opt/faerofm/config`, `/var/log/faerofm`, `/home/faero-fm/logs`,
   `cache/covers` в веб-корне и каталоги `Music` и `Jingles` в
   `/srv/radio/`. Свяжите `/opt/faerofm/media` с `/srv/radio` до генерации конфигурации. Дайте процессам нужные права.
3. Настройте Icecast с уникальными паролями и потоком `/radio.mp3`.
   Создайте `/etc/faerofm/secrets.env` с правами `0600` и
   `/etc/fm.faero.top/secrets.php` по примерам в `docs/manual/examples/`.
   Admin-пароли должны совпадать с Icecast. Source-пароль для генератора —
   не менее 16 латинских букв и цифр.
4. Настройте nginx и PHP-FPM. Запретите доступ к `/cache/`, кроме
   `/cache/covers/`, а также к скрытым и служебным файлам. Проксируйте
   только поток Icecast, не его `/admin/`. Для HTTPS-сайта нужен HTTPS-поток.
5. Проверьте примеры служб в `docs/manual/systemd/`, адаптируйте их под сервер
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

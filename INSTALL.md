# Установка и обновление

Инструкция для Debian 12; установка на чистом сервере **ещё не проверена**.

## Обновление

Один раз из корня репозитория:

```sh
sudo ln -s "$(pwd)/deploy/update.py" /usr/local/bin/faerofm-update
```

```sh
sudo faerofm-update
```

Добавьте `--dry-run` для проверки. Обновления берутся из `origin/main`;
репозиторий должен быть чистым. Перед первым запуском не делайте `git pull`.

Обновлятор не перезаписывает локальные изменения, музыку, данные, секреты и кэш.
Зависимости, systemd, nginx, Icecast и `radio.liq` обновляются отдельно.
Перезапуск эфира блокируется при слушателях или заказах; автоматического
отката нет. Для других путей и имён служб обновлятор нужно адаптировать.

## Установка

1. Установите nginx, PHP-FPM с curl и mbstring, Python 3 с venv, Icecast2,
   Liquidsoap, ffmpeg и Git. В Python нужны `aiohttp` и `mutagen`; для
   анализа автомикса — `numpy` и `librosa`, для автозагрузки — `yt_dlp`.
2. Скопируйте `engine/` в `/opt/faerofm/`, а `site/` — в веб-корень
   `/home/faero-fm/htdocs/fm.faero.top/`. Создайте
   `/opt/faerofm/data`, `/var/log/faerofm`, `/home/faero-fm/logs`,
   `cache/covers` в веб-корне и каталоги `Music` и `Jingles` в
   `/srv/Data/Faero.Top/FaeroFM/`. Дайте процессам нужные права.
3. Настройте Icecast с уникальными паролями и потоком `/radio.mp3`.
   Создайте `/etc/faerofm/secrets.env` с правами `0600` и
   `/home/faero-fm/secrets.php` по примерам в `deploy/examples/`.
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
find site -name '*.php' -print0 | xargs -0 -n1 php -l
python3 -m py_compile engine/*.py
cd engine
python3 -m unittest discover -v -p 'test_*.py'
node test_panel.js
```

Тесты требуют ffmpeg, Liquidsoap, Node.js, `aiohttp` и `mutagen`.
Тест переходов не заменяет прослушивание эфира.

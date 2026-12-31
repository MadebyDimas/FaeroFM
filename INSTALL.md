# Установка и настройка FaeroFM

[Запуск](#запуск) · [Конфигурация](#конфигурация) · [Домен и поток](#домен-и-поток) · [Оформление](#оформление) · [Звук и джинглы](#звук-и-джинглы) · [Обновление](#обновление) · [Данные и восстановление](#данные-и-восстановление) · [Диагностика](#диагностика)

## Запуск

Linux · Docker Engine 25+ · Docker Compose v2 с поддержкой `--wait`

```sh
mkdir FaeroFM && cd FaeroFM
curl -fsSLO https://raw.githubusercontent.com/MadebyDimas/FaeroFM/main/docker-compose.yml
mkdir Music Jingles Podcasts
```

**`.env` для сборки из GitHub:**

```dotenv
FM_BUILD_CONTEXT=https://github.com/MadebyDimas/FaeroFM.git#main
FM_NAME=FaeroFM
FM_DOMAIN=
FM_MUSIC_DIR=./Music
FM_JINGLES_DIR=./Jingles
FM_PODCASTS_DIR=./Podcasts
```

**Треки:** `Music/` или `FM_MUSIC_DIR`. Форматы: MP3, FLAC, M4A, OGG, WAV.

```sh
chmod 600 .env
docker compose up -d --build --wait
```

**Локальная сборка из клона:** `cp .env.example .env`, без `FM_BUILD_CONTEXT`.

| Сервис | Адрес по умолчанию |
| --- | --- |
| Сайт | http://127.0.0.1:8080/ |
| Studio | http://127.0.0.1:7492/ |
| MP3-поток | http://127.0.0.1:8080/radio.mp3 |
| Плейлисты | [M3U](http://127.0.0.1:8080/playlist.m3u) · [PLS](http://127.0.0.1:8080/playlist.pls) |
| Статус эфира | http://127.0.0.1:8080/api/status.php |
| Документация API | http://127.0.0.1:8080/apidocs |

**Studio:** `admin` · Пароль при автоматической генерации:

```sh
sudo cat Data/Config/fm_studio_password.txt
```

## Конфигурация

Применить изменения `.env`: `docker compose up -d --wait`. При смене `FM_BUILD_CONTEXT` добавьте `--build`.

### Станция и ссылки

| Параметр | По умолчанию | Назначение |
| --- | --- | --- |
| `FM_NAME` | `FaeroFM` | Название на сайте, в Studio, API и плейлистах. |
| `FM_DESCRIPTION` | Значение `FM_NAME` | Описание под плеером, в метатегах сайта и в потоке. |
| `FM_ICY_NAME` | Значение `FM_NAME` | Отдельное название потока для внешних плееров. |
| `FM_GENRE` | `Radio` | Жанр в метаданных Icecast. |
| `FM_BITRATE` | `192` | Битрейт MP3-потока, кбит/с: 64, 80, 96, 112, 128, 160, 192, 224, 256 или 320. |
| `FM_CONTACT` | Пусто | Ссылка «Связаться»: `mailto:`, HTTP или HTTPS. |
| `FM_COMMUNITY` | Пусто | Ссылка «Сообщество» внизу сайта. |
| `FM_LINKS` | Пусто | Дополнительные ссылки в формате JSON: подпись и HTTP(S)-адрес. |

```dotenv
FM_NAME=FaeroFM
FM_DESCRIPTION=Радио, которое вернёт тебя в лучшие времена.
FM_ICY_NAME=FaeroFM - old hits. Good memories.
FM_GENRE=Retro, Dance 2000s
FM_CONTACT=mailto:studio@example.org
FM_COMMUNITY=https://community.example.org
FM_LINKS='{"Новости":"https://example.org/news","Расписание":"https://example.org/shows"}'
```

`FM_NAME` — до 64 символов, первый символ — буква или цифра. Допустимы пробелы, точки, скобки, дефисы, `+` и `_`. Описание, название потока и жанр — до 240 символов каждое, без переносов строк, двойных кавычек, обратной косой черты и `#`.

### Заказы

| Параметр | По умолчанию | Интервал |
| --- | --- | --- |
| `FM_REQUEST_MINUTES` | `20` | Между заказами с одного IP, 0–1440 мин. |
| `FM_REPEAT_MINUTES` | `60` | Между заказами одной песни, 0–1440 мин. |
| `FM_GLOBAL_COOLDOWN` | `0` | Между любыми заказами, 0–86400 с. |

`0` отключает соответствующий таймер. Проверки текущего эфира, очереди и недавней истории действуют отдельно.

### Медиатека

| Параметр | По умолчанию | Содержимое |
| --- | --- | --- |
| `FM_MUSIC_DIR` | `./Music` | Основная музыкальная библиотека. |
| `FM_JINGLES_DIR` | `./Jingles` | Джинглы для вставки между треками. |
| `FM_PODCASTS_DIR` | `./Podcasts` | Аудиофайлы выпусков подкастов. |

Пути относительно `docker-compose.yml` или абсолютные пути на хосте:

```dotenv
FM_MUSIC_DIR=/srv/radio/Music
FM_JINGLES_DIR=/srv/radio/Jingles
FM_PODCASTS_DIR=/srv/radio/Podcasts
```

Studio имеет доступ на запись и удаление. Расписание подкастов: `Data/Database/podcasts.json`.

В разделе «Подкасты» плеер в карточке проигрывает запись только в браузере. «В эфир сейчас» после подтверждения прерывает текущую передачу и отменяет запланированный выход этого выпуска. После эфира можно назначить повтор. Время указывается по часам браузера.

Studio извлекает обложку из аудио. Нажмите на неё, чтобы загрузить свою. «Вернуть из аудио» восстанавливает встроенную картинку. После подтверждения Studio безвозвратно удаляет выпуск, его аудиофайл, обложки и расписание.

### Docker

| Параметр | По умолчанию | Назначение |
| --- | --- | --- |
| `FM_BUILD_CONTEXT` | `.` | Источник сборки: локальный каталог или Git URL. `#main` берёт текущую ветку `main`. |
| `FM_IMAGE` | `faerofm:local` | Имя и тег собранного образа. |
| `FM_CONTAINER_NAME` | `FaeroFM` | Имя контейнера в Docker. Имя сервиса в Compose всегда `station`. |
| `FM_MEMORY` | `4g` | Верхний предел памяти для всей станции, включая анализ треков. |

Для каждой станции на одном хосте задайте отдельные `COMPOSE_PROJECT_NAME`, `FM_CONTAINER_NAME`, порты и каталог `Data/`.

### Пароли и доступ

| Параметр | Назначение | Требования |
| --- | --- | --- |
| `FM_STUDIO_USER` | Логин администратора Studio | По умолчанию `admin`, до 64 символов без пробелов. |
| `FM_STUDIO_PASSWORD` | Пароль администратора Studio | 12–72 байта в UTF-8, без переноса строки. |
| `ICECAST_SOURCE_PASS` | Подключение Liquidsoap к Icecast | От 16 латинских букв и цифр. |
| `ICECAST_ADMIN_PASS` | Административный API Icecast | От 16 символов, отличается от пароля источника. |

Приоритет: `.env` → `Data/Config/` → генерация при первом запуске. Файлы паролей: `fm_studio_password.txt`, `icecast_source_pass.txt`, `icecast_admin_pass.txt`. Значения из `.env` их не перезаписывают.

Сессия Studio — 12 часов, до выхода или перезапуска движка. Лимит входа — 8 попыток в минуту на станцию.

### FaeroAccount

Опциональный вход слушателей. Клиент `fm`, адрес возврата — `https://<домен станции>/account/callback`. Для подключения обязательны все три параметра и HTTPS на стороне станции, входа и API.

| Параметр | Значение |
| --- | --- |
| `FM_ACCOUNT_URL` | Адрес страницы входа, например `https://id.example.org`, без пути и завершающего `/`. |
| `ID_API_URL` | Полный адрес API, например `https://id.example.org/v1/account`. |
| `ID_CLIENT_KEY` | Секретный ключ клиента `fm`. |

## Домен и поток

| Параметр | По умолчанию | Назначение |
| --- | --- | --- |
| `FM_DOMAIN` | Пусто | Домен без схемы и пути. Формирует адрес `https://<домен>`. |
| `FM_SITE_URL` | Из `FM_DOMAIN` или `http://127.0.0.1:8080` | Полный адрес сайта без пути. Имеет приоритет над `FM_DOMAIN`. |
| `FM_STREAM_URL` | Адрес сайта + `/radio.mp3` | Публичный URL потока для сайта, API и плейлистов. |
| `FM_WEB_PORT` | `8080` | Локальный порт сайта и потока. Используется и в локальном URL, если домен не задан. |
| `FM_STUDIO_PORT` | `7492` | Локальный порт Studio. |
| `FM_TRUSTED_PROXY` | Пусто | IP доверенного прокси, от которого принимается `X-Real-IP` для лимитов заказов. |
| `FM_STREAM_PROXY` | Пусто | IP прокси, подключённого напрямую к Icecast и заменяющего User-Agent на `FM-Client/<IP> <плеер>`. Для обычного HTTP-прокси оставьте пустым. |

**Один домен:** `FM_DOMAIN=radio.example.org` → `https://radio.example.org/radio.mp3`.

**Отдельный домен потока:**

```dotenv
FM_DOMAIN=radio.example.org
FM_STREAM_URL=https://stream.example.org/radio.mp3
```

**Локальный HTTP:** `FM_SITE_URL=http://radio.lan:8080`. Привязка обоих портов Compose — `127.0.0.1`.

**Nginx** · Блок `server` на хосте станции:

```nginx
location / {
    proxy_pass http://127.0.0.1:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
}

location = /radio.mp3 {
    proxy_pass http://127.0.0.1:8080/radio.mp3;
    proxy_buffering off;
    proxy_read_timeout 1h;
}
```

Для отдельного домена потока добавьте `location = /radio.mp3` в его HTTPS-блок `server`. Studio оставьте вне публичного доступа.

## Оформление

| Файл | Назначение |
| --- | --- |
| `Data/Branding/logo.png` | Логотип сайта и Studio. При смене названия без логотипа выводится текст. |
| `Data/Branding/cover.png` | Обложка по умолчанию для треков без изображения. |
| `Data/Branding/theme.css` | Дополнительные стили сайта. |

До 8 МиБ на файл. Применить оформление:

```sh
docker compose up -d --force-recreate --wait
```

## Звук и джинглы

`Data/Config/config.json` · API Studio: `/api/sound/config` (требуется сессия).

- `GET` — текущие значения.
- `POST` — JSON с изменёнными полями. **Перезапускает эфир.**

| Поле | По умолчанию | Назначение и диапазон |
| --- | --- | --- |
| `crossfade_duration` | `4.5` | Длительность перекрытия треков, 0–30 с. |
| `fade_in` | `3.5` | Нарастание громкости следующего трека, 0–30 с. |
| `fade_out` | `4.0` | Затухание предыдущего трека, 0–30 с. |
| `silence_threshold` | `-45` | Порог тишины при анализе начала и конца трека в Automix, от −60 до −25 дБ. |
| `silence_max_blank` | `1.0` | Сохраняется для совместимости. Сейчас не влияет на обработку звука. |
| `compressor_threshold` | `-13` | Порог компрессора, от −60 до 0 дБ. |
| `compressor_ratio` | `2` | Коэффициент компрессии от 1 до 20. Значение `2` означает 2:1. |
| `compressor_gain` | `1.5` | Усиление после компрессии, от −24 до +24 дБ. |
| `limiter_threshold` | `-1` | Порог ограничения пиков, от −60 до 0 дБ. |
| `jingle_enabled` | `true` | Автоматическая вставка джинглов. |
| `jingle_interval` | `4` | Число треков между джинглами, целое от 1 до 100. |

Studio → «Джинглы»: включение и интервал вставок. Длительность переходов с джинглами задаётся отдельно от музыкальных переходов.

При смене `silence_threshold` Automix пересчитает границы тишины при следующем анализе. Если ключ отсутствует в `config.json`, анализатор использует −50 дБ.

`Data/Config/radio.liq` перезаписывается при генерации.

## Обновление

Сборка проходит без остановки эфира. При замене контейнера поток кратковременно прервётся.

### Сборка с GitHub (`FM_BUILD_CONTEXT`)

```sh
curl -fsSL https://raw.githubusercontent.com/MadebyDimas/FaeroFM/main/docker-compose.yml -o compose.new.yml
docker compose -f compose.new.yml config -q &&
  docker compose -f compose.new.yml build &&
  mv compose.new.yml docker-compose.yml &&
  docker compose up -d --wait
docker compose ps
```

### Локальный клон

```sh
git pull --ff-only && docker compose build && docker compose up -d --wait
docker compose ps
```

## Данные и восстановление

| Каталог | Что хранится |
| --- | --- |
| `Data/Config/` | Пароли, настройки звука и конфигурация Liquidsoap. |
| `Data/Database/` | Библиотека, очередь, история, статистика, ротация и расписание подкастов. |
| `Data/Cache/` | Обложки, **оценки и журнал заказов**. Включайте в резервную копию. |
| `Data/Branding/` | Оформление станции. |
| `Data/Automix/` | Восстанавливаемые результаты анализа треков. |
| `Data/Logs/` | Журналы движка и Icecast, история слушателей. |

1. Остановите станцию: `docker compose stop`.
2. Скопируйте `docker-compose.yml`, `.env`, `Data/` и медиатеку с сохранением прав. Для локальной сборки включите исходники.
3. На целевом хосте проверьте абсолютные пути в `.env` и запустите `docker compose up -d --build --wait`.

## Диагностика

```sh
docker compose ps
docker compose logs --tail 100 station
curl -fsS http://127.0.0.1:8080/api/status.php
```

| Симптом | Что проверить |
| --- | --- |
| `Dockerfile` не найден | `FM_BUILD_CONTEXT` для удалённой сборки или каталог локального клона. |
| Эфир не запускается | Путь `FM_MUSIC_DIR`, права чтения, наличие поддерживаемых треков и журналы `Data/Logs/Radio/`. |
| В плейлисте указан `127.0.0.1` | `FM_SITE_URL` имеет приоритет над `FM_DOMAIN`. Отдельный адрес потока задаёт `FM_STREAM_URL`. |
| У слушателей общий лимит заказов | Заголовок `X-Real-IP` и IP прокси в `FM_TRUSTED_PROXY`. |
| Пароль из файла не подходит | Значение `FM_STUDIO_PASSWORD` в `.env` и лимит попыток входа. |
| Контейнер завершается при запуске | Ошибки проверки URL, названия, паролей и оформления в `docker compose logs station`. |

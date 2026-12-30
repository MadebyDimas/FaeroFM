# Установка FaeroFM

Linux, Docker Engine 25+, Docker Compose v2.

```sh
mkdir FaeroFM && cd FaeroFM
curl -fsSLO https://raw.githubusercontent.com/MadebyDimas/FaeroFM/main/docker-compose.yml
mkdir Music Jingles Podcasts
```

Создайте `.env` рядом с `docker-compose.yml`:

```dotenv
FM_BUILD_CONTEXT=https://github.com/MadebyDimas/FaeroFM.git#main
FM_NAME=FaeroFM
FM_DOMAIN=
FM_MUSIC_DIR=./Music
FM_JINGLES_DIR=./Jingles
FM_PODCASTS_DIR=./Podcasts
```

Добавьте треки в `Music/` или укажите путь к медиатеке в `FM_MUSIC_DIR`. Джинглы и подкасты необязательны.

```sh
docker compose up -d --build --wait
```

| Сервис | Локальный адрес |
| --- | --- |
| Сайт | http://127.0.0.1:8080/ |
| MP3-поток | http://127.0.0.1:8080/radio.mp3 |
| Studio | http://127.0.0.1:7492/ |

**Studio:** логин `admin`, пароль — в `Data/Config/fm_studio_password.txt`.

**Домен:** укажите `FM_DOMAIN=radio.example.org` и настройте HTTPS-прокси на `127.0.0.1:8080`. Для `/radio.mp3` отключите буферизацию.

**Оформление:** `Data/Branding/logo.png`, `cover.png`, `theme.css`.

[Все настройки](../.env.example) · [Обновление и перенос данных](UPDATE.md) · [Сборка из исходников](TESTING.md) · [Без Docker](MANUAL.md)

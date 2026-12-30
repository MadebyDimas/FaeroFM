# Обновление через Docker Compose

Для установки из двух файлов обновите Compose и пересоберите станцию. Оставьте свой `.env` с `FM_BUILD_CONTEXT`.

```sh
curl -fsS https://raw.githubusercontent.com/MadebyDimas/FaeroFM/main/docker-compose.yml -o compose.new.yml
docker compose -f compose.new.yml config -q && mv compose.new.yml docker-compose.yml
docker compose build
docker compose up -d --wait
```

Сборка может идти во время эфира. При замене контейнера слушателям придётся переподключиться.

## Переход со старой структуры `storage/`

Сохраните `.env`, `Data/` и папки с медиа. Если вы переходите с версии, где был каталог `storage/`, сначала выполните `docker compose down` со старым файлом Compose. Перенесите данные в пустые каталоги по таблице ниже. В `.env` измените старые пути `./storage/media/...` на `./Music`, `./Jingles` и `./Podcasts`. Абсолютные пути к внешней медиатеке оставьте как есть.

| Старый каталог | Новый каталог |
| --- | --- |
| `storage/media/Music`, `Jingles`, `Podcasts` | `Music`, `Jingles`, `Podcasts` в корне станции |
| `storage/media/Automix` | `Data/Automix` |
| `storage/branding` | `Data/Branding` |
| `storage/config` | `Data/Config` |
| `storage/data` | `Data/Database` |
| `storage/var` | `Data/Database/Web` |
| `storage/cache` | `Data/Cache` |
| `storage/logs`, `storage/icecast-logs` | `Data/Logs/Radio`, `Data/Logs/Icecast` |

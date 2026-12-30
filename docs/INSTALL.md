# Как запустить FaeroFM

Для первого запуска хватит компьютера с Linux и нескольких треков. Домен можно подключить позже. Сайт, Studio и эфир работают в одном контейнере.

## 1. Скачайте два файла

На Linux понадобятся `curl`, [Docker Engine](https://docs.docker.com/engine/install/) версии 25 или новее и [Docker Compose](https://docs.docker.com/compose/install/linux/). Если Docker требует прав администратора, добавляйте `sudo` перед `docker compose`.

Для новой станции выполните:

```sh
mkdir FaeroFM && cd FaeroFM
base=https://raw.githubusercontent.com/MadebyDimas/FaeroFM/main
curl -fLO "$base/docker-compose.yml"
curl -fsS "$base/.env.example" -o .env
printf '\nFM_BUILD_CONTEXT=https://github.com/MadebyDimas/FaeroFM.git#main\n' >> .env
chmod 600 .env
mkdir Music Jingles Podcasts
```

Все дальнейшие команды выполняйте из `FaeroFM`. В `.env` находятся настройки, а `docker-compose.yml` описывает запуск станции. Docker сам загрузит исходники с GitHub при сборке. Для работы с локальным кодом см. [инструкцию для разработчиков](TESTING.md).

## 2. Добавьте музыку

Скопируйте несколько треков в `Music/`. Подойдут MP3, FLAC, M4A, OGG и WAV. В `Jingles/` можно добавить джинглы, в `Podcasts/` — подкасты. Эти две папки можно оставить пустыми.

Если музыка уже хранится на сервере, укажите пути к папкам в `.env` и оставьте файлы на месте. Например:

```dotenv
FM_MUSIC_DIR=/srv/radio/Music
FM_JINGLES_DIR=/srv/radio/Jingles
```

**Studio может изменять и удалять файлы в этих папках.** Для пробного запуска лучше взять копии нескольких песен.

## 3. Запустите станцию

```sh
docker compose up -d --wait
```

При первом запуске Docker скачает зависимости и соберёт образ. После запуска откройте сайт и нажмите кнопку воспроизведения. В каталоге станции появится папка `Data/`:

```text
FaeroFM/
├── docker-compose.yml
├── .env
├── Music/
├── Jingles/
├── Podcasts/
└── Data/
    ├── Branding/   — логотип, обложка и стили
    ├── Automix/    — результаты анализа треков
    ├── Config/     — пароли и настройки звука
    ├── Cache/      — обложки, оценки и журнал заказов
    ├── Logs/       — журналы станции и Icecast
    └── Database/   — очередь, история и статистика
```

| Что открыть | Адрес на компьютере со станцией |
| --- | --- |
| Сайт и заказы песен | [http://127.0.0.1:8080/](http://127.0.0.1:8080/) |
| Прямая ссылка на MP3-поток | [http://127.0.0.1:8080/radio.mp3](http://127.0.0.1:8080/radio.mp3) |
| Studio — управление станцией | [http://127.0.0.1:7492/](http://127.0.0.1:7492/) |

**Вход в Studio:** логин `admin`. Чтобы посмотреть пароль, выполните на сервере:

```sh
sudo cat Data/Config/fm_studio_password.txt
```

Пароль создаётся один раз. Если вы задали `FM_STUDIO_PASSWORD` в `.env`, используйте его.

### Если станция работает на удалённом сервере

По умолчанию оба порта доступны только на самом сервере. На своём компьютере откройте терминал и выполните команду, заменив `user@server` на ваш логин и адрес сервера:

```sh
ssh -N -L 8080:127.0.0.1:8080 -L 7492:127.0.0.1:7492 user@server
```

Пока соединение открыто, адреса из таблицы работают в вашем браузере. Для завершения нажмите `Ctrl+C`. Станция продолжит вещать.

## Как подключить домен

1. Направьте DNS-запись домена на сервер и настройте для него HTTPS на обратном прокси.
2. Передавайте запросы сайта на `http://127.0.0.1:8080`. Для `/radio.mp3` отключите буферизацию. Порт Studio `7492` оставьте закрытым для интернета.
3. В `.env` укажите домен без `https://` и без пути:

   ```dotenv
   FM_DOMAIN=radio.example.org
   ```

4. Выполните `docker compose up -d --wait`.

В этом примере сайт откроется по адресу `https://radio.example.org`, а поток — `https://radio.example.org/radio.mp3`. Само изменение `.env` не выпускает сертификат и не настраивает DNS.

Для HTTP или нестандартного порта задайте полный адрес сайта в `FM_SITE_URL`. Он имеет приоритет над `FM_DOMAIN`. Если поток уже доступен на отдельном домене, укажите его полный адрес в `FM_STREAM_URL`.

## Как изменить название и оформление

Настройки станции находятся в `.env`. Меняйте только нужные строки:

```dotenv
FM_NAME=FaeroFM
FM_DESCRIPTION=Музыка нулевых
FM_GENRE=Retro
FM_CONTACT=mailto:studio@example.org
FM_COMMUNITY=https://community.example.org
FM_LINKS='{"Новости":"https://example.org/news","Расписание":"https://example.org/shows"}'
```

`FM_NAME` используется на сайте, в Studio и в плеерах. Допустимы до 64 символов: буквы, цифры, пробелы, точки, скобки, дефис, плюс и подчёркивание. Начните с буквы или цифры. Для отдельного названия в плеерах есть `FM_ICY_NAME`.

Собственные файлы оформления положите в `Data/Branding/`:

| Файл | Назначение |
| --- | --- |
| `logo.png` | Логотип сайта и Studio |
| `cover.png` | Обложка для треков без картинки |
| `theme.css` | Дополнительные стили сайта |

Размер каждого файла — до 8 МиБ. Чтобы применить изменения, пересоздайте контейнер. Эфир ненадолго прервётся.

```sh
docker compose up -d --force-recreate --wait
```

### Дополнительные настройки

- `FM_WEB_PORT` и `FM_STUDIO_PORT` меняют локальные порты сайта и Studio. При смене портов обновите адреса в прокси и SSH-туннеле.
- `FM_TRUSTED_PROXY` — IP доверенного прокси, который видит контейнер. Для корректных лимитов заказов прокси должен перезаписывать заголовок `X-Real-IP`.
- FaeroAccount нужен только для входа слушателей через этот сервис. Зарегистрируйте у оператора клиент `fm` с адресом возврата `https://ваш-домен/account/callback`. Укажите `FM_ACCOUNT_URL` (адрес входа без завершающего `/`), `ID_API_URL` (полный адрес API) и `ID_CLIENT_KEY` (секрет клиента). Все три сайта — станция, вход и API — должны использовать HTTPS. В Studio действует отдельный пароль.

## Обновление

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

Для установки из двух файлов обновите Compose и пересоберите станцию. Оставьте свой `.env` с `FM_BUILD_CONTEXT`.

```sh
curl -fsS https://raw.githubusercontent.com/MadebyDimas/FaeroFM/main/docker-compose.yml -o compose.new.yml
docker compose -f compose.new.yml config -q && mv compose.new.yml docker-compose.yml
docker compose build
docker compose up -d --wait
```

Сборка может идти во время эфира. При замене контейнера слушателям придётся переподключиться.

## Если что-то не работает

```sh
docker compose ps
docker compose logs --tail 80 station
```

- **Сайт не открывается с другого компьютера.** Используйте SSH-туннель или настройте домен. Адрес `127.0.0.1` всегда указывает на устройство, где открыт браузер.
- **Нет эфира.** Проверьте путь `FM_MUSIC_DIR`, регистр букв в названии папки и доступность треков для чтения.
- **Порт занят.** Измените `FM_WEB_PORT` или `FM_STUDIO_PORT` в `.env` и выполните `docker compose up -d --wait`.

[Ручная установка без Docker](MANUAL.md) · [Тесты для разработчиков](TESTING.md) · [Лицензия](LICENSING.md)

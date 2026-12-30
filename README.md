
<p align="center">
  <a href="https://fm.faero.top"><img src="web/public/files/img/logo-readme.png" alt="FaeroFM" width="470"></a>
</p>

<p align="center">
  <a href="https://fm.faero.top">Сайт</a> &nbsp;&middot;&nbsp;
  <a href="https://t.me/FaeroTop">Telegram</a> &nbsp;&middot;&nbsp;
  <a href="https://github.com/MadebyDimas/FaeroFM/issues">Баги и предложения</a>
</p>

FaeroFM — некоммерческое фанатское интернет-радио для тех, кто помнит или хочет впервые услышать музыку нулевых. Станцию можно слушать в браузере или через Winamp, AIMP, VLC и другие плееры. Сайт сделан с оглядкой на старые устройства и браузеры, включая Internet Explorer 6.

В репозитории находятся исходные коды сайта, API, панели управления и движка вещания.

## Запуск в Docker Compose

На Linux с Docker Compose v2.20.2+ выполните из корня репозитория:

```sh
./deploy/docker/init.sh
# Добавьте свои треки в storage/media/Music/ и проверьте адреса в .env
sudo docker compose up -d --build --wait
```

[Сайт](http://127.0.0.1:8080/) · [Поток MP3](http://127.0.0.1:8080/radio.mp3) · [Studio](http://127.0.0.1:7492/)

В одном контейнере работают Nginx, PHP-FPM, Python, Liquidsoap и Icecast под управлением s6-overlay. В `.env` задайте `FM_DOMAIN`, `FM_MUSIC_DIR` и `FM_JINGLES_DIR`. Для локального запуска оставьте домен пустым. Название станции задаётся через `FM_NAME`, логотип, обложка и CSS — в `storage/branding/`. Логин Studio — `admin`, пароль после запуска — в `storage/config/fm_studio_password.txt`.

Медиатека, джинглы и ключи в репозиторий не входят. Studio даёт полный доступ к медиатеке. Оставьте её на localhost. Для публичного сайта настройте прокси и собственные адреса; интеграции FaeroAccount и Telegram требуют отдельной настройки.

- [Установка](docs/INSTALL.md)
- [Безопасность](docs/SECURITY.md)
- [Лицензия](docs/LICENSING.md)

Помните, это на 70% вайбкод))))0))

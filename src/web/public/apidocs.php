<?php
require_once __DIR__.'/api/lib/station.php';
$docSite = htmlspecialchars(FM_SITE, ENT_QUOTES, 'UTF-8');
$docStream = htmlspecialchars(FM_STREAM, ENT_QUOTES, 'UTF-8');
ini_set('display_errors', '0');
error_reporting(E_ALL & ~E_NOTICE & ~E_DEPRECATED & ~E_STRICT);
ini_set('log_errors', '1');
ini_set('error_log', '/var/log/php-sites/fm.faero.top.log');

header("Cache-Control: no-cache, no-store, must-revalidate");
header("Pragma: no-cache");
header("Expires: 0");
?>
<!DOCTYPE html>
<!--[if lt IE 7]><html class="ua-ie ua-ie6 lt-ie7" lang="ru"><![endif]-->
<!--[if IE 7]><html class="ua-ie ua-ie7" lang="ru"><![endif]-->
<!--[if IE 8]><html class="ua-ie ua-ie8" lang="ru"><![endif]-->
<!--[if (gte IE 9)|!(IE)]><!--><html lang="ru"><!--<![endif]-->
<head>
    <meta http-equiv="Content-Type" content="text/html; charset=utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
    <title>Документация API — <?= FM_NAME ?></title>
    <link rel="shortcut icon" href="/icons/radio.gif?v=2" type="image/gif">
    <link rel="icon" href="/icons/radio.gif?v=2" type="image/gif">
    <meta http-equiv="X-UA-Compatible" content="IE=edge,chrome=1">
    <meta name="description" content="<?= fmEsc(FM_DESCRIPTION) ?>">
    <meta name="keywords" content="<?= FM_NAME ?>, radio, интернет радио">
    <link rel="stylesheet" type="text/css" href="/fonts/ubuntu.css?v=1">
    <link rel="stylesheet" type="text/css" href="/fonts/fira-sans-condensed.css?v=1">
    <link rel="stylesheet" type="text/css" href="/files/css/player.css?v=<?= filemtime(__DIR__.'/files/css/player.css') ?>">
    <link rel="stylesheet" type="text/css" href="/files/css/mobile.css?v=<?= filemtime(__DIR__.'/files/css/mobile.css') ?>">
    <style>
        button, input[type="button"], input[type="submit"], input[type="reset"], .cta-btn, button.cta-btn, .y-btn-grad2 {
            -webkit-appearance: none !important;
            -moz-appearance: none !important;
            appearance: none !important;
            border-radius: 0 !important;
            -webkit-border-radius: 0 !important;
            -moz-border-radius: 0 !important;
        }

        .api-category {
            background: #111111;
            border: 1px solid #333333;
            padding: 16px 20px;
            margin-bottom: 22px;
            box-sizing: border-box;
            /* IE6 hasLayout and width fix */
            *zoom: 1;
            _width: 808px;
        }
        .api-category-title {
            font-size: 17px;
            font-weight: bold;
            color: #fcc42e;
            margin-bottom: 10px;
            border-bottom: 1px solid #292929;
            padding-bottom: 6px;
            *zoom: 1;
        }
        .api-category-desc {
            font-size: 13px;
            color: #dedbd2;
            line-height: 1.6;
            margin-bottom: 12px;
        }
        .api-general-list {
            margin: 0 0 12px 0;
            padding: 0 0 0 20px;
            color: #dedbd2;
            font-size: 13px;
            line-height: 1.6;
        }
        .api-general-list li {
            margin-bottom: 5px;
        }
        .api-category-desc a,
        .api-category-desc a:visited {
            color: #dedbd2 !important;
            text-decoration: underline !important;
        }
        .api-category-desc a:hover {
            color: #fcc42e !important;
        }
        .url-box {
            background: #000000;
            border: 1px solid #d49f05;
            padding: 8px 12px;
            font-family: 'Consolas', 'Courier New', monospace !important;
            font-size: 13px;
            color: #fcc42e;
            word-break: break-all;
            margin: 8px 0 12px 0;
            display: block;
            box-sizing: border-box;
            /* IE6 box model */
            *width: auto;
            _width: auto;
            *zoom: 1;
        }
        .badge-get {
            display: inline-block;
            background: #1b5e20;
            color: #a5d6a7;
            border: 1px solid #2e7d32;
            font-size: 11px;
            padding: 1px 7px;
            font-weight: bold;
            font-family: 'Consolas', 'Courier New', monospace !important;
            margin-right: 6px;
            vertical-align: middle;
            *display: inline;
            *zoom: 1;
        }
        .badge-post {
            display: inline-block;
            background: #b26a00;
            color: #fff3e0;
            border: 1px solid #e65100;
            font-size: 11px;
            padding: 1px 7px;
            font-weight: bold;
            font-family: 'Consolas', 'Courier New', monospace !important;
            margin-right: 6px;
            vertical-align: middle;
            *display: inline;
            *zoom: 1;
        }
        .badge-stream {
            display: inline-block;
            background: #01579b;
            color: #b3e5fc;
            border: 1px solid #0288d1;
            font-size: 11px;
            padding: 1px 7px;
            font-weight: bold;
            font-family: 'Consolas', 'Courier New', monospace !important;
            margin-right: 6px;
            vertical-align: middle;
            *display: inline;
            *zoom: 1;
        }
        .badge-sse {
            display: inline-block;
            background: #4a148c;
            color: #e1bee7;
            border: 1px solid #7b1fa2;
            font-size: 11px;
            padding: 1px 7px;
            font-weight: bold;
            font-family: 'Consolas', 'Courier New', monospace !important;
            margin-right: 6px;
            vertical-align: middle;
            *display: inline;
            *zoom: 1;
        }
        .client-badge {
            display: inline-block;
            background: #222222;
            border: 1px solid #444444;
            color: #fcc42e;
            font-size: 11px;
            padding: 2px 8px;
            margin-left: 8px;
            vertical-align: middle;
            font-weight: normal;
            *display: inline;
            *zoom: 1;
        }
        .code-box {
            background: #050505;
            border: 1px solid #292929;
            padding: 10px 14px;
            font-family: 'Consolas', 'Courier New', monospace !important;
            font-size: 12px;
            line-height: 1.5;
            color: #e0e0e0;
            overflow-x: auto;
            overflow-y: hidden;
            margin: 8px 0 14px 0;
            white-space: pre;
            box-sizing: border-box;
            /* IE6 pre formatting and scrolling fix */
            _overflow: scroll;
            _overflow-y: hidden;
            _width: 770px;
        }
        code {
            font-family: 'Consolas', 'Courier New', monospace !important;
            color: #fcc42e;
            font-size: 12px;
        }
        .param-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
            margin: 10px 0 14px 0;
            background: #090909;
        }
        .param-table th {
            background: #1a1a1a;
            color: #fcc42e;
            padding: 6px 10px;
            text-align: left;
            border: 1px solid #292929;
            font-size: 12px;
        }
        .param-table td {
            padding: 6px 10px;
            border: 1px solid #222222;
            color: #dedbd2;
            vertical-align: top;
            line-height: 1.45;
        }
        .param-name {
            font-family: 'Consolas', 'Courier New', monospace !important;
            color: #fcc42e;
            font-weight: bold;
        }
        .param-type {
            font-family: 'Consolas', 'Courier New', monospace !important;
            color: #88c0d0;
            font-size: 11px;
        }
        .quick-toc {
            background: #0a0a0a;
            border: 1px dashed #d49f05;
            padding: 14px 18px;
            margin-bottom: 24px;
            font-size: 13px;
            line-height: 1.7;
        }
        .quick-toc a {
            color: #dedbd2 !important;
            text-decoration: underline !important;
        }
        .quick-toc a:hover {
            color: #fcc42e !important;
        }
        .field-key {
            color: #fcc42e;
            font-family: 'Consolas', 'Courier New', monospace !important;
        }
    </style>
</head>

<body>
<?php include __DIR__ . '/header.php'; ?>

    <div class="fm-content-card">
        <div style="margin-bottom: 18px;">
            <a href="/" target="_self" onclick="window.close(); setTimeout(function(){ if (!window.closed) window.location.href='/'; }, 150); return false;" class="cta-btn y-btn-grad2" style="font-size: 13px; padding: 5px 16px !important; text-decoration: none;">
                Вернуться к плееру
            </a>
        </div>

        <h1 class="fm-page-title">Документация API <?= FM_NAME ?></h1>

        <!-- ОГЛАВЛЕНИЕ -->
        <div class="quick-toc">
            <strong style="color: #ffffff; font-size: 14px;">Быстрая навигация по разделам:</strong><br>
            • <a href="#general">1. Общие принципы, CORS и базовые адреса</a><br>
            • <a href="#audio-streams">2. Аудиопотоки и плейлисты</a><br>
            • <a href="#api-status">3. Текущее состояние эфира и трек</a><br>
            • <a href="#api-catalog">4. Каталог треков и поиск</a><br>
            • <a href="#api-submit">5. Заказ песни в эфир</a><br>
            • <a href="#api-check">6. Проверка возможности заказа и кулдауна</a><br>
            • <a href="#api-queue">7. Очередь ближайших заказов</a><br>
            • <a href="#api-top">8. Топ-10 заказов недели</a><br>
            • <a href="#api-rating">9. Рейтинги и голосование за треки</a><br>
            • <a href="#api-art">10. Получение обложек альбомов</a><br>
            <?php if (FM_SUGGEST_URL): ?>• <a href="#api-suggest">11. Предложить песню</a><?php endif; ?>
        </div>

        <!-- РАЗДЕЛ 1: ОБЩИЕ ПРИНЦИПЫ -->
        <div class="api-category" id="general">
            <div class="api-category-title">1. Общие принципы, CORS и базовые адреса</div>
            <div class="api-category-desc">
                Открытые API <?= FM_NAME ?> не требуют ключа или регистрации. Ниже приведены HTTP-адреса, совместимые со старыми клиентами.
            </div>
            <ul class="api-general-list">
                <li><strong>API сайта:</strong> <code><?= $docSite ?></code></li>
                <li><strong>Аудиопоток:</strong> <code><?= $docStream ?></code></li>
                <li><strong>Формат:</strong> методы состояния, каталога и заказов возвращают JSON в UTF-8; поток, обложки и плейлисты возвращаются в своих форматах.</li>
                <li><strong>Параметры:</strong> API заказов принимает параметры в URL, форме POST или JSON.</li>
                <li><strong>HTTPS:</strong> также поддерживается. Для страниц, открытых по HTTPS, используйте HTTPS и для запросов API и потока, иначе браузер может блокировать их. HTTP не шифрует данные.</li>
                <li><strong>CORS:</strong> основные методы API разрешают обращения из браузерных приложений.</li>
            </ul>
        </div>

        <!-- РАЗДЕЛ 2: АУДИОПОТОКИ И ПЛЕЙЛИСТЫ -->
        <div class="api-category" id="audio-streams">
            <div class="api-category-title">
                2. Аудиопотоки и плейлисты
                <span class="client-badge">Icecast 2 / Liquidsoap</span>
            </div>
            <div class="api-category-desc">
                Прямая трансляция радиостанции ведётся в формате непрерывного MP3-потока постоянного битрейта (CBR).
            </div>

            <div style="margin-top: 10px;">
                <span class="badge-stream">STREAM</span> <strong>Основной аудиопоток (MP3 <?= FM_BITRATE ?> kbps):</strong>
            </div>
            <div class="url-box"><?= $docStream ?></div>


            <table class="param-table">
                <tr><th>Параметр</th><th>Значение</th><th>Описание</th></tr>
                <tr><td>Кодек</td><td>MPEG Audio Layer 3 (MP3)</td><td>Максимальная совместимость с ретро- и современными ОС</td></tr>
                <tr><td>Битрейт</td><td><?= FM_BITRATE ?> kbps (CBR)</td><td>Постоянный битрейт MP3-потока</td></tr>
                <tr><td>Частота</td><td>44100 Hz / Stereo</td><td>Стандартный студийный стереопоток</td></tr>
                <tr><td>Метаданные</td><td>ICY Protocol (Icy-MetaData: 1)</td><td>Внедрение названия трека прямо в поток каждые <code>icy-metaint</code> байт</td></tr>
            </table>

            <div class="api-category-desc" style="margin-top: 12px;">
                <strong>ICY-заголовки сервера:</strong><br>
                При отправке клиентом заголовка <code>Icy-MetaData: 1</code> сервер возвращает:
            </div>
            <div class="code-box">icy-name: <?= fmEsc(getenv("FM_ICY_NAME") ?: FM_NAME) ?>
icy-description: <?= fmEsc(FM_DESCRIPTION) ?>
icy-url: <?= $docSite ?>
icy-genre: <?= fmEsc(getenv("FM_GENRE") ?: "Radio") ?>
icy-br: <?= FM_BITRATE ?>
icy-metaint: 16000</div>

            <div style="margin-top: 14px;">
                <span class="badge-get">GET</span> <strong>Файлы плейлистов для медиаплееров:</strong>
            </div>
            <div class="url-box"><?= $docSite ?>/playlist.m3u</div>
            <div class="url-box"><?= $docSite ?>/playlist.pls</div>
            <div class="api-category-desc">
                Оба файла содержат ссылку на поток и название песни на момент скачивания. M3U также содержит ссылку на обложку <?= FM_NAME ?>; её отображение зависит от плеера. PLS не имеет стандартного поля обложки. Текущие названия песен плеер может получать непосредственно из ICY-метаданных потока.
            </div>
        </div>

        <!-- РАЗДЕЛ 3: ОСНОВНОЙ СТАТУС ЭФИРА -->
        <div class="api-category" id="api-status">
            <div class="api-category-title">
                3. Текущее состояние эфира и трек
                <span class="client-badge">Основной метод</span>
            </div>
            <div class="api-category-desc">
                Главный легковесный эндпоинт <?= FM_NAME ?>. Возвращает информацию о текущей звучащей песне, исполнителе, альбоме, прямой ссылке на локально закэшированную обложке, историю последних трёх треков и ID трека для голосования или заказа.
            </div>

            <div><span class="badge-get">GET</span> <strong>URL запрос:</strong></div>
            <div class="url-box"><?= $docSite ?>/api/status.php</div>

            <div class="api-category-desc">
                <strong>Рекомендуемая частота опроса:</strong> один раз в 5–10 секунд. Сервер кэширует ответ на ~3 секунды для предотвращения перегрузки бэкенда.
            </div>

            <div class="api-category-desc"><strong>Пример ответа JSON:</strong></div>
            <div class="code-box">{
  "status": "online",
  "raw_title": "Coldplay - Adventure of a Lifetime",
  "artist": "Coldplay",
  "title": "Adventure of a Lifetime",
  "album": "A Head Full of Dreams",
  "cover": "/cache/covers/9a810c91c1c22756c32c4dc4580e4649.jpg",
  "bitrate": "<?= FM_BITRATE ?> kbps MP3",
  "stream_url": "<?= $docStream ?>",
  "history": [
    {
      "track": "Morandi, Helen, Alexandra Ungureanu — Save Me",
      "time": 1791451855
    },
    {
      "track": "Modjo — Lady (Hear Me Tonight)",
      "time": 1791451598
    },
    {
      "track": "Иван Дорн — Бигуди",
      "time": 1791130648
    }
  ],
  "request_id": "bd6f1fe48a80d92849136ede",
  "rating": 5.0,
  "votes": 3,
  "has_voted": false,
  "updated_at": 1791451944
}</div>

            <table class="param-table">
                <tr><th>Поле</th><th>Тип</th><th>Описание</th></tr>
                <tr><td><span class="field-key">status</span></td><td>string</td><td>Статус трансляции: <code>"online"</code> или <code>"offline"</code>.</td></tr>
                <tr><td><span class="field-key">artist</span></td><td>string</td><td>Имя исполнителя (очищено от лишних тегов).</td></tr>
                <tr><td><span class="field-key">title</span></td><td>string</td><td>Название трека.</td></tr>
                <tr><td><span class="field-key">raw_title</span></td><td>string</td><td>Оригинальная строка из аудиопотока Icecast/Liquidsoap.</td></tr>
                <tr><td><span class="field-key">album</span></td><td>string</td><td>Название альбома из кэша метаданных или iTunes, если доступно.</td></tr>
                <tr><td><span class="field-key">cover</span></td><td>string</td><td>Относительный URL обложки на <code><?= $docSite ?></code> (если нет — <code>/files/Cover.png</code>).</td></tr>
                <tr><td><span class="field-key">bitrate</span></td><td>string</td><td>Строка битрейта (<code>"<?= FM_BITRATE ?> kbps MP3"</code>).</td></tr>
                <tr><td><span class="field-key">stream_url</span></td><td>string</td><td>Рекомендованный адрес аудиопотока для воспроизведения.</td></tr>
                <tr><td><span class="field-key">history</span></td><td>array</td><td>Список последних 3 треков. Каждый элемент содержит строку <code>track</code> и unix timestamp <code>time</code>.</td></tr>
                <tr><td><span class="field-key">request_id</span></td><td>string</td><td>Хэш-идентификатор трека для передачи в методы рейтинга или повторного заказа.</td></tr>
                <tr><td><span class="field-key">rating</span></td><td>float</td><td>Средняя оценка трека слушателями (от 1.0 до 5.0, по умолчанию 0.0).</td></tr>
                <tr><td><span class="field-key">votes</span></td><td>int</td><td>Общее количество проголосовавших за трек.</td></tr>
                <tr><td><span class="field-key">has_voted</span></td><td>bool</td><td><code>true</code>, если клиент с текущего IP уже поставил оценку этой песне.</td></tr>
                <tr><td><span class="field-key">updated_at</span></td><td>int</td><td>Unix timestamp генерации данных на сервере.</td></tr>
            </table>
        </div>

        <!-- РАЗДЕЛ 4: КАТАЛОГ ТРЕКОВ И ПОИСК -->
        <div class="api-category" id="api-catalog">
            <div class="api-category-title">
                4. Каталог треков и поиск для заказа
                <span class="client-badge">Каталог</span>
            </div>
            <div class="api-category-desc">
                Возвращает список всех песен из ротации станции, доступных для заказа слушателями, с поддержкой постраничной пагинации и поиска.
            </div>

            <div><span class="badge-get">GET</span> <strong>URL запрос:</strong></div>
            <div class="url-box"><?= $docSite ?>/api/requests.php</div>
            <div class="url-box"><?= $docSite ?>/api/requests.php?action=list&amp;q=coldplay&amp;page=1&amp;limit=20</div>

            <table class="param-table">
                <tr><th>Параметр</th><th>Тип</th><th>Обязателен</th><th>Описание</th></tr>
                <tr><td><span class="param-name">action</span></td><td>string</td><td>Нет</td><td>Значение <code>list</code> (если не передано, используется по умолчанию для GET).</td></tr>
                <tr><td><span class="param-name">q</span> / <span class="param-name">search</span></td><td>string</td><td>Нет</td><td>Поисковый запрос по исполнителю, названию или альбому.</td></tr>
                <tr><td><span class="param-name">page</span></td><td>int</td><td>Нет</td><td>Номер страницы (начиная с 1). По умолчанию: <code>1</code>.</td></tr>
                <tr><td><span class="param-name">limit</span> / <span class="param-name">per_page</span></td><td>int</td><td>Нет</td><td>Количество треков на странице (от 1 до 100). По умолчанию: <code>20</code>.</td></tr>
            </table>

            <div class="api-category-desc"><strong>Пример ответа JSON:</strong></div>
            <div class="code-box">{
  "success": true,
  "total": 524,
  "page": 1,
  "pages": 27,
  "total_pages": 27,
  "limit": 20,
  "per_page": 20,
  "items": [
    {
      "request_id": "a1b2c3d4e5f60718293a4b5c",
      "artist": "Avril Lavigne",
      "title": "Complicated",
      "album": "Let Go",
      "art": "/api/requests.php?action=art&h=62828b08253cecf7675be8c0caef9cb7&artist=Avril+Lavigne&title=Complicated",
      "rating": 4.8,
      "votes": 14
    }
  ]
}</div>
        </div>

        <!-- РАЗДЕЛ 5: ЗАКАЗ ПЕСНИ В ЭФИР -->
        <div class="api-category" id="api-submit">
            <div class="api-category-title">
                5. Заказ песни в прямой эфир
                <span class="client-badge">Интерактив</span>
            </div>
            <div class="api-category-desc">
                Добавляет песню в очередь заказов. Заказы слушателей воспроизводятся по очереди; уже подготовленный движком трек может прозвучать раньше.
            </div>

            <div><span class="badge-post">POST</span> <span class="badge-get">GET</span> <strong>URL запрос:</strong></div>
            <div class="url-box"><?= $docSite ?>/api/requests.php?action=submit</div>
            <div class="api-category-desc">POST подходит для новых клиентов; GET сохранён для совместимости со старыми. Не открывайте ссылку заказа автоматически: она отправляет заказ.</div>

            <table class="param-table">
                <tr><th>Параметр</th><th>Тип</th><th>Обязателен</th><th>Описание</th></tr>
                <tr><td><span class="param-name">action</span></td><td>string</td><td>Да</td><td>Значение <code>submit</code>.</td></tr>
                <tr><td><span class="param-name">request_id</span></td><td>string</td><td>Да</td><td>Идентификатор трека, полученный из каталога или метода статуса.</td></tr>
            </table>

            <div class="api-category-desc">
                <strong>Ограничения заказов:</strong><br>
                <?php if (FM_REQUEST_MINUTES): ?>• Между заказами с одного IP: <strong><?= FM_REQUEST_MINUTES ?> мин.</strong><br><?php endif; ?>
                <?php if (FM_REPEAT_MINUTES): ?>• Между заказами одной песни: <strong><?= FM_REPEAT_MINUTES ?> мин.</strong><br><?php endif; ?>
                <?php if (FM_GLOBAL_COOLDOWN): ?>• Между любыми заказами: <strong><?= FM_GLOBAL_COOLDOWN ?> с.</strong><br><?php endif; ?>
                • Учитываются текущий эфир, очередь и недавняя история.
            </div>

            <div class="api-category-desc"><strong>Пример успешного ответа:</strong></div>
            <div class="code-box">{
  "success": true,
  "message": "Трек успешно заказан!"
}</div>

            <div class="api-category-desc"><strong>Пример ответа при кулдауне (ошибка):</strong></div>
            <div class="code-box">{
  "success": false,
  "message": "Вы уже заказывали трек недавно. Пожалуйста, подождите 12 мин. перед следующим заказом.",
  "cooldown_info": {
    "user_remaining": 720,
    "global_remaining": 0
  }
}</div>
        </div>

        <!-- РАЗДЕЛ 6: ПРОВЕРКА КУЛДАУНА -->
        <div class="api-category" id="api-check">
            <div class="api-category-title">
                6. Проверка возможности заказа и кулдауна
                <span class="client-badge">Статус заказа</span>
            </div>
            <div class="api-category-desc">
                Позволяет клиенту заранее узнать, прошёл ли кулдаун у пользователя и готова ли песня к заказу, не отправляя сам заказ.
            </div>

            <div><span class="badge-get">GET</span> <strong>URL запрос:</strong></div>
            <div class="url-box"><?= $docSite ?>/api/requests.php?action=check&amp;request_id=a1b2c3d4e5f60718293a4b5c</div>

            <div class="api-category-desc">
                <em>Алиасы параметра action:</em> <code>can_request</code>, <code>status</code>.
            </div>

            <div class="api-category-desc"><strong>Пример ответа:</strong></div>
            <div class="code-box">{
  "success": true,
  "can_request": true,
  "message": "Трек доступен для заказа",
  "is_playing_now": false,
  "is_queued": false,
  "played_recently": false,
  "cooldown_remaining_seconds": 0,
  "user": {
    "can_request": true,
    "cooldown_remaining_seconds": 0
  },
  "global": {
    "can_request": true,
    "cooldown_remaining_seconds": 0
  }
}</div>
        </div>

        <!-- РАЗДЕЛ 7: ОЧЕРЕДЬ БЛИЖАЙШИХ ЗАКАЗОВ -->
        <div class="api-category" id="api-queue">
            <div class="api-category-title">
                7. Очередь ближайших заказов
                <span class="client-badge">Очередь</span>
            </div>
            <div class="api-category-desc">
                Возвращает список заказанных песен, ожидающих воспроизведения. Если сейчас играет недавно заказанный трек, он также может присутствовать в списке с <code>is_playing_now: true</code>.
                <code>estimated_wait_seconds</code> — примерное время до начала в секундах на момент запроса. Для текущего трека — 0, если время неизвестно — <code>null</code>. Переходы, джинглы и изменения очереди могут сдвинуть начало.
            </div>

            <div><span class="badge-get">GET</span> <strong>URL запрос:</strong></div>
            <div class="url-box"><?= $docSite ?>/api/requests.php?action=queue</div>

            <div class="api-category-desc"><strong>Пример ответа:</strong></div>
            <div class="code-box">{
  "success": true,
  "total": 1,
  "items": [
    {
      "request_id": "9a810c91c1c22756c32c4dc4580e4649",
      "artist": "Linkin Park",
      "title": "In The End",
      "album": "Hybrid Theory",
      "art": "/api/requests.php?action=art&artist=Linkin+Park&title=In+The+End",
      "time": 1791452100,
      "estimated_wait_seconds": 145,
      "is_playing_now": false
    }
  ]
}</div>
        </div>

        <!-- РАЗДЕЛ 8: ТОП-10 ЗАКАЗОВ НЕДЕЛИ -->
        <div class="api-category" id="api-top">
            <div class="api-category-title">
                8. Топ заказов за неделю
                <span class="client-badge">Чарты</span>
            </div>
            <div class="api-category-desc">
                Возвращает самые заказываемые песни. Если за 7 дней песен меньше запрошенного количества, выборка расширяется до 30 дней и при необходимости до всей доступной истории.
            </div>

            <div><span class="badge-get">GET</span> <strong>URL запрос:</strong></div>
            <div class="url-box"><?= $docSite ?>/api/requests.php?action=top&amp;limit=10</div>

            <div class="api-category-desc">
                <em>Алиасы параметра action:</em> <code>top_week</code>, <code>top10</code>.<br>
                <em>Параметр <code>limit</code>:</em> число от 1 до 50 (по умолчанию 10).
            </div>

            <div class="api-category-desc"><strong>Пример ответа:</strong></div>
            <div class="code-box">{
  "success": true,
  "period": "7_days",
  "total": 10,
  "items": [
    {
      "request_id": "bd6f1fe48a80d92849136ede",
      "artist": "Coldplay",
      "title": "Adventure of a Lifetime",
      "album": "A Head Full of Dreams",
      "orders_count": 18,
      "count": 18,
      "rank": 1,
      "rating": 5.0,
      "votes": 3,
      "art": "/api/requests.php?action=art&artist=Coldplay&title=Adventure+of+a+Lifetime"
    }
  ]
}</div>
        </div>

        <!-- РАЗДЕЛ 9: РЕЙТИНГИ И ГОЛОСОВАНИЕ -->
        <div class="api-category" id="api-rating">
            <div class="api-category-title">
                9. Рейтинги и голосование за треки
                <span class="client-badge">Оценки</span>
            </div>
            <div class="api-category-desc">
                Слушатели могут оценивать песни от 1 до 5 звёзд. Повторное голосование за ту же песню с того же IP не принимается.
            </div>

            <div style="margin-top: 10px;">
                <span class="badge-post">POST</span> <span class="badge-get">GET</span> <strong>Поставить оценку песне:</strong>
            </div>
            <div class="url-box"><?= $docSite ?>/api/requests.php?action=rate</div>

            <table class="param-table">
                <tr><th>Параметр</th><th>Тип</th><th>Обязателен</th><th>Описание</th></tr>
                <tr><td><span class="param-name">action</span></td><td>string</td><td>Да</td><td>Значение <code>rate</code>.</td></tr>
                <tr><td><span class="param-name">request_id</span></td><td>string</td><td>Да</td><td>Идентификатор трека.</td></tr>
                <tr><td><span class="param-name">rating</span> / <span class="param-name">score</span></td><td>int</td><td>Да</td><td>Целое число от <code>1</code> до <code>5</code>.</td></tr>
            </table>

            <div class="api-category-desc"><strong>Пример ответа:</strong></div>
            <div class="code-box">{
  "success": true,
  "request_id": "bd6f1fe48a80d92849136ede",
  "rating": 4.8,
  "votes": 4,
  "already_voted": true
}</div>

            <div style="margin-top: 14px;">
                <span class="badge-get">GET</span> <strong>Получить рейтинг трека (или всех треков):</strong>
            </div>
            <div class="url-box"><?= $docSite ?>/api/requests.php?action=rating&amp;request_id=bd6f1fe48a80d92849136ede</div>
            <div class="api-category-desc">
                Если параметр <code>request_id</code> не указан, эндпоинт вернёт полный массив всех когда-либо оценённых треков на радиостанции.
            </div>
        </div>

        <!-- РАЗДЕЛ 10: ОБЛОЖКИ ТРЕКОВ -->
        <div class="api-category" id="api-art">
            <div class="api-category-title">
                10. Получение обложек альбомов
                <span class="client-badge">Изображения</span>
            </div>
            <div class="api-category-desc">
                <?= FM_NAME ?> автоматически кэширует обложки треков в высоком разрешении. Данный эндпоинт отдаёт бинарный JPEG с заголовком кэширования браузера (<code>Cache-Control: public, max-age=604800</code>).
            </div>

            <div><span class="badge-get">GET</span> <strong>URL запрос:</strong></div>
            <div class="url-box"><?= $docSite ?>/api/requests.php?action=art&amp;artist=Coldplay&amp;title=Adventure+of+a+Lifetime</div>
            <div class="url-box"><?= $docSite ?>/api/requests.php?action=art&amp;h=9a810c91c1c22756c32c4dc4580e4649</div>

            <table class="param-table">
                <tr><th>Параметр</th><th>Тип</th><th>Описание</th></tr>
                <tr><td><span class="param-name">artist</span> + <span class="param-name">title</span></td><td>string</td><td>Исполнитель и название композиции.</td></tr>
                <tr><td><span class="param-name">h</span></td><td>string</td><td>MD5 хэш от <code>mb_strtolower("$artist - $title", 'UTF-8')</code>.</td></tr>
            </table>

            <div class="api-category-desc">
                <strong>Поведение:</strong> Если обложка найдена в кэше или iTunes, сервер возвращает изображение <code>image/jpeg</code> (HTTP 200). Если обложку найти не удалось, отдаётся перенаправление (302 Redirect) на дефолтный логотип <code>/files/Cover.png</code>.
            </div>
        </div>

        <?php if (FM_SUGGEST_URL): ?>
        <div class="api-category" id="api-suggest">
            <div class="api-category-title">11. Предложить песню</div>
            <div class="api-category-desc">Откройте <a href="/suggest">форму предложения</a> и войдите через
                <a href="<?= fmEsc(FM_ID) ?><?= getenv('FM_STANDALONE') ? '/' : '/account' ?>">FaeroAccount</a>. Предложение отправляется на рассмотрение,
                а не в очередь эфира. Обычный заказ из каталога доступен без входа.</div>
            <div><span class="badge-post">POST</span> <strong>/api/suggest.php</strong></div>
            <div class="url-box">Content-Type: application/x-www-form-urlencoded</div>
            <table class="param-table">
                <tr><th>Параметр</th><th>Описание</th></tr>
                <tr><td>song</td><td>Исполнитель и название, до 200 символов.</td></tr>
                <tr><td>csrf</td><td>Из формы /suggest, действует только с текущим сеансом <?= FM_NAME ?>.</td></tr>
            </table>
            <div class="api-category-desc">200 — <code>{"ok":true}</code>. 400 — неверная песня,
                401 — нужен вход, 403 — запрос отклонён, 429 — одно предложение за 120 секунд,
                503 — сервис недоступен или доставка не подтверждена.</div>
        </div>
<?php endif; include __DIR__ . '/footer.php'; ?>

            </div>
        </div>
    </div>
</body>
</html>

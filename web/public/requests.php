<?php
ini_set('display_errors', '0');
error_reporting(E_ALL & ~E_NOTICE & ~E_DEPRECATED & ~E_STRICT);
ini_set('log_errors', '1');
ini_set('error_log', '/var/log/php-sites/fm.faero.top.log');

header("Cache-Control: no-cache, no-store, must-revalidate");
header("Pragma: no-cache");
header("Expires: 0");

// 1. Process Song Request POST
$orderStatus = null;
require_once __DIR__ . '/api/requests_helper.php';

if ($_SERVER['REQUEST_METHOD'] === 'POST' && !empty($_POST['request_id'])) {
    $orderStatus = submit_checked_request(trim($_POST['request_id']), get_client_ip());
}

// Browser detection for Legacy IE (IE8 and below)
if (!function_exists('is_legacy_browser')) {
    function is_legacy_browser() {
        $ua = isset($_SERVER['HTTP_USER_AGENT']) ? $_SERVER['HTTP_USER_AGENT'] : '';
        if (empty($ua)) return false;
        if (preg_match('/MSIE [1-8]\./i', $ua) || strpos($ua, 'Trident/4.0') !== false) {
            return true;
        }
        return false;
    }
}
$isLegacyIE = is_legacy_browser();

// 2. Fetch and Cache Tracklist
$allTracks = get_all_requestable_tracks();

// 3. Search and Pagination (Server-Side)
$query = isset($_GET['q']) ? trim($_GET['q']) : '';
$filtered = [];

if ($query !== '') {
    $lowerQ = mb_strtolower($query, 'UTF-8');
    foreach ($allTracks as $tr) {
        $searchTarget = mb_strtolower($tr['artist'] . ' ' . $tr['title'] . ' ' . $tr['album'], 'UTF-8');
        if (mb_strpos($searchTarget, $lowerQ) !== false) {
            $filtered[] = $tr;
        }
    }
} else {
    $filtered = $allTracks;
}

$totalTracks = count($filtered);
$perPage = 20;
$page = isset($_GET['page']) ? max(1, (int)$_GET['page']) : 1;
$totalPages = max(1, (int)ceil($totalTracks / $perPage));
if ($page > $totalPages) $page = $totalPages;

$offset = ($page - 1) * $perPage;
$pageTracks = array_slice($filtered, $offset, $perPage);

// Helper for pagination links
function make_page_url($p, $q) {
    $params = [];
    if (!empty($q)) {
        $params['q'] = $q;
    }
    if ($p > 1) {
        $params['page'] = $p;
    }
    return '/requests' . (!empty($params) ? '?' . http_build_query($params) : '');
}

// 4. Ratings, User Votes & Weekly Top Requests
$clientIp = get_client_ip();
$allRatings = get_all_ratings();
$userVotes = get_user_votes($clientIp);
$weeklyTop = get_weekly_top_requests(10, $clientIp);

// Russian pluralization helper
function format_orders_count($n) {
    $n = (int)$n;
    $mod10 = $n % 10;
    $mod100 = $n % 100;
    if ($mod100 >= 11 && $mod100 <= 19) {
        return $n . ' заказов';
    }
    if ($mod10 === 1) {
        return $n . ' заказ';
    }
    if ($mod10 >= 2 && $mod10 <= 4) {
        return $n . ' заказа';
    }
    return $n . ' заказов';
}

// 5. Star Rating Widget Renderer
function render_star_rating_widget($reqId, $rating = 0.0, $votes = 0, $hasVoted = false, $isSmall = false) {
    global $isLegacyIE;
    $rating = (float)$rating;
    $votes = (int)$votes;
    $hasVotes = ($votes > 0);
    $activeStars = $hasVotes ? (int)round($rating) : 0;
    $hasVoted = (bool)$hasVoted;

    $reqIdSafe = htmlspecialchars($reqId, ENT_QUOTES, 'UTF-8');
    $titleAttr = $hasVotes 
        ? ('Оценка: ' . number_format($rating, 1) . ' из 5 (голосов: ' . $votes . ')')
        : 'Нет оценок. Нажмите на звезду, чтобы оценить.';

    $votedClass = $hasVoted ? ' req-voted' : '';
    $leaveAttr = $hasVoted ? '' : ' onmouseleave="resetWidgetStars(this)"';

    $html = '<span class="req-star-widget' . $votedClass . '" data-id="' . $reqIdSafe . '" data-rating="' . $rating . '" data-votes="' . $votes . '" data-voted="' . ($hasVoted ? '1' : '0') . '" title="' . htmlspecialchars($titleAttr, ENT_QUOTES, 'UTF-8') . '">';
    $html .= '<span class="req-stars-row"' . $leaveAttr . '>';
    
    for ($s = 1; $s <= 5; $s++) {
        $isGold = ($s <= $activeStars);
        $goldClass = $isGold ? ' gold' : ' grey';
        $hoverAttr = $hasVoted ? '' : ' onmouseover="hoverWidgetStars(this, ' . $s . ')"';
        $clickAttr = $hasVoted ? '' : ' onclick="rateTrackAjax(this, \'' . $reqIdSafe . '\', ' . $s . ')"';
        
        $imgName = $isSmall 
            ? ($isGold ? 'star_gold_sm.gif' : 'star_grey_sm.gif')
            : ($isGold ? 'star_gold.gif' : 'star_grey.gif');
        $imgSize = $isSmall ? 11 : 14;
        $starContent = '<img src="/files/img/' . $imgName . '" width="' . $imgSize . '" height="' . $imgSize . '" class="req-star-img' . ($isSmall ? ' req-star-img-sm' : '') . '" alt="" style="vertical-align: middle; border: 0;">';
        $html .= '<span class="req-star' . $goldClass . '" data-val="' . $s . '"' . $hoverAttr . $clickAttr . '>' . $starContent . '</span>';
    }

    $html .= '<span class="req-star-score">';
    if ($hasVotes) {
        $html .= '<strong class="score-val">' . number_format($rating, 1) . '</strong> ';
        $html .= '<span class="score-count">(' . $votes . ')</span>';
    } else {
        $html .= '<span class="score-none">нет оценок</span>';
    }
    $html .= '</span>';

    $html .= '</span>';
    $html .= '</span>';
    return $html;
}

// 6. Fetch Upcoming Requests Queue (songs that will play next)
$upcomingQueue = function_exists('get_upcoming_requests_queue') ? get_upcoming_requests_queue() : [];
?>
<!DOCTYPE html>
<!--[if lt IE 7]><html class="ua-ie ua-ie6 lt-ie7" lang="ru"><![endif]-->
<!--[if IE 7]><html class="ua-ie ua-ie7" lang="ru"><![endif]-->
<!--[if IE 8]><html class="ua-ie ua-ie8" lang="ru"><![endif]-->
<!--[if (gte IE 9)|!(IE)]><!--><html lang="ru"><!--<![endif]-->
<head>
    <meta http-equiv="Content-Type" content="text/html; charset=utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
    <title>Заказ песен — FaeroFM</title>
    <link rel="shortcut icon" href="/icons/radio.gif?v=2" type="image/gif">
    <link rel="icon" href="/icons/radio.gif?v=2" type="image/gif">
    <meta http-equiv="X-UA-Compatible" content="IE=edge,chrome=1">
    <meta name="description" content="FaeroFM — радио, которое вернёт тебя в лучшие времена. Здесь только старые хиты!">
    <meta name="keywords" content="FaeroFM, faero.top radio, радио faero, интернет радио 2000х, potok.faero.top, онлайн плеер, winamp radio">
    <link rel="stylesheet" type="text/css" href="/fonts/ubuntu.css?v=1">
    <link rel="stylesheet" type="text/css" href="/files/css/player.css?v=<?php echo time(); ?>">
    <link rel="stylesheet" type="text/css" href="/files/css/mobile.css?v=88">
    <style>
        /* верхние кнопки страницы: десктопные отступы (мобильные перебивают их в mobile.css) */
        .req-top-nav-table a.cta-btn {
            padding: 5px 16px !important;
        }

        .req-info-box {
            background: #111111;
            border: 1px solid #333333;
            line-height: 1.45;
            font-size: 14px;
            color: #dedbd2;
        }
        .req-info-how {
            min-height: 150px;
            box-sizing: border-box;
        }
        .req-queue-box {
            min-height: 150px;
            box-sizing: border-box;
        }
        /* IE6–8 do not support box-sizing: compensate for padding and borders. */
        .ua-ie .req-info-how { min-height: 0; height: 128px; }
        .ua-ie .req-queue-box { min-height: 0; height: 148px; }
        .req-queue-scroll {
            height: 94px;
            overflow-y: auto;
            padding-right: 2px;
            scrollbar-width: thin;
            scrollbar-color: #d49f05 #111111;
            scrollbar-face-color: #d49f05;
            scrollbar-track-color: #111111;
            scrollbar-arrow-color: #111111;
            scrollbar-highlight-color: #fcc42e;
            scrollbar-3dlight-color: #333333;
            scrollbar-shadow-color: #996e00;
            scrollbar-darkshadow-color: #111111;
        }
        .req-queue-scroll::-webkit-scrollbar {
            width: 5px;
        }
        .req-queue-scroll::-webkit-scrollbar-track {
            background: #111111;
        }
        .req-queue-scroll::-webkit-scrollbar-thumb {
            background: #d49f05;
            border-radius: 2px;
        }
        .req-search-wrapper {
            margin-bottom: 16px;
            width: 100%;
        }
        .req-search-table {
            width: 100%;
            table-layout: fixed;
            border-collapse: collapse;
            margin: 0;
            padding: 0;
        }
        .req-search-input-box {
            background: #000000;
            border: 1px solid #d49f05;
            height: 28px;
            line-height: 28px;
            padding: 0 8px;
            margin-right: 8px;
        }
        .req-search-input {
            width: 100%;
            height: 28px;
            line-height: 28px;
            background: transparent !important;
            border: 0 none !important;
            color: #fcc42e !important;
            padding: 0 !important;
            margin: 0 !important;
            font-size: 14px !important;
            outline: none;
            display: block;
            font-family: 'Open Sans SemiCondensed', 'Ubuntu', Arial, sans-serif !important;
        }
        .req-search-input:focus {
            color: #ffde40 !important;
        }
        .req-search-input::-webkit-input-placeholder { color: #888888; }
        .req-search-input:-moz-placeholder { color: #888888; }
        .req-search-input::-moz-placeholder { color: #888888; }
        .req-search-input:-ms-input-placeholder { color: #888888; }
        .req-btn,
        .req-search-btn {
            height: 29px;
            line-height: 27px !important;
            padding: 0 14px !important;
            font-size: 13px !important;
            font-weight: bold;
            box-sizing: border-box;
            vertical-align: middle;
            cursor: pointer;
            text-align: center;
            display: inline-block;
            *display: inline;
            *zoom: 1;
            *overflow: visible;
            min-width: 84px;
        }
        .req-reset-btn {
            height: 30px;
            line-height: 28px !important;
            padding: 0 12px !important;
            font-size: 13px !important;
            margin-left: 6px;
            -webkit-box-sizing: border-box;
            box-sizing: border-box;
            vertical-align: middle;
            text-decoration: none !important;
            display: inline-block;
            *display: inline;
            *zoom: 1;
        }
        .req-search-btn {
            height: 30px;
            line-height: 28px !important;
            -webkit-box-sizing: border-box;
            box-sizing: border-box;
        }
        .req-status-msg {
            padding: 12px 16px;
            margin-bottom: 16px;
            font-size: 14px;
            font-weight: bold;
            box-sizing: border-box;
        }
        .req-status-success {
            background: #142e12;
            border: 1px solid #2e7d32;
            color: #a5d6a7;
        }
        .req-status-error {
            background: #331d0d;
            border: 1px solid #e65100;
            color: #ffcc80;
        }
        .req-table {
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 18px;
        }
        .req-table th {
            text-align: left;
            padding: 8px 10px;
            background: #181818;
            border-bottom: 1px solid #333333;
            color: #fcc42e;
            font-size: 14px;
        }
        .req-row {
            border-bottom: 1px dashed #292929;
        }
        .req-cover-cell {
            width: 44px;
            padding: 6px 8px 6px 0;
            vertical-align: middle;
        }
        .req-cover-img {
            width: 44px;
            height: 44px;
            border: 1px solid #d49f05;
            background: #000000;
            display: block;
            object-fit: cover;
        }
        .req-track-cell {
            padding: 6px 10px;
            vertical-align: middle;
        }
        .req-track-title {
            font-size: 15px;
            font-weight: bold;
            color: #fcc42e;
            margin-bottom: 2px;
            line-height: 1.3;
        }
        .req-track-artist {
            font-size: 14px;
            color: #dedbd2;
            line-height: 1.2;
        }
        .req-track-album {
            font-size: 12px;
            color: #888888;
            margin-top: 1px;
        }
        .req-action-cell {
            text-align: right;
            padding: 6px 0;
            vertical-align: middle;
            white-space: nowrap;
            width: 310px;
        }
        .req-track-stars-mobile {
            display: none;
        }
        .req-track-stars-desktop {
            display: inline-block;
            *display: inline;
            *zoom: 1;
            vertical-align: middle;
            margin-right: 10px;
        }
        .req-top-stars-mobile {
            display: none;
        }
        .req-top-col-stars-desktop {
            display: table-cell;
        }
        .req-pagination {
            text-align: center;
            margin: 18px 0;
            font-size: 14px;
            color: #dedbd2;
        }
        .req-page-btn {
            display: inline-block;
            *display: inline;
            *zoom: 1;
            margin: 0 3px;
            padding: 4px 10px;
            background: #111111;
            border: 1px solid #444444;
            color: #dedbd2 !important;
            text-decoration: none !important;
            font-size: 13px;
            line-height: 1.4;
            vertical-align: middle;
        }
        .req-page-btn:hover {
            border-color: #d49f05;
            color: #fcc42e !important;
        }
        .req-page-btn.active {
            background: #d49f05;
            color: #000000 !important;
            font-weight: bold;
            border-color: #d49f05;
        }
        .req-empty {
            text-align: center;
            padding: 30px 0;
            color: #888888;
            font-size: 15px;
        }

        /* Star rating */
        .req-star-widget {
            display: inline-block;
            *display: inline;
            *zoom: 1;
            vertical-align: middle;
            line-height: 1;
        }
        .req-stars-row {
            display: inline-block;
            *display: inline;
            *zoom: 1;
            vertical-align: middle;
            line-height: 1;
            white-space: nowrap;
        }
        .req-star {
            font-size: 16px;
            line-height: 1;
            cursor: pointer;
            display: inline-block;
            *display: inline;
            *zoom: 1;
            padding: 0 1px;
            font-family: 'Open Sans SemiCondensed', 'Ubuntu', Arial, sans-serif !important;
        }
        .req-star.grey {
            color: #555555 !important;
        }
        .req-star.gold {
            color: #fcc42e !important;
        }
        .req-star img {
            cursor: pointer;
            vertical-align: middle;
            border: 0;
            display: inline-block;
        }
        .req-star-widget.req-voted .req-star,
        .req-voted .req-star,
        .req-star-widget.req-voted .req-star img,
        .req-voted .req-star img {
            cursor: default !important;
        }
        .req-star-score {
            margin-left: 4px;
            font-size: 12px;
            vertical-align: middle;
            white-space: nowrap;
        }
        .score-val {
            color: #fcc42e;
            font-weight: bold;
            font-size: 13px;
        }
        .score-count {
            color: #888888;
            font-size: 12px;
        }
        .score-none {
            color: #666666;
            font-size: 12px;
        }

        /* TOP-10 WEEKLY REQUESTS */
        .req-top-box {
            background: #111111;
            border: 1px solid #333333;
            margin-bottom: 20px;
        }
        .req-top-header {
            background: #181818;
            border-bottom: 1px solid #333333;
        }
        .req-top-tbl {
            width: 100%;
            border-collapse: collapse;
            table-layout: fixed;
            background: transparent;
            border: 1px solid #282828;
        }
        .req-top-row {
            border-bottom: 1px solid #222222;
            height: 48px;
        }
        .req-top-row:hover {
            background: transparent;
        }
        .req-top-col-rank {
            width: 30px;
            padding: 4px 2px 4px 8px;
            text-align: left;
            vertical-align: middle;
        }
        .req-top-col-cover {
            width: 38px;
            padding: 4px 4px;
            text-align: center;
            vertical-align: middle;
        }
        .req-top-col-info {
            padding: 4px 8px;
            vertical-align: middle;
            line-height: 1.25;
            overflow: hidden;
        }
        .req-top-col-stars {
            width: 112px;
            padding: 4px 8px 4px 2px;
            text-align: right;
            vertical-align: middle;
            white-space: nowrap;
        }
        .req-top-col-btn {
            width: 86px;
            padding: 4px 12px 4px 8px;
            text-align: right;
            vertical-align: middle;
            white-space: nowrap;
        }
        .req-rank-badge {
            width: 20px;
            height: 20px;
            line-height: 18px;
            text-align: center;
            font-weight: bold;
            font-size: 12px;
            display: inline-block;
            *display: inline;
            *zoom: 1;
        }
        .req-rank-1 {
            background: #ffe875;
            color: #000;
            border: 1px solid #d49f05;
        }
        .req-rank-2 {
            background: #e0e0e0;
            color: #000;
            border: 1px solid #cccccc;
        }
        .req-rank-3 {
            background: #c97d44;
            color: #fff;
            border: 1px solid #ffbe88;
        }
        .req-rank-other {
            background: #202020;
            color: #888888;
            border: 1px solid #333333;
        }
        .req-top-img {
            width: 30px;
            height: 30px;
            border: 1px solid #d49f05;
            background: #000000;
            display: block;
            object-fit: cover;
        }
        .req-top-track-title {
            font-size: 13px;
            font-weight: bold;
            color: #fcc42e;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            display: block;
            width: 100%;
            *zoom: 1;
            line-height: 1.25;
        }
        .req-top-track-artist {
            font-size: 12px;
            color: #dedbd2;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            display: block;
            width: 100%;
            *zoom: 1;
            line-height: 1.2;
            margin-top: 1px;
        }
        .req-top-orders {
            font-size: 11px;
            color: #fcc42e;
            background: #241a05;
            border: 1px solid #6b4d02;
            padding: 0 4px;
            line-height: 13px;
            white-space: nowrap;
            font-weight: bold;
            display: inline-block;
            *display: inline;
            *zoom: 1;
            margin-top: 2px;
        }
        .req-top-tbl .req-star {
            font-size: 12px !important;
            padding: 0 !important;
            font-family: 'Open Sans SemiCondensed', 'Ubuntu', Arial, sans-serif !important;
        }
        .req-top-tbl .req-star-score {
            margin-left: 2px !important;
            font-size: 11px !important;
        }
        .req-top-tbl .score-val {
            font-size: 11px !important;
        }
        .req-top-tbl .score-count {
            font-size: 10px !important;
        }
        .req-top-tbl .score-none {
            font-size: 10px !important;
            color: #666666 !important;
        }
        .req-top-order-btn {
            height: 24px !important;
            line-height: 22px !important;
            padding: 0 10px !important;
            font-size: 12px !important;
            min-width: 68px !important;
            margin: 0 !important;
            border-radius: 0 !important;
            -webkit-border-radius: 0 !important;
            -moz-border-radius: 0 !important;
            *overflow: visible;
        }
        #btn-toggle-top10,
        #btn-toggle-top10:visited,
        #btn-toggle-top10:hover,
        #btn-toggle-top10:active {
            color: #ffffff !important;
            border-radius: 0 !important;
        }

        /* Square buttons */
        button,
        input[type="button"],
        input[type="submit"],
        input[type="reset"],
        .cta-btn,
        button.cta-btn,
        .y-btn-grad2,
        .req-btn,
        .req-top-order-btn,
        .req-search-btn,
        .req-reset-btn,
        .req-page-btn,
        #btn-toggle-top10 {
            -webkit-appearance: none !important;
            -moz-appearance: none !important;
            appearance: none !important;
            border-radius: 0 !important;
            -webkit-border-radius: 0 !important;
            -moz-border-radius: 0 !important;
        }

        /* MODERN DESKTOP GRID STYLES */
        .req-top-grid {
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
        }
        .req-top-card {
            width: calc(50% - 6px);
            display: flex;
            align-items: center;
            padding: 6px 8px;
            box-sizing: border-box;
            background: transparent;
            border-bottom: 1px solid #222222;
            margin-bottom: 3px;
        }
        .req-top-last {
            border-bottom: 0;
        }
        @media screen and (min-width: 850px) {
            .req-top-penultimate {
                border-bottom: 0;
            }
        }
        .req-top-card:hover {
            background: transparent;
        }
        .req-top-rank {
            flex: 0 0 24px;
            width: 24px;
            text-align: center;
        }
        .req-top-cover {
            flex: 0 0 32px;
            width: 32px;
            margin: 0 8px;
        }
        .req-top-cover .req-top-img {
            width: 30px;
            height: 30px;
        }
        .req-top-info {
            flex: 1 1 auto;
            min-width: 0;
            overflow: hidden;
            padding-right: 8px;
            text-align: left;
        }
        .req-top-meta-line {
            display: flex;
            align-items: center;
            gap: 6px;
            margin-top: 2px;
            line-height: 1;
            white-space: nowrap;
            overflow: hidden;
        }
        .req-top-action {
            flex: 0 0 74px;
            width: 74px;
            text-align: right;
            margin-left: auto;
        }

        /* MODERN DESKTOP CATALOG STYLES */
        .req-cat-list {
            width: 100%;
            margin-bottom: 18px;
        }
        .req-cat-card {
            display: flex;
            align-items: center;
            padding: 7px 0;
            border-bottom: 1px dashed #292929;
            box-sizing: border-box;
        }
        .req-cat-cover {
            flex: 0 0 44px;
            width: 44px;
            margin-right: 12px;
        }
        .req-cat-img {
            width: 44px;
            height: 44px;
            border: 1px solid #d49f05;
            background: #000000;
            display: block;
            object-fit: cover;
        }
        .req-cat-info {
            flex: 1 1 auto;
            min-width: 0;
            overflow: hidden;
            padding-right: 16px;
            text-align: left;
        }
        .req-cat-title {
            font-size: 15px;
            font-weight: bold;
            color: #fcc42e;
            margin-bottom: 2px;
            line-height: 1.3;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .req-cat-artist {
            font-size: 14px;
            color: #dedbd2;
            line-height: 1.2;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .req-cat-stars {
            display: block;
            margin-top: 2px;
            line-height: 1;
        }
        .req-cat-action {
            flex: 0 0 84px;
            width: 84px;
            text-align: right;
            margin-left: auto;
        }

        /* Табличная раскладка поиска: одинаково работает в IE6+ и современных браузерах */
        .req-search-flex {
            display: table;
            width: 100%;
            border-collapse: separate;
            border-spacing: 0;
        }
        .req-search-input-box {
            display: table-cell;
            width: 100%;
            vertical-align: middle;
            padding: 0 8px;
            margin: 0;
        }
        .req-search-btn-cell {
            display: table-cell;
            width: 1%;
            white-space: nowrap;
            vertical-align: middle;
            padding-left: 8px;
        }
        /* IE6/7 do not support CSS table-cell or inline-block on forms. */
        .req-search-legacy { width: 100%; border-collapse: collapse; }
        .req-search-legacy td { vertical-align: middle; }
        .req-search-legacy .req-search-input-box { display: block; width: auto; }
        .req-search-legacy .req-search-btn-cell { display: block; width: auto; }
        .ua-ie6 .req-action-cell form, .ua-ie7 .req-action-cell form {
            display: inline !important;
            zoom: 1;
        }
        /* IE6 does not paint borders set on table rows. */
        .ua-ie .req-row td { border-bottom: 1px solid #49402c; }
        .ua-ie .req-top-row td { border-bottom: 1px solid #49402c; }
        .ua-ie .req-top-col-end td { border-bottom: 0; }
        .ua-ie6 .req-search-legacy .req-search-input-box {
            height: 28px;
            line-height: 28px;
        }
        .ua-ie .req-search-legacy .req-search-btn {
            height: 30px;
            line-height: 28px !important;
            vertical-align: middle;
        }
        .ua-ie6 .req-search-legacy .req-search-btn {
            height: 30px;
            width: 84px;
            line-height: normal !important;
            padding: 0 !important;
            margin: 0;
            vertical-align: middle;
        }
        .ua-ie .req-search-legacy .req-reset-btn {
            height: 28px;
            line-height: 28px !important;
            box-sizing: content-box;
            padding: 0 12px !important;
            margin: 0 6px 0 0;
            vertical-align: middle;
        }
        .ua-ie7 .req-search-legacy .req-search-btn,
        .ua-ie7 .req-action-cell .req-btn {
            width: 84px;
            height: 30px;
            line-height: normal !important;
            padding: 0 !important;
        }

    </style>
</head>

<body>
<?php include __DIR__ . '/header.php'; ?>

                <!-- CONTENT CARD -->
                <div class="fm-content-card">
                    <table cellpadding="0" cellspacing="0" border="0" class="req-top-nav-table" style="margin-bottom: 18px; border-collapse: collapse;">
                        <tr>
                            <td style="vertical-align: middle; padding-right: 10px; white-space: nowrap;">
                                <a href="/" target="_self" onclick="window.close(); setTimeout(function(){ if (!window.closed) window.location.href='/'; }, 150); return false;" class="cta-btn y-btn-grad2" style="font-size: 14px; text-decoration: none;">
                                    Вернуться к плееру
                                </a>
                            </td>
                            <td style="vertical-align: middle; white-space: nowrap;">
                                <?php if (!empty($query) || $page > 1): ?>
                                    <a href="/requests" target="_self" class="cta-btn" id="btn-toggle-top10" style="font-size: 14px; color: #ffffff !important; text-decoration: none;">
                                        Показать Топ-10 треков
                                    </a>
                                <?php else: ?>
                                    <a href="javascript:void(0)" onclick="toggleTop10()" id="btn-toggle-top10" class="cta-btn" style="font-size: 14px; color: #ffffff !important; text-decoration: none;">
                                        Скрыть Топ-10 треков
                                    </a>
                                <?php endif; ?>
                            </td>
                        </tr>
                    </table>

                    <h1 class="fm-page-title">Заказ песен в прямой эфир</h1>

                    <!-- TWO-COLUMN TOP INFO & RECENT REQUESTS -->
                    <table cellpadding="0" cellspacing="0" border="0" class="req-two-col-table" style="width: 100%; border-collapse: collapse; margin-bottom: 16px;">
                        <tr>
                            <!-- LEFT: КАК РАБОТАЕТ ЗАКАЗ -->
                            <td valign="top" style="width: 50%; padding-right: 8px;">
                                <div class="req-info-box req-info-how" style="margin-bottom: 0; padding: 10px 14px; overflow: hidden;">
                                    <div style="font-weight: bold; color: #fcc42e; margin-bottom: 4px; font-size: 14px;">
                                        Как работает заказ:
                                    </div>
                                    <div style="font-size: 13px; line-height: 1.4; color: #dedbd2;">
                                        • Выберите любую композицию из нашей фонотеки.<br>
                                        • Нажмите кнопку <strong>«Заказать»</strong> — трек встанет в очередь вещания и заиграет в прямом эфире сразу после завершения текущей песни.<br>
                                        • Для каждого слушателя между заказами действует пауза в <strong>20 минут</strong>.
                                    </div>
                                </div>
                            </td>

                            <!-- RIGHT: ОЧЕРЕДЬ СЛЕДУЮЩИХ ПЕСЕН -->
                            <td valign="top" style="width: 50%; padding-left: 8px;">
                                <div class="req-info-box req-queue-box" style="margin-bottom: 0; padding: 0; overflow: hidden;">
                                    <div style="font-weight: bold; color: #fcc42e; font-size: 14px; padding: 5px 10px; background: #181818; border-bottom: 1px solid #333333; height: 18px; line-height: 18px;">
                                        Очередь заказов:
                                    </div>
                                    <div class="req-queue-scroll" style="height: 94px; overflow-y: auto; padding: 4px 10px;">
                                        <?php if (!empty($upcomingQueue)): ?>
                                            <?php foreach ($upcomingQueue as $qIdx => $uq): ?>
                                                <table cellpadding="0" cellspacing="0" border="0" class="req-queue-item" style="width: 100%; border-collapse: collapse; margin-bottom: 4px; <?php if ($qIdx < count($upcomingQueue) - 1) echo 'border-bottom: 1px dashed #222222;'; ?> padding-bottom: 3px; table-layout: fixed;">
                                                    <tr>
                                                        <td style="width: 28px; padding-right: 7px; vertical-align: middle;">
                                                            <img src="<?php echo htmlspecialchars($uq['art'], ENT_QUOTES, 'UTF-8'); ?>" alt="" style="width: 24px; height: 24px; border: 1px solid #d49f05; display: block; object-fit: cover;" onerror="this.src='/files/Cover.png';">
                                                        </td>
                                                        <td style="vertical-align: middle; line-height: 1.25; overflow: hidden;">
                                                            <div class="req-queue-title" style="color: #fcc42e; font-size: 13px; font-weight: bold; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; width: 100%; *zoom: 1;">
                                                                <?php echo htmlspecialchars($uq['title'], ENT_QUOTES, 'UTF-8'); ?>
                                                            </div>
                                                            <div class="req-queue-artist" style="color: #dedbd2; font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; width: 100%; *zoom: 1;">
                                                                <?php echo htmlspecialchars(primary_artist($uq['artist']), ENT_QUOTES, 'UTF-8'); ?>
                                                            </div>
                                                        </td>
                                                        <td class="req-queue-status" style="width: 90px; text-align: right; vertical-align: middle; font-size: 12px; white-space: nowrap; padding-left: 4px;">
                                                            <?php 
                                                                if (!empty($uq['is_playing_now'])) {
                                                                    echo '<span style="color: #4caf50; font-weight: bold;">Играет сейчас</span>';
                                                                } elseif ($qIdx === 0) {
                                                                    echo '<span style="color: #fcc42e; font-weight: bold;">Следующая</span>';
                                                                } else {
                                                                    echo '<span style="color: #888888;">#' . ($qIdx + 1) . ' в очереди</span>';
                                                                }
                                                            ?>
                                                        </td>
                                                    </tr>
                                                </table>
                                            <?php endforeach; ?>
                                        <?php else: ?>
                                            <div style="color: #888888; font-size: 13px; text-align: center; padding-top: 25px;">
                                                Очередь заказов пуста. Закажите трек, и он заиграет следующим!
                                            </div>
                                        <?php endif; ?>
                                    </div>
                                </div>
                            </td>
                        </tr>
                    </table>

                    <!-- ORDER STATUS MESSAGE (SERVER-SIDE RENDERED) -->
                    <?php if ($orderStatus !== null): ?>
                        <div class="req-status-msg <?php echo $orderStatus['success'] ? 'req-status-success' : 'req-status-error'; ?>">
                            <?php echo htmlspecialchars($orderStatus['message'], ENT_QUOTES, 'UTF-8'); ?>
                        </div>
                    <?php endif; ?>

                    <!-- TOP 10 MOST REQUESTED TRACKS OF THE WEEK -->
                    <?php if (!empty($weeklyTop) && empty($query) && $page === 1): 
                        $topTotal = count($weeklyTop);
                        $leftCount = (int)ceil($topTotal / 2);
                        $leftTracks = array_slice($weeklyTop, 0, $leftCount);
                        $rightTracks = array_slice($weeklyTop, $leftCount);
                    ?>
                        <div class="req-top-box" id="req-top-box">
                            <div class="req-top-header" style="padding: 8px 12px; font-size: 14px; font-weight: bold; color: #fcc42e; text-align: left;">
                                Топ-10 самых заказываемых песен недели
                            </div>
                            <div style="padding: 8px 10px 10px 10px;" class="req-top-box-inner">
                                <?php if ($isLegacyIE): ?>
                                    <!-- LEGACY IE TABLE MODE (IE8 and below) -->
                                    <table cellpadding="0" cellspacing="0" border="0" width="100%" class="req-top-cols-table" style="table-layout: fixed; border-collapse: collapse;">
                                        <colgroup>
                                            <col width="50%">
                                            <col width="50%">
                                        </colgroup>
                                        <tr>
                                            <!-- LEFT COLUMN: Ranks 1 to 5 -->
                                            <td width="50%" valign="top" style="padding-right: 6px;">
                                                <table cellpadding="0" cellspacing="0" border="0" width="100%" class="req-top-tbl">
                                                    <colgroup class="req-top-colgroup">
                                                        <col width="30">
                                                        <col width="38">
                                                        <col>
                                                        <col width="112">
                                                        <col width="86">
                                                    </colgroup>
                                                    <?php foreach ($leftTracks as $t): 
                                                        $tReqId = htmlspecialchars($t['request_id'], ENT_QUOTES, 'UTF-8');
                                                        $tTitle = htmlspecialchars($t['title'] ?: 'Без названия', ENT_QUOTES, 'UTF-8');
                                                        $tArtist = htmlspecialchars(primary_artist($t['artist']) ?: 'Неизвестный исполнитель', ENT_QUOTES, 'UTF-8');
                                                        $tArt = htmlspecialchars($t['art'] ?: '/files/Cover.png', ENT_QUOTES, 'UTF-8');
                                                        $tOrders = (int)($t['orders_count'] ?? 0);
                                                        $tRank = (int)($t['rank'] ?? 1);
                                                        $tRating = (float)($t['rating'] ?? 0.0);
                                                        $tVotes = (int)($t['votes'] ?? 0);
                                                        $tHasVoted = isset($userVotes[$t['request_id']]);

                                                        $rankClass = 'req-rank-other';
                                                        if ($tRank === 1) $rankClass = 'req-rank-1';
                                                        elseif ($tRank === 2) $rankClass = 'req-rank-2';
                                                        elseif ($tRank === 3) $rankClass = 'req-rank-3';
                                                    ?>
                                                    <tr class="req-top-row<?php echo $t === end($weeklyTop) ? ' req-top-last' : ''; ?><?php echo $t === end($leftTracks) ? ' req-top-col-end' : ''; ?>">
                                                        <td class="req-top-col-rank">
                                                            <div class="req-rank-badge <?php echo $rankClass; ?>"><?php echo $tRank; ?></div>
                                                        </td>
                                                        <td class="req-top-col-cover">
                                                            <img src="<?php echo $tArt; ?>" alt="" class="req-top-img" onerror="this.src='/files/Cover.png'">
                                                        </td>
                                                        <td class="req-top-col-info">
                                                            <div class="req-top-track-title" title="<?php echo $tTitle; ?>"><?php echo $tTitle; ?></div>
                                                            <div class="req-top-track-artist" title="<?php echo $tArtist; ?>"><?php echo $tArtist; ?></div>
                                                            <div class="req-top-meta-line">
                                                                <span class="req-top-orders"><?php echo format_orders_count($tOrders); ?></span>
                                                                <span class="req-top-stars-mobile"><?php echo render_star_rating_widget($t['request_id'], $tRating, $tVotes, $tHasVoted, true); ?></span>
                                                            </div>
                                                        </td>
                                                        <td class="req-top-col-stars req-top-col-stars-desktop">
                                                            <?php echo render_star_rating_widget($t['request_id'], $tRating, $tVotes, $tHasVoted, true); ?>
                                                        </td>
                                                        <td class="req-top-col-btn">
                                                            <form action="<?php echo htmlspecialchars(make_page_url($page, $query), ENT_QUOTES, 'UTF-8'); ?>" method="POST" style="margin: 0; padding: 0;">
                                                                <input type="hidden" name="request_id" value="<?php echo $tReqId; ?>">
                                                                <button type="submit" class="cta-btn y-btn-grad2 req-top-order-btn" title="Заказать песню в прямой эфир">
                                                                    Заказать
                                                                </button>
                                                            </form>
                                                        </td>
                                                    </tr>
                                                    <?php endforeach; ?>
                                                </table>
                                            </td>

                                            <!-- RIGHT COLUMN: Ranks 6 to 10 -->
                                            <td width="50%" valign="top" style="padding-left: 6px;">
                                                <table cellpadding="0" cellspacing="0" border="0" width="100%" class="req-top-tbl">
                                                    <colgroup class="req-top-colgroup">
                                                        <col width="30">
                                                        <col width="38">
                                                        <col>
                                                        <col width="112">
                                                        <col width="86">
                                                    </colgroup>
                                                    <?php foreach ($rightTracks as $t): 
                                                        $tReqId = htmlspecialchars($t['request_id'], ENT_QUOTES, 'UTF-8');
                                                        $tTitle = htmlspecialchars($t['title'] ?: 'Без названия', ENT_QUOTES, 'UTF-8');
                                                        $tArtist = htmlspecialchars(primary_artist($t['artist']) ?: 'Неизвестный исполнитель', ENT_QUOTES, 'UTF-8');
                                                        $tArt = htmlspecialchars($t['art'] ?: '/files/Cover.png', ENT_QUOTES, 'UTF-8');
                                                        $tOrders = (int)($t['orders_count'] ?? 0);
                                                        $tRank = (int)($t['rank'] ?? 1);
                                                        $tRating = (float)($t['rating'] ?? 0.0);
                                                        $tVotes = (int)($t['votes'] ?? 0);
                                                        $tHasVoted = isset($userVotes[$t['request_id']]);

                                                        $rankClass = 'req-rank-other';
                                                        if ($tRank === 1) $rankClass = 'req-rank-1';
                                                        elseif ($tRank === 2) $rankClass = 'req-rank-2';
                                                        elseif ($tRank === 3) $rankClass = 'req-rank-3';
                                                    ?>
                                                    <tr class="req-top-row<?php echo $t === end($weeklyTop) ? ' req-top-last' : ''; ?><?php echo $t === end($rightTracks) ? ' req-top-col-end' : ''; ?>">
                                                        <td class="req-top-col-rank">
                                                            <div class="req-rank-badge <?php echo $rankClass; ?>"><?php echo $tRank; ?></div>
                                                        </td>
                                                        <td class="req-top-col-cover">
                                                            <img src="<?php echo $tArt; ?>" alt="" class="req-top-img" onerror="this.src='/files/Cover.png'">
                                                        </td>
                                                        <td class="req-top-col-info">
                                                            <div class="req-top-track-title" title="<?php echo $tTitle; ?>"><?php echo $tTitle; ?></div>
                                                            <div class="req-top-track-artist" title="<?php echo $tArtist; ?>"><?php echo $tArtist; ?></div>
                                                            <div class="req-top-meta-line">
                                                                <span class="req-top-orders"><?php echo format_orders_count($tOrders); ?></span>
                                                                <span class="req-top-stars-mobile"><?php echo render_star_rating_widget($t['request_id'], $tRating, $tVotes, $tHasVoted, true); ?></span>
                                                            </div>
                                                        </td>
                                                        <td class="req-top-col-stars req-top-col-stars-desktop">
                                                            <?php echo render_star_rating_widget($t['request_id'], $tRating, $tVotes, $tHasVoted, true); ?>
                                                        </td>
                                                        <td class="req-top-col-btn">
                                                            <form action="<?php echo htmlspecialchars(make_page_url($page, $query), ENT_QUOTES, 'UTF-8'); ?>" method="POST" style="margin: 0; padding: 0;">
                                                                <input type="hidden" name="request_id" value="<?php echo $tReqId; ?>">
                                                                <button type="submit" class="cta-btn y-btn-grad2 req-top-order-btn" title="Заказать песню в прямой эфир">
                                                                    Заказать
                                                                </button>
                                                            </form>
                                                        </td>
                                                    </tr>
                                                    <?php endforeach; ?>
                                                </table>
                                            </td>
                                        </tr>
                                    </table>
                                <?php else: ?>
                                    <!-- Top tracks -->
                                    <div class="req-top-grid">
                                        <?php foreach ($weeklyTop as $topIndex => $t): 
                                            $tReqId = htmlspecialchars($t['request_id'], ENT_QUOTES, 'UTF-8');
                                            $tTitle = htmlspecialchars($t['title'] ?: 'Без названия', ENT_QUOTES, 'UTF-8');
                                            $tArtist = htmlspecialchars(primary_artist($t['artist']) ?: 'Неизвестный исполнитель', ENT_QUOTES, 'UTF-8');
                                            $tArt = htmlspecialchars($t['art'] ?: '/files/Cover.png', ENT_QUOTES, 'UTF-8');
                                            $tOrders = (int)($t['orders_count'] ?? 0);
                                            $tRank = (int)($t['rank'] ?? 1);
                                            $tRating = (float)($t['rating'] ?? 0.0);
                                            $tVotes = (int)($t['votes'] ?? 0);
                                            $tHasVoted = isset($userVotes[$t['request_id']]);

                                            $rankClass = 'req-rank-other';
                                            if ($tRank === 1) $rankClass = 'req-rank-1';
                                            elseif ($tRank === 2) $rankClass = 'req-rank-2';
                                            elseif ($tRank === 3) $rankClass = 'req-rank-3';
                                        ?>
                                            <div class="req-top-card<?php echo $t === end($weeklyTop) ? ' req-top-last' : ''; ?><?php echo $topIndex === count($weeklyTop) - 2 ? ' req-top-penultimate' : ''; ?>">
                                                <div class="req-top-rank">
                                                    <div class="req-rank-badge <?php echo $rankClass; ?>"><?php echo $tRank; ?></div>
                                                </div>
                                                <div class="req-top-cover">
                                                    <img src="<?php echo $tArt; ?>" alt="" class="req-top-img" onerror="this.src='/files/Cover.png'">
                                                </div>
                                                <div class="req-top-info">
                                                    <div class="req-top-track-title" title="<?php echo $tTitle; ?>"><?php echo $tTitle; ?></div>
                                                    <div class="req-top-track-artist" title="<?php echo $tArtist; ?>"><?php echo $tArtist; ?></div>
                                                    <div class="req-top-meta-line">
                                                        <span class="req-top-orders"><?php echo format_orders_count($tOrders); ?></span>
                                                        <span class="req-top-stars"><?php echo render_star_rating_widget($t['request_id'], $tRating, $tVotes, $tHasVoted, true); ?></span>
                                                    </div>
                                                </div>
                                                <div class="req-top-action">
                                                    <form action="<?php echo htmlspecialchars(make_page_url($page, $query), ENT_QUOTES, 'UTF-8'); ?>" method="POST" style="margin: 0; padding: 0;">
                                                        <input type="hidden" name="request_id" value="<?php echo $tReqId; ?>">
                                                        <button type="submit" class="cta-btn y-btn-grad2 req-top-order-btn" title="Заказать песню в прямой эфир">
                                                            Заказать
                                                        </button>
                                                    </form>
                                                </div>
                                            </div>
                                        <?php endforeach; ?>
                                    </div>
                                <?php endif; ?>
                            </div>
                        </div>
                    <?php endif; ?>

                    <!-- SEARCH FORM (STATIC HTML FORM) -->
                    <div class="req-search-wrapper">
                        <form action="/requests" method="GET" style="margin: 0; padding: 0;">
                            <?php if ($isLegacyIE): ?>
                            <table class="req-search-legacy" cellpadding="0" cellspacing="0" border="0">
                                <tr>
                                    <td><div class="req-search-input-box">
                                        <input type="text" name="q" id="req-search-field" value="<?php echo htmlspecialchars($query, ENT_QUOTES, 'UTF-8'); ?>" class="req-search-input" placeholder="Поиск песни или исполнителя" autocomplete="off">
                                    </div></td>
                                    <td width="1" nowrap="nowrap"><div class="req-search-btn-cell">
                                        <?php if (!empty($query)): ?>
                                            <a href="/requests" target="_self" class="cta-btn req-reset-btn">Сброс</a>
                                        <?php endif; ?>
                                        <?php if (preg_match('/MSIE [67]\./i', $_SERVER['HTTP_USER_AGENT'] ?? '')): ?>
                                            <input type="submit" value="Найти" class="cta-btn y-btn-grad2 req-btn req-search-btn">
                                        <?php else: ?>
                                            <button type="submit" class="cta-btn y-btn-grad2 req-btn req-search-btn">Найти</button>
                                        <?php endif; ?>
                                    </div></td>
                                </tr>
                            </table>
                            <?php else: ?>
                            <div class="req-search-flex">
                                <div class="req-search-input-box">
                                    <input type="text" name="q" id="req-search-field" value="<?php echo htmlspecialchars($query, ENT_QUOTES, 'UTF-8'); ?>" class="req-search-input" placeholder="Поиск песни или исполнителя" autocomplete="off">
                                </div>
                                <div class="req-search-btn-cell">
                                    <button type="submit" class="cta-btn y-btn-grad2 req-btn req-search-btn">
                                        Найти
                                    </button>
                                </div>
                                <?php if (!empty($query)): ?>
                                    <a href="/requests" target="_self" class="cta-btn req-reset-btn">
                                        Сброс
                                    </a>
                                <?php endif; ?>
                            </div>
                            <?php endif; ?>
                        </form>
                    </div>

                    <!-- SEARCH SUMMARY -->
                    <div class="req-summary" style="margin-bottom: 12px; font-size: 14px; color: #aaaaaa;">
                        <?php if (!empty($query)): ?>
                            По запросу «<strong style="color: #fcc42e;"><?php echo htmlspecialchars($query, ENT_QUOTES, 'UTF-8'); ?></strong>» найдено песен: <strong style="color: #ffffff;"><?php echo $totalTracks; ?></strong>
                        <?php else: ?>
                            Всего в фонотеке станции: <strong style="color: #fcc42e;"><?php echo $totalTracks; ?></strong> песен
                        <?php endif; ?>
                        <?php if ($totalPages > 1): ?>
                            (страница <?php echo $page; ?> из <?php echo $totalPages; ?>)
                        <?php endif; ?>
                    </div>

                    <!-- TRACKS LIST (SERVER-SIDE RENDERED) -->
                    <?php if (empty($pageTracks)): ?>
                        <div class="req-empty">
                            По вашему запросу ничего не найдено в каталоге радиостанции.
                        </div>
                    <?php else: ?>
                        <?php if ($isLegacyIE): ?>
                            <!-- LEGACY IE TABLE MODE -->
                            <table class="req-table">
                                <?php foreach ($pageTracks as $tr): 
                                    $reqId = htmlspecialchars($tr['request_id'], ENT_QUOTES, 'UTF-8');
                                    $title = htmlspecialchars($tr['title'] ?: 'Без названия', ENT_QUOTES, 'UTF-8');
                                    $artist = htmlspecialchars(primary_artist($tr['artist']) ?: 'Неизвестный исполнитель', ENT_QUOTES, 'UTF-8');
                                    $album = htmlspecialchars($tr['album'] ?: '', ENT_QUOTES, 'UTF-8');
                                    $art = htmlspecialchars($tr['art'] ?: '/files/Cover.png', ENT_QUOTES, 'UTF-8');
                                    $returnUrl = make_page_url($page, $query);
                                    $tRating = isset($allRatings[$tr['request_id']]) ? $allRatings[$tr['request_id']] : ['rating' => 0.0, 'votes' => 0];
                                    $hasVoted = isset($userVotes[$tr['request_id']]);
                                ?>
                                    <tr class="req-row">
                                        <td class="req-cover-cell">
                                            <img src="<?php echo $art; ?>" class="req-cover-img" alt="Обложка" onerror="this.src='/files/Cover.png'">
                                        </td>
                                        <td class="req-track-cell">
                                            <div class="req-track-title" title="<?php echo $title; ?>"><?php echo $title; ?></div>
                                            <div class="req-track-artist" title="<?php echo $artist; ?>"><?php echo $artist; ?></div>
                                            <div class="req-track-stars-mobile">
                                                <?php echo render_star_rating_widget($tr['request_id'], $tRating['rating'], $tRating['votes'], $hasVoted, true); ?>
                                            </div>
                                        </td>
                                        <td class="req-action-cell">
                                            <div class="req-track-stars-desktop">
                                                <?php echo render_star_rating_widget($tr['request_id'], $tRating['rating'], $tRating['votes'], $hasVoted, false); ?>
                                            </div>
                                            <form action="<?php echo htmlspecialchars($returnUrl, ENT_QUOTES, 'UTF-8'); ?>" method="POST" style="margin: 0; padding: 0; display: inline-block; vertical-align: middle;">
                                                <input type="hidden" name="request_id" value="<?php echo $reqId; ?>">
                                                <button type="submit" class="cta-btn y-btn-grad2 req-btn">
                                                    Заказать
                                                </button>
                                            </form>
                                        </td>
                                    </tr>
                                <?php endforeach; ?>
                            </table>
                        <?php else: ?>
                            <!-- MODERN RESPONSIVE FLEXBOX CATALOG (Safari, Android, Modern Web) -->
                            <div class="req-cat-list">
                                <?php foreach ($pageTracks as $tr): 
                                    $reqId = htmlspecialchars($tr['request_id'], ENT_QUOTES, 'UTF-8');
                                    $title = htmlspecialchars($tr['title'] ?: 'Без названия', ENT_QUOTES, 'UTF-8');
                                    $artist = htmlspecialchars(primary_artist($tr['artist']) ?: 'Неизвестный исполнитель', ENT_QUOTES, 'UTF-8');
                                    $album = htmlspecialchars($tr['album'] ?: '', ENT_QUOTES, 'UTF-8');
                                    $art = htmlspecialchars($tr['art'] ?: '/files/Cover.png', ENT_QUOTES, 'UTF-8');
                                    $returnUrl = make_page_url($page, $query);
                                    $tRating = isset($allRatings[$tr['request_id']]) ? $allRatings[$tr['request_id']] : ['rating' => 0.0, 'votes' => 0];
                                    $hasVoted = isset($userVotes[$tr['request_id']]);
                                ?>
                                    <div class="req-cat-card">
                                        <div class="req-cat-cover">
                                            <img src="<?php echo $art; ?>" class="req-cat-img" alt="Обложка" onerror="this.src='/files/Cover.png'">
                                        </div>
                                        <div class="req-cat-info">
                                            <div class="req-cat-title" title="<?php echo $title; ?>"><?php echo $title; ?></div>
                                            <div class="req-cat-artist" title="<?php echo $artist; ?>"><?php echo $artist; ?></div>
                                            <div class="req-cat-stars">
                                                <?php echo render_star_rating_widget($tr['request_id'], $tRating['rating'], $tRating['votes'], $hasVoted, true); ?>
                                            </div>
                                        </div>
                                        <div class="req-cat-action">
                                            <form action="<?php echo htmlspecialchars($returnUrl, ENT_QUOTES, 'UTF-8'); ?>" method="POST" style="margin: 0; padding: 0;">
                                                <input type="hidden" name="request_id" value="<?php echo $reqId; ?>">
                                                <button type="submit" class="cta-btn y-btn-grad2 req-btn">
                                                    Заказать
                                                </button>
                                            </form>
                                        </div>
                                    </div>
                                <?php endforeach; ?>
                            </div>
                        <?php endif; ?>
                    <?php endif; ?>

                    <!-- PAGINATION (SERVER-SIDE HTML LINKS) -->
                    <?php if ($totalPages > 1): ?>
                        <div class="req-pagination">
                            <?php if ($page > 1): ?>
                                <a href="<?php echo htmlspecialchars(make_page_url($page - 1, $query), ENT_QUOTES, 'UTF-8'); ?>" target="_self" class="req-page-btn">« Назад</a>
                            <?php endif; ?>

                            <?php 
                            $startPage = max(1, $page - 3);
                            $endPage = min($totalPages, $page + 3);

                            if ($startPage > 1): ?>
                                <a href="<?php echo htmlspecialchars(make_page_url(1, $query), ENT_QUOTES, 'UTF-8'); ?>" target="_self" class="req-page-btn">1</a>
                                <?php if ($startPage > 2): ?><span style="color: #666; margin: 0 2px;">...</span><?php endif; ?>
                            <?php endif; ?>

                            <?php for ($p = $startPage; $p <= $endPage; $p++): ?>
                                <?php if ($p === $page): ?>
                                    <span class="req-page-btn active"><?php echo $p; ?></span>
                                <?php else: ?>
                                    <a href="<?php echo htmlspecialchars(make_page_url($p, $query), ENT_QUOTES, 'UTF-8'); ?>" target="_self" class="req-page-btn"><?php echo $p; ?></a>
                                <?php endif; ?>
                            <?php endfor; ?>

                            <?php if ($endPage < $totalPages): ?>
                                <?php if ($endPage < $totalPages - 1): ?><span style="color: #666; margin: 0 2px;">...</span><?php endif; ?>
                                <a href="<?php echo htmlspecialchars(make_page_url($totalPages, $query), ENT_QUOTES, 'UTF-8'); ?>" target="_self" class="req-page-btn"><?php echo $totalPages; ?></a>
                            <?php endif; ?>

                            <?php if ($page < $totalPages): ?>
                                <a href="<?php echo htmlspecialchars(make_page_url($page + 1, $query), ENT_QUOTES, 'UTF-8'); ?>" target="_self" class="req-page-btn">Вперёд »</a>
                            <?php endif; ?>
                        </div>
                    <?php endif; ?>

                </div>

                <?php include __DIR__ . '/footer.php'; ?>

            </div>
        </div>
    </div>

    <script>
    function getXHR() {
        if (window.XMLHttpRequest) {
            return new XMLHttpRequest();
        }
        if (window.ActiveXObject) {
            try { return new ActiveXObject("Msxml2.XMLHTTP"); } catch (e) {}
            try { return new ActiveXObject("Microsoft.XMLHTTP"); } catch (e) {}
        }
        return null;
    }

    function getParentWidget(el) {
        var cur = el;
        while (cur && cur !== document.body) {
            if (cur.className && cur.className.indexOf('req-star-widget') !== -1) {
                return cur;
            }
            cur = cur.parentNode;
        }
        return null;
    }

    function setStarVisual(starSpan, isGold) {
        starSpan.className = isGold ? 'req-star gold' : 'req-star grey';
        var img = starSpan.getElementsByTagName('img')[0];
        if (img) {
            var isSm = (img.className && img.className.indexOf('req-star-img-sm') !== -1);
            img.src = isGold ? (isSm ? '/files/img/star_gold_sm.gif' : '/files/img/star_gold.gif') : (isSm ? '/files/img/star_grey_sm.gif' : '/files/img/star_grey.gif');
        } else {
            var isSm = (starSpan.className && starSpan.className.indexOf('req-star-sm') !== -1);
            img = document.createElement('img');
            img.className = 'req-star-img' + (isSm ? ' req-star-img-sm' : '');
            img.width = isSm ? 11 : 14;
            img.height = isSm ? 11 : 14;
            img.alt = '';
            img.style.verticalAlign = 'middle';
            img.style.border = '0';
            img.src = isGold ? (isSm ? '/files/img/star_gold_sm.gif' : '/files/img/star_gold.gif') : (isSm ? '/files/img/star_grey_sm.gif' : '/files/img/star_grey.gif');
            starSpan.innerHTML = '';
            starSpan.appendChild(img);
        }
    }

    function hoverWidgetStars(starEl, val) {
        var widget = getParentWidget(starEl);
        if (!widget || widget.getAttribute('data-voted') === '1') return;

        var spans = widget.getElementsByTagName('span');
        for (var i = 0; i < spans.length; i++) {
            if (spans[i].className && spans[i].className.indexOf('req-star') !== -1 && spans[i].className.indexOf('req-star-score') === -1) {
                var sVal = parseInt(spans[i].getAttribute('data-val'), 10);
                if (sVal) {
                    setStarVisual(spans[i], sVal <= val);
                }
            }
        }
    }

    function resetWidgetStars(container) {
        var widget = getParentWidget(container);
        if (!widget) return;
        var rating = parseFloat(widget.getAttribute('data-rating')) || 0;
        var votes = parseInt(widget.getAttribute('data-votes'), 10) || 0;
        var activeStars = (votes > 0) ? Math.round(rating) : 0;

        var spans = widget.getElementsByTagName('span');
        for (var i = 0; i < spans.length; i++) {
            if (spans[i].className && spans[i].className.indexOf('req-star') !== -1 && spans[i].className.indexOf('req-star-score') === -1) {
                var sVal = parseInt(spans[i].getAttribute('data-val'), 10);
                if (sVal) {
                    setStarVisual(spans[i], votes > 0 && sVal <= activeStars);
                }
            }
        }
    }

    function rateTrackAjax(starEl, reqId, ratingVal) {
        var widget = getParentWidget(starEl);
        if (!widget) return;
        if (widget.getAttribute('data-voted') === '1') return;

        var xhr = getXHR();
        if (!xhr) return;

        xhr.open("POST", "/api/requests.php?action=rate", true);
        xhr.setRequestHeader("Content-Type", "application/x-www-form-urlencoded");
        xhr.onreadystatechange = function() {
            if (xhr.readyState === 4 && xhr.status === 200) {
                try {
                    var data = window.JSON && window.JSON.parse ? JSON.parse(xhr.responseText) : eval("(" + xhr.responseText + ")");
                    if (data && data.success) {
                        updateAllWidgetsForTrack(reqId, data.rating, data.votes, true);
                    } else if (data && data.already_voted) {
                        lockWidgetForTrack(reqId);
                    }
                } catch (e) {}
            }
        };
        xhr.send("request_id=" + encodeURIComponent(reqId) + "&rating=" + encodeURIComponent(ratingVal));
    }

    function updateAllWidgetsForTrack(reqId, rating, votes, hasVoted) {
        var spans = document.getElementsByTagName('span');
        var targetRating = parseFloat(rating) || 0;
        var targetVotes = parseInt(votes, 10) || 0;
        var activeStars = (targetVotes > 0) ? Math.round(targetRating) : 0;

        for (var i = 0; i < spans.length; i++) {
            var el = spans[i];
            if (el.className && el.className.indexOf('req-star-widget') !== -1 && el.getAttribute('data-id') === reqId) {
                el.setAttribute('data-rating', targetRating);
                el.setAttribute('data-votes', targetVotes);
                if (hasVoted) {
                    el.setAttribute('data-voted', '1');
                    if (el.className.indexOf('req-voted') === -1) {
                        el.className = el.className + ' req-voted';
                    }
                }
                el.title = (targetVotes > 0)
                    ? ('Оценка: ' + targetRating.toFixed(1) + ' из 5 (голосов: ' + targetVotes + ')')
                    : 'Нет оценок. Нажмите на звезду, чтобы оценить.';

                var childSpans = el.getElementsByTagName('span');
                for (var j = 0; j < childSpans.length; j++) {
                    var child = childSpans[j];
                    if (child.className && child.className.indexOf('req-star') !== -1 && child.className.indexOf('req-star-score') === -1) {
                        var sVal = parseInt(child.getAttribute('data-val'), 10);
                        if (sVal) {
                            setStarVisual(child, targetVotes > 0 && sVal <= activeStars);
                            if (hasVoted) {
                                child.onmouseover = null;
                                child.onclick = null;
                                child.style.cursor = 'default';
                            }
                        }
                    } else if (child.className && child.className.indexOf('req-star-score') !== -1) {
                        if (targetVotes > 0) {
                            child.innerHTML = '<strong class="score-val">' + targetRating.toFixed(1) + '</strong> <span class="score-count">(' + targetVotes + ')</span>';
                        } else {
                            child.innerHTML = '<span class="score-none">нет оценок</span>';
                        }
                    }
                }
            }
        }
    }

    function lockWidgetForTrack(reqId) {
        var spans = document.getElementsByTagName('span');
        for (var i = 0; i < spans.length; i++) {
            var el = spans[i];
            if (el.className && el.className.indexOf('req-star-widget') !== -1 && el.getAttribute('data-id') === reqId) {
                el.setAttribute('data-voted', '1');
                if (el.className.indexOf('req-voted') === -1) {
                    el.className = el.className + ' req-voted';
                }
                var childSpans = el.getElementsByTagName('span');
                for (var j = 0; j < childSpans.length; j++) {
                    var child = childSpans[j];
                    if (child.className && child.className.indexOf('req-star') !== -1 && child.className.indexOf('req-star-score') === -1) {
                        child.onmouseover = null;
                        child.onclick = null;
                        child.style.cursor = 'default';
                    }
                }
            }
        }
    }

    function toggleTop10() {
        var box = document.getElementById('req-top-box');
        var btn = document.getElementById('btn-toggle-top10');
        if (!box) return;
        if (box.style.display === 'none') {
            box.style.display = 'block';
            if (btn) btn.innerHTML = 'Скрыть Топ-10 треков';
        } else {
            box.style.display = 'none';
            if (btn) btn.innerHTML = 'Показать Топ-10 треков';
        }
    }

    // IE6-8 Placeholder Fallback
    (function() {
        var inp = document.getElementById('req-search-field');
        if (!inp) return;
        var ph = inp.getAttribute('placeholder') || 'Поиск песни или исполнителя';
        if (!('placeholder' in document.createElement('input'))) {
            if (!inp.value || inp.value === '') {
                inp.value = ph;
                inp.style.color = '#888888';
            }
            inp.onfocus = function() {
                if (this.value === ph) {
                    this.value = '';
                    this.style.color = '#fcc42e';
                }
            };
            inp.onblur = function() {
                if (this.value === '') {
                    this.value = ph;
                    this.style.color = '#888888';
                }
            };
            if (inp.form) {
                var oldSubmit = inp.form.onsubmit;
                inp.form.onsubmit = function() {
                    if (inp.value === ph) {
                        inp.value = '';
                    }
                    if (oldSubmit) return oldSubmit();
                    return true;
                };
            }
        }
    })();
    </script>
</body>
</html>

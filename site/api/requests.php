<?php
error_reporting(E_ALL & ~E_NOTICE & ~E_DEPRECATED & ~E_STRICT);
ini_set('display_errors', '0');
ini_set('log_errors', '1');
ini_set('error_log', '/var/log/php-sites/fm.faero.top.log');

header("Access-Control-Allow-Origin: *");
header("Access-Control-Allow-Methods: GET, POST, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type, Authorization, X-Requested-With");
header("Cache-Control: no-cache, no-store, must-revalidate");

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit;
}

require_once __DIR__ . '/requests_helper.php';

// Accept form, query and JSON parameters.
$inputData = [];
$rawInput = @file_get_contents('php://input');
if (!empty($rawInput)) {
    $parsedJson = @json_decode($rawInput, true);
    if (is_array($parsedJson)) {
        $inputData = $parsedJson;
    }
}
$requestParams = array_merge($_GET, $_POST, $inputData);

// Reject structured values for scalar parameters before passing them to PHP
// string functions. Valid GET, form and JSON clients retain their old format.
foreach (['action', 'h', 'artist', 'title', 'p', 'limit', 'request_id', 'id', 'rating', 'score', 'q', 'search', 'per_page', 'page'] as $key) {
    if (isset($requestParams[$key]) && !is_scalar($requestParams[$key])) {
        header("Content-Type: application/json; charset=utf-8");
        http_response_code(400);
        echo json_encode(['success' => false, 'message' => 'Некорректный параметр запроса.'], JSON_UNESCAPED_UNICODE);
        exit;
    }
}

$action = isset($requestParams['action']) ? trim($requestParams['action']) : '';
if (empty($action)) {
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $action = 'submit';
    } else {
        $action = 'list';
    }
}

$knownActions = ['list', 'art', 'queue', 'top', 'top_week', 'top10', 'rate', 'rating', 'ratings', 'check', 'can_request', 'status', 'submit'];
if (!in_array($action, $knownActions, true)) {
    header("Content-Type: application/json; charset=utf-8");
    http_response_code(400);
    echo json_encode(['success' => false, 'message' => 'Неизвестное действие.'], JSON_UNESCAPED_UNICODE);
    exit;
}

// 1. Album art handler (shared with player status.php)
if ($action === 'art') {
    $hash = isset($requestParams['h']) ? preg_replace('/[^a-f0-9]/', '', strtolower($requestParams['h'])) : '';
    $artist = isset($requestParams['artist']) ? trim($requestParams['artist']) : '';
    $title = isset($requestParams['title']) ? trim($requestParams['title']) : '';
    $artPath = isset($requestParams['p']) ? trim($requestParams['p']) : '';

    if (empty($hash) && (!empty($artist) || !empty($title))) {
        $hash = md5(mb_strtolower($artist . ' - ' . $title, 'UTF-8'));
    }

    $coverDir = __DIR__ . '/../cache/covers';
    if (!empty($hash)) {
        $localCoverFile = $coverDir . '/' . $hash . '.jpg';
        if (file_exists($localCoverFile) && filesize($localCoverFile) > 500) {
            header("Content-Type: image/jpeg");
            header("Cache-Control: public, max-age=604800");
            readfile($localCoverFile);
            exit;
        }
    }

    // Bound external artwork lookups globally, without limiting cached images.
    $limitFile = '/var/www/fm.faero.top/var/art-fetch-limit.json';
    $limitHandle = @fopen($limitFile, 'c+');
    $allowFetch = false;
    if ($limitHandle && flock($limitHandle, LOCK_EX)) {
        $now = time();
        $entries = json_decode(stream_get_contents($limitHandle), true);
        if (!is_array($entries)) $entries = [];
        $entries = array_values(array_filter($entries, function ($ts) use ($now) {
            return is_int($ts) && $ts > $now - 3600;
        }));
        if (count($entries) < 120) {
            $entries[] = $now;
            $allowFetch = true;
        }
        rewind($limitHandle);
        ftruncate($limitHandle, 0);
        fwrite($limitHandle, json_encode($entries));
        fflush($limitHandle);
        flock($limitHandle, LOCK_UN);
    }
    if ($limitHandle) fclose($limitHandle);
    if (!$allowFetch) {
        header("Location: /files/Cover.png");
        exit;
    }

    // Try fetching artwork via iTunes.
    if (!empty($artist) && !empty($title)) {
        require_once __DIR__ . '/status.php';
        if (function_exists('fetch_itunes_fallback') && function_exists('download_image_to_file')) {
            $downloaded = false;
            $localFile = $coverDir . '/' . $hash . '.jpg';
            $metaFile = $coverDir . '/' . $hash . '.json';

            // iTunes
            if (!$downloaded && function_exists('fetch_itunes_fallback')) {
                $itunes = fetch_itunes_fallback($artist, $title);
                if (!empty($itunes['cover_url']) && download_image_to_file($itunes['cover_url'], $localFile)) {
                    $downloaded = true;
                    @file_put_contents($metaFile, json_encode([
                        'cover' => '/cache/covers/' . $hash . '.jpg',
                        'album' => $itunes['album'] ?? '',
                        'source' => 'itunes',
                        'cached_at' => time()
                    ], JSON_UNESCAPED_UNICODE));
                }
            }

            if ($downloaded && file_exists($localFile) && filesize($localFile) > 500) {
                header("Content-Type: image/jpeg");
                header("Cache-Control: public, max-age=604800");
                readfile($localFile);
                exit;
            }
        }
    }

    // Fallback: proxy from AzuraCast art endpoint if available
    if (!empty($artPath) && preg_match('#^/api/station/faerofm/art/[a-zA-Z0-9_\-\.]+$#', $artPath)) {
        $ch = curl_init("http://127.0.0.1:7492" . $artPath);
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_TIMEOUT, 3);
        $img = curl_exec($ch);
        $code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $type = curl_getinfo($ch, CURLINFO_CONTENT_TYPE);
        curl_close($ch);

        if ($code === 200 && !empty($img) && strlen($img) > 500) {
            if (!empty($hash)) {
                @file_put_contents($coverDir . '/' . $hash . '.jpg', $img);
            }
            header("Content-Type: " . ($type ?: 'image/jpeg'));
            header("Cache-Control: public, max-age=604800");
            echo $img;
            exit;
        }
    }

    // Fallback to default cover
    header("Location: /files/Cover.png");
    exit;
}

// 2. Return upcoming requests queue
if ($action === 'queue') {
    header("Content-Type: application/json; charset=utf-8");
    $queue = function_exists('get_upcoming_requests_queue') ? get_upcoming_requests_queue(true) : [];
    echo json_encode([
        'success' => true,
        'total' => count($queue),
        'items' => $queue,
        'queue' => $queue
    ], JSON_UNESCAPED_UNICODE);
    exit;
}

// 3. Return top requested songs of the week (Top-10)
if ($action === 'top' || $action === 'top_week' || $action === 'top10') {
    header("Content-Type: application/json; charset=utf-8");
    $limit = isset($requestParams['limit']) ? max(1, min(50, (int)$requestParams['limit'])) : 10;
    $clientIp = get_client_ip();
    $top = function_exists('get_weekly_top_requests') ? get_weekly_top_requests($limit, $clientIp) : [];
    echo json_encode([
        'success' => true,
        'period' => '7_days',
        'total' => count($top),
        'items' => $top
    ], JSON_UNESCAPED_UNICODE);
    exit;
}

// 4. Rate track (1 to 5 stars)
if ($action === 'rate') {
    header("Content-Type: application/json; charset=utf-8");
    $requestId = isset($requestParams['request_id']) ? trim($requestParams['request_id']) : (isset($requestParams['id']) ? trim($requestParams['id']) : '');
    $score = isset($requestParams['rating']) ? (int)$requestParams['rating'] : (isset($requestParams['score']) ? (int)$requestParams['score'] : 0);

    if (empty($requestId)) {
        echo json_encode(['success' => false, 'message' => 'Не указан идентификатор трека.'], JSON_UNESCAPED_UNICODE);
        exit;
    }
    if ($score < 1 || $score > 5) {
        echo json_encode(['success' => false, 'message' => 'Оценка должна быть числом от 1 до 5.'], JSON_UNESCAPED_UNICODE);
        exit;
    }

    $clientIp = get_client_ip();
    $result = function_exists('rate_track') ? rate_track($requestId, $score, $clientIp) : ['success' => false, 'message' => 'Функция недоступна.'];
    echo json_encode($result, JSON_UNESCAPED_UNICODE);
    exit;
}

// 5. Get track rating or all ratings
if ($action === 'rating' || $action === 'ratings') {
    header("Content-Type: application/json; charset=utf-8");
    $requestId = isset($requestParams['request_id']) ? trim($requestParams['request_id']) : (isset($requestParams['id']) ? trim($requestParams['id']) : '');
    $clientIp = get_client_ip();
    $allRatings = function_exists('get_all_ratings') ? get_all_ratings() : [];
    $userVotes = function_exists('get_user_votes') ? get_user_votes($clientIp) : [];

    if (!empty($requestId)) {
        $trackRating = isset($allRatings[$requestId]) ? $allRatings[$requestId] : ['rating' => 0.0, 'votes' => 0];
        $hasVoted = isset($userVotes[$requestId]);
        echo json_encode([
            'success' => true,
            'request_id' => $requestId,
            'rating' => (float)($trackRating['rating'] ?? 0.0),
            'votes' => (int)($trackRating['votes'] ?? 0),
            'has_voted' => $hasVoted
        ], JSON_UNESCAPED_UNICODE);
        exit;
    }

    echo json_encode([
        'success' => true,
        'total' => count($allRatings),
        'ratings' => $allRatings
    ], JSON_UNESCAPED_UNICODE);
    exit;
}

// 6. Check if a song can be requested / was played / user & global cooldown
if ($action === 'check' || $action === 'can_request' || $action === 'status') {
    header("Content-Type: application/json; charset=utf-8");

    $requestId = isset($requestParams['request_id']) ? trim($requestParams['request_id']) : '';
    $searchArtist = isset($requestParams['artist']) ? trim($requestParams['artist']) : '';
    $searchTitle = isset($requestParams['title']) ? trim($requestParams['title']) : '';
    $clientIp = get_client_ip();

    $eligibility = check_request_eligibility($requestId, $clientIp, $searchArtist, $searchTitle);
    echo json_encode($eligibility, JSON_UNESCAPED_UNICODE);
    exit;
}

// 4. Submit song request
if ($action === 'submit') {
    header("Content-Type: application/json; charset=utf-8");
    $requestId = isset($requestParams['request_id']) ? trim($requestParams['request_id']) : '';
    echo json_encode(submit_checked_request($requestId, get_client_ip()), JSON_UNESCAPED_UNICODE);
    exit;
}

// 5. List requestable songs with search and pagination
header("Content-Type: application/json; charset=utf-8");

$allTracks = get_all_requestable_tracks();

// Search filtering
$query = isset($requestParams['q']) ? trim($requestParams['q']) : (isset($requestParams['search']) ? trim($requestParams['search']) : '');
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

$total = count($filtered);

// Support both 'limit' (used by desktop client) and 'per_page' (used by web)
$perPage = 20;
if (isset($requestParams['limit']) && is_numeric($requestParams['limit'])) {
    $perPage = max(1, min(100, (int)$requestParams['limit']));
} elseif (isset($requestParams['per_page']) && is_numeric($requestParams['per_page'])) {
    $perPage = max(1, min(100, (int)$requestParams['per_page']));
}

$page = isset($requestParams['page']) ? max(1, (int)$requestParams['page']) : 1;
$totalPages = max(1, (int)ceil($total / $perPage));
if ($page > $totalPages) $page = $totalPages;

$offset = ($page - 1) * $perPage;
$pageItems = array_slice($filtered, $offset, $perPage);

$ratings = function_exists('get_all_ratings') ? get_all_ratings() : [];
$clientIp = get_client_ip();
$userVotes = function_exists('get_user_votes') ? get_user_votes($clientIp) : [];

foreach ($pageItems as &$pItem) {
    $rId = $pItem['request_id'] ?? '';
    $pItem['rating'] = isset($ratings[$rId]['rating']) ? (float)$ratings[$rId]['rating'] : 0.0;
    $pItem['votes'] = isset($ratings[$rId]['votes']) ? (int)$ratings[$rId]['votes'] : 0;
}

echo json_encode([
    'success' => true,
    'total' => $total,
    'page' => $page,
    'pages' => $totalPages,        // For FaeroFM.exe desktop client
    'total_pages' => $totalPages,  // For web / backward compat
    'limit' => $perPage,           // For FaeroFM.exe desktop client
    'per_page' => $perPage,        // For web / backward compat
    'items' => $pageItems
], JSON_UNESCAPED_UNICODE);

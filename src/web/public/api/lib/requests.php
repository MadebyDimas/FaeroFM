<?php
// Бизнес-логика заявок, рейтингов, топа и очереди.
require_once __DIR__ . '/common.php';
require_once __DIR__ . '/metadata.php';

function get_all_requestable_tracks($forceRefresh = false) {
    $cacheFile = dirname(__DIR__, 2) . '/cache/requests_list.json';
    $cacheTime = 30; // 30 seconds cache

    if (!$forceRefresh && file_exists($cacheFile) && (time() - filemtime($cacheFile) < $cacheTime)) {
        $raw = @file_get_contents($cacheFile);
        if (!empty($raw)) {
            $data = json_decode($raw, true);
            if (is_array($data) && !empty($data)) {
                return $data;
            }
        }
    }

    $ch = curl_init("http://127.0.0.1:7492/api/station/1/requests");
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 4);
    $resp = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);

    if ($httpCode === 200 && !empty($resp)) {
        $decoded = json_decode($resp, true);
        if (is_array($decoded)) {
            $allTracks = [];
            $coverDir = dirname(__DIR__, 2) . '/cache/covers';
            foreach ($decoded as $item) {
                if (empty($item['request_id']) && empty($item['id'])) continue;
                $reqId = !empty($item['request_id']) ? (string)$item['request_id'] : (string)$item['id'];
                $song = (!empty($item['song']) && is_array($item['song'])) ? $item['song'] : $item;
                $artist = isset($song['artist']) ? (string)$song['artist'] : (isset($item['artist']) ? (string)$item['artist'] : '');
                $title = isset($song['title']) ? (string)$song['title'] : (isset($item['title']) ? (string)$item['title'] : '');
                $album = isset($song['album']) ? (string)$song['album'] : (isset($item['album']) ? (string)$item['album'] : '');

                $coverHash = md5(mb_strtolower(trim($artist) . ' - ' . trim($title), 'UTF-8'));
                $localCoverFile = $coverDir . '/' . $coverHash . '.jpg';
                if (file_exists($localCoverFile) && filesize($localCoverFile) > 500) {
                    $artUrl = '/cache/covers/' . $coverHash . '.jpg';
                } else {
                    $artUrl = '/api/requests.php?action=art&h=' . $coverHash . '&artist=' . urlencode($artist) . '&title=' . urlencode($title);
                }

                $allTracks[] = [
                    'request_id' => $reqId,
                    'artist' => $artist,
                    'title' => $title,
                    'album' => $album,
                    'art' => $artUrl
                ];
            }

            fm_json_write($cacheFile, $allTracks);
            return $allTracks;
        }
    }

    if (file_exists($cacheFile)) {
        $raw = @file_get_contents($cacheFile);
        $data = json_decode($raw, true);
        if (is_array($data)) return $data;
    }

    return [];
}

function check_request_eligibility($requestId = '', $clientIp = '', $searchArtist = '', $searchTitle = '') {
    if (empty($clientIp)) {
        $clientIp = get_client_ip();
    }

    $logFile = dirname(__DIR__, 2) . '/cache/requests_log.json';
    $log = file_exists($logFile) ? (@json_decode(@file_get_contents($logFile), true) ?: []) : [];

    $now = time();
    $userCooldownSeconds = FM_REQUEST_MINUTES * 60;
    $globalCooldownSeconds = (int)FM_GLOBAL_COOLDOWN; // 0 = выключен
    $songCooldownSeconds = FM_REPEAT_MINUTES * 60;

    // 1. Check Global Cooldown
    $lastGlobalTime = 0;
    if ($globalCooldownSeconds > 0) {
        foreach ($log as $entry) {
            if (!empty($entry['time']) && (int)$entry['time'] > $lastGlobalTime) {
                $lastGlobalTime = (int)$entry['time'];
            }
        }
    }
    $globalElapsed = $now - $lastGlobalTime;
    $globalRemaining = 0;
    if ($globalCooldownSeconds > 0 && $lastGlobalTime > 0 && $globalElapsed < $globalCooldownSeconds) {
        $globalRemaining = $globalCooldownSeconds - $globalElapsed;
    }

    // 2. Check User IP Cooldown (per IP)
    $lastUserTime = 0;
    foreach ($log as $entry) {
        if (!empty($entry['ip']) && $entry['ip'] === $clientIp) {
            if (!empty($entry['time']) && (int)$entry['time'] > $lastUserTime) {
                $lastUserTime = (int)$entry['time'];
            }
        }
    }
    $userElapsed = $now - $lastUserTime;
    $userRemaining = ($lastUserTime > 0 && $userElapsed < $userCooldownSeconds) ? ($userCooldownSeconds - $userElapsed) : 0;

    // 3. Current playing & history info
    $statusCacheFile = dirname(__DIR__, 2) . '/cache/tracks/status_cache.json';
    $statusData = file_exists($statusCacheFile) ? (@json_decode(@file_get_contents($statusCacheFile), true) ?: []) : [];
    $nowArtist = mb_strtolower($statusData['artist'] ?? '', 'UTF-8');
    $nowTitle = mb_strtolower($statusData['title'] ?? '', 'UTF-8');
    $history = $statusData['history'] ?? [];

    $trackInfo = null;
    $isPlayingNow = false;
    $isAlreadyQueued = false;
    $playedRecently = false;
    $lastPlayedTime = null;
    $trackFound = false;

    // Always fetch fresh/cached track catalogue
    $allTracks = get_all_requestable_tracks();

    if (!empty($requestId) || (!empty($searchArtist) && !empty($searchTitle))) {
        foreach ($allTracks as $item) {
            if ((!empty($requestId) && $item['request_id'] === $requestId) ||
                (!empty($searchArtist) && !empty($searchTitle) &&
                 mb_strtolower($item['artist'], 'UTF-8') === mb_strtolower($searchArtist, 'UTF-8') &&
                 mb_strtolower($item['title'], 'UTF-8') === mb_strtolower($searchTitle, 'UTF-8'))) {
                $trackInfo = $item;
                $trackFound = true;
                break;
            }
        }

        if ($trackInfo) {
            $targetArtist = mb_strtolower(trim($trackInfo['artist']), 'UTF-8');
            $targetTitle = mb_strtolower(trim($trackInfo['title']), 'UTF-8');

            // A. Check if playing right now
            if (!empty($nowArtist) && !empty($nowTitle)) {
                if ($nowArtist === $targetArtist && $nowTitle === $targetTitle) {
                    $isPlayingNow = true;
                    $lastPlayedTime = $statusData['updated_at'] ?? $now;
                } elseif (mb_strpos($nowArtist, $targetArtist) !== false && mb_strpos($nowTitle, $targetTitle) !== false) {
                    $isPlayingNow = true;
                    $lastPlayedTime = $statusData['updated_at'] ?? $now;
                }
            }

            // B. Check if already waiting in Liquidsoap queue
            $rawQueue = get_upcoming_requests_queue(false);
            foreach ($rawQueue as $qItem) {
                if (!empty($qItem['is_playing_now'])) continue;
                if ((!empty($qItem['request_id']) && $qItem['request_id'] === $trackInfo['request_id']) ||
                    (!empty($qItem['artist']) && !empty($qItem['title']) &&
                     mb_strtolower(trim($qItem['artist']), 'UTF-8') === $targetArtist &&
                     mb_strtolower(trim($qItem['title']), 'UTF-8') === $targetTitle)) {
                    $isAlreadyQueued = true;
                    break;
                }
            }

            // C. Check recent history (from status_cache.json)
            foreach ($history as $h) {
                $hTrack = is_array($h) ? ($h['track'] ?? '') : (string)$h;
                $hTime = is_array($h) ? ($h['time'] ?? 0) : 0;
                $lowerH = mb_strtolower($hTrack, 'UTF-8');
                if (!empty($targetArtist) && !empty($targetTitle)) {
                    if (mb_strpos($lowerH, $targetArtist) !== false && mb_strpos($lowerH, $targetTitle) !== false) {
                        $playedRecently = true;
                        if (!$lastPlayedTime || $hTime > $lastPlayedTime) {
                            $lastPlayedTime = $hTime;
                        }
                    }
                }
            }

            // D. Check recent requests log (repeat protection within songCooldownSeconds)
            foreach ($log as $entry) {
                if ((!empty($entry['request_id']) && $entry['request_id'] === $trackInfo['request_id']) ||
                    (!empty($entry['artist']) && !empty($entry['title']) &&
                     mb_strtolower(trim($entry['artist']), 'UTF-8') === $targetArtist &&
                     mb_strtolower(trim($entry['title']), 'UTF-8') === $targetTitle)) {
                    if ($now - (int)$entry['time'] < $songCooldownSeconds) {
                        $playedRecently = true;
                        if (!$lastPlayedTime || (int)$entry['time'] > $lastPlayedTime) {
                            $lastPlayedTime = (int)$entry['time'];
                        }
                    }
                }
            }
        }
    }

    $canRequest = ($userRemaining === 0) && ($globalRemaining === 0) && !$isPlayingNow && !$isAlreadyQueued && !$playedRecently;
    $message = "Трек доступен для заказа.";

    if ($userRemaining > 0) {
        $mins = ceil($userRemaining / 60);
        $message = "Вы недавно заказывали трек. Вы сможете сделать следующий заказ через {$mins} мин. ({$userRemaining} сек.).";
        $canRequest = false;
    } elseif ($globalRemaining > 0) {
        $mins = ceil($globalRemaining / 60);
        $message = "Недавно уже был сделан заказ в эфире. Следующий заказ на радиостанции будет доступен через {$mins} мин. ({$globalRemaining} сек.).";
        $canRequest = false;
    } elseif ($isPlayingNow) {
        $message = "Этот трек играет прямо сейчас в эфире!";
        $canRequest = false;
    } elseif ($isAlreadyQueued) {
        $message = "Этот трек уже стоит в очереди эфира.";
        $canRequest = false;
    } elseif ($playedRecently) {
        $message = "Этот трек недавно звучал в эфире. Пожалуйста, выберите другую песню.";
        $canRequest = false;
    } elseif (!empty($requestId) && !$trackFound) {
        $message = "Указанный трек не найден в базе радиостанции.";
        $canRequest = false;
    }

    $allRatings = function_exists('get_all_ratings') ? get_all_ratings() : [];
    $trackRating = ($trackInfo && isset($allRatings[$trackInfo['request_id']])) ? $allRatings[$trackInfo['request_id']] : ['rating' => 0.0, 'votes' => 0];
    $userVotes = function_exists('get_user_votes') ? get_user_votes($clientIp) : [];
    $userRating = ($trackInfo && isset($userVotes[$trackInfo['request_id']])) ? (int)$userVotes[$trackInfo['request_id']] : null;

    return [
        'success' => true,
        'can_request' => $canRequest,
        'message' => $message,
        'client_ip' => $clientIp,
        'is_playing_now' => $isPlayingNow,
        'is_queued' => $isAlreadyQueued,
        'played_recently' => $playedRecently,
        'cooldown_remaining_seconds' => $userRemaining,
        'global' => [
            'can_request' => ($globalRemaining === 0),
            'cooldown_remaining_seconds' => $globalRemaining,
            'last_request_time' => $lastGlobalTime ?: null
        ],
        'user' => [
            'can_request' => ($userRemaining === 0),
            'cooldown_remaining_seconds' => $userRemaining,
            'last_request_time' => $lastUserTime ?: null
        ],
        'track' => $trackInfo ? [
            'request_id' => $trackInfo['request_id'],
            'artist' => $trackInfo['artist'],
            'title' => $trackInfo['title'],
            'album' => $trackInfo['album'],
            'art' => $trackInfo['art'],
            'rating' => (float)$trackRating['rating'],
            'votes' => (int)$trackRating['votes'],
            'user_rating' => $userRating,
            'is_playing_now' => $isPlayingNow,
            'is_queued' => $isAlreadyQueued,
            'played_recently' => $playedRecently,
            'last_played_time' => $lastPlayedTime,
            'can_request' => $canRequest
        ] : null
    ];
}

// Serialize eligibility, backend submission and logging across HTML and JSON clients.
function submit_checked_request($requestId, $clientIp = '') {
    if (empty($clientIp)) $clientIp = get_client_ip();
    $requestId = trim((string)$requestId);
    if ($requestId === '') return ['success' => false, 'message' => 'Не указан идентификатор трека.'];
    $lock = @fopen(dirname(__DIR__, 2) . '/cache/request_submit.lock', 'cb');
    if (!$lock || !flock($lock, LOCK_EX)) return ['success' => false, 'message' => 'Не удалось обработать заказ. Попробуйте позже.'];
    try {
        $eligibility = check_request_eligibility($requestId, $clientIp);
        if (!$eligibility['can_request']) {
            return [
                'success' => false,
                'message' => $eligibility['message'],
                'user' => $eligibility['user'],
                'global' => $eligibility['global'],
                'cooldown_info' => [
                    'user_remaining' => $eligibility['user']['cooldown_remaining_seconds'] ?? 0,
                    'global_remaining' => $eligibility['global']['cooldown_remaining_seconds'] ?? 0
                ]
            ];
        }
        if (!push_immediate_request($requestId, $clientIp)) {
            return ['success' => false, 'message' => 'Не удалось добавить трек в очередь вещания. Попробуйте еще раз.'];
        }
        $logged = fm_append_request_log([
            'ip' => $clientIp, 'request_id' => $requestId,
            'artist' => $eligibility['track']['artist'] ?? '',
            'title' => $eligibility['track']['title'] ?? '', 'time' => time()
        ]);
        if (!$logged) error_log('FaeroFM: accepted order could not be saved in the request log');
        return ['success' => true, 'message' => 'Заказ принят. Трек добавлен в очередь.'];
    } finally {
        flock($lock, LOCK_UN);
        fclose($lock);
    }
}

function push_immediate_request($requestId, $clientIp = '') {
    if (empty($clientIp)) {
        $clientIp = get_client_ip();
    }
    $safeReqId = urlencode($requestId);

    $ch = curl_init("http://127.0.0.1:7492/api/station/1/request/" . $safeReqId);
    curl_setopt($ch, CURLOPT_POST, true);
    curl_setopt($ch, CURLOPT_POSTFIELDS, json_encode(['request_id' => $requestId]));
    curl_setopt($ch, CURLOPT_HTTPHEADER, ['Content-Type: application/json']);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 3);
    $resp = curl_exec($ch);
    $code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);

    if ($code === 200 && !empty($resp)) {
        $data = json_decode($resp, true);
        if (!empty($data['success'])) {
            $cacheFile = dirname(__DIR__, 2) . '/cache/pending_queue.json';
            @unlink($cacheFile);
            return true;
        }
    }

    return false;
}

function get_upcoming_requests_queue($includeNowPlaying = true) {
    $cacheFile = dirname(__DIR__, 2) . '/cache/pending_queue.json';
    if ($includeNowPlaying && file_exists($cacheFile) && (time() - filemtime($cacheFile) < 2)) {
        $cached = @json_decode(@file_get_contents($cacheFile), true);
        if (is_array($cached)) return $cached;
    }

    $items = [];
    $coverDir = dirname(__DIR__, 2) . '/cache/covers';

    // 1. Current now playing info from status_cache.json and requests_log.json
    $statusFile = dirname(__DIR__, 2) . '/cache/tracks/status_cache.json';
    $statusData = file_exists($statusFile) ? (@json_decode(@file_get_contents($statusFile), true) ?: []) : [];
    $nowArtist = trim($statusData['artist'] ?? '');
    $nowTitle = trim($statusData['title'] ?? '');
    $nowCover = $statusData['cover'] ?? '/files/Cover.png';
    $nowAlbum = $statusData['album'] ?? '';

    // Check if the currently playing song was a recent user request
    if ($includeNowPlaying && !empty($nowArtist) && !empty($nowTitle) && $nowArtist !== FM_NAME) {
        $logFile = dirname(__DIR__, 2) . '/cache/requests_log.json';
        $log = file_exists($logFile) ? (@json_decode(@file_get_contents($logFile), true) ?: []) : [];
        $now = time();
        $isCurrentRequested = false;
        $reqMatch = null;

        foreach ($log as $lItem) {
            if (!empty($lItem['artist']) && !empty($lItem['title'])) {
                // If ordered in last 15 minutes (900s) and matches current track
                if ($now - (int)($lItem['time'] ?? 0) < 900) {
                    if (mb_strtolower($lItem['artist'], 'UTF-8') === mb_strtolower($nowArtist, 'UTF-8') &&
                        mb_strtolower($lItem['title'], 'UTF-8') === mb_strtolower($nowTitle, 'UTF-8')) {
                        $isCurrentRequested = true;
                        $reqMatch = $lItem;
                        break;
                    }
                }
            }
        }

        if ($isCurrentRequested) {
            $items[] = [
                'id' => 'now_playing',
                'request_id' => $reqMatch['request_id'] ?? 'now_playing',
                'artist' => $nowArtist,
                'title' => $nowTitle,
                'album' => $nowAlbum,
                'art' => $nowCover,
                'time' => $reqMatch['time'] ?? $now,
                'is_playing_now' => true,
                'estimated_wait_seconds' => 0
            ];
        }
    }

    // 2. Fetch active requests directly from native Station API on port 7492
    $ch = curl_init("http://127.0.0.1:7492/api/station/1/queue?orders_only=1");
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 2);
    $qResp = curl_exec($ch);
    curl_close($ch);

    if (!empty($qResp)) {
        $qData = json_decode($qResp, true);
        if (is_array($qData)) {
            foreach ($qData as $qItem) {
                // Exclude rotation tracks.
                $isOrder = !empty($qItem['is_request']) 
                    || (isset($qItem['source']) && $qItem['source'] !== 'Ротация медиатеки' && (mb_strpos($qItem['source'], 'Заказ') !== false || mb_strpos($qItem['source'], 'Request') !== false));
                if (!$isOrder) {
                    continue;
                }

                if (!empty($qItem['artist']) || !empty($qItem['title'])) {
                    $art = trim($qItem['artist'] ?? '');
                    $tit = trim($qItem['title'] ?? '');
                    $alb = trim($qItem['album'] ?? '');
                    $rid = $qItem['id'] ?? (string)time();
                    $reqId = $qItem['request_id'] ?? $rid;

                    $coverHash = md5(mb_strtolower(trim($art) . ' - ' . trim($tit), 'UTF-8'));
                    $coverFile = $coverDir . '/' . $coverHash . '.jpg';
                    $coverUrl = (file_exists($coverFile) && filesize($coverFile) > 500)
                        ? '/cache/covers/' . $coverHash . '.jpg'
                        : '/files/Cover.png';

                    $items[] = [
                        'id' => $rid,
                        'request_id' => $reqId,
                        'artist' => $art,
                        'title' => $tit,
                        'album' => $alb,
                        'art' => $coverUrl,
                        'time' => $qItem['time'] ?? time(),
                        'is_playing_now' => false,
                        'estimated_wait_seconds' => $qItem['estimated_wait_seconds'] ?? null
                    ];
                }
            }
        }
    }

    if ($includeNowPlaying) {
        fm_json_write($cacheFile, $items);
    }
    return $items;
}

// A pending snapshot is authoritative if a worker stopped between the two
// renames. Keep the existing JSON files compatible with older installations.
function fm_rating_data($name) {
    $dir = dirname(__DIR__, 2) . '/cache/';
    $pending = fm_json_read($dir . '.ratings-pending.json');
    return $pending[$name] ?? fm_json_read($dir . $name . '.json');
}

function get_all_ratings() {
    return fm_rating_data('ratings');
}

function get_user_votes($clientIp = '') {
    if (empty($clientIp)) $clientIp = get_client_ip();
    $allVotes = fm_rating_data('ratings_votes');
    return is_array($allVotes[$clientIp] ?? null) ? $allVotes[$clientIp] : [];
}

function rate_track($requestId, $rating, $clientIp = '') {
    if (empty($clientIp)) $clientIp = get_client_ip();
    $requestId = trim((string)$requestId);
    $rating = max(1, min(5, (int)$rating));
    if (empty($requestId)) return ['success' => false, 'message' => 'Не указан ID трека.'];
    $found = false;
    foreach (get_all_requestable_tracks() as $track) {
        if ($track['request_id'] === $requestId) { $found = true; break; }
    }
    if (!$found) return ['success' => false, 'message' => 'Трек не найден в медиатеке.'];

    $ratingsFile = dirname(__DIR__, 2) . '/cache/ratings.json';
    $votesFile = dirname(__DIR__, 2) . '/cache/ratings_votes.json';
    $lockFile = dirname(__DIR__, 2) . '/cache/ratings.lock';

    $lock = @fopen($lockFile, 'cb');
    if (!$lock || !flock($lock, LOCK_EX)) return ['success' => false, 'message' => 'Не удалось получить блокировку.'];

    $ratings = fm_rating_data('ratings');
    $allVotes = fm_rating_data('ratings_votes');

    $userVotes = isset($allVotes[$clientIp]) && is_array($allVotes[$clientIp]) ? $allVotes[$clientIp] : [];
    $prevVote = isset($userVotes[$requestId]) ? (int)$userVotes[$requestId] : null;

    if ($prevVote !== null) {
        flock($lock, LOCK_UN); fclose($lock);
        return [
            'success' => false,
            'already_voted' => true,
            'message' => 'Вы уже голосовали за эту песню.'
        ];
    }

    $trackRating = isset($ratings[$requestId]) && is_array($ratings[$requestId]) ? $ratings[$requestId] : [
        'rating' => 0.0,
        'votes' => 0,
        'points' => 0
    ];

    $trackRating['votes'] = (int)$trackRating['votes'] + 1;
    $trackRating['points'] = (int)$trackRating['points'] + $rating;
    $trackRating['rating'] = ($trackRating['votes'] > 0) ? round($trackRating['points'] / $trackRating['votes'], 1) : 0.0;

    $ratings[$requestId] = $trackRating;
    $allVotes[$clientIp][$requestId] = $rating;

    $pending = dirname($ratingsFile).'/.ratings-pending.json';
    $saved = fm_json_write($pending, ['ratings'=>$ratings, 'ratings_votes'=>$allVotes]);
    if ($saved) {
        if (fm_json_write($votesFile, $allVotes) && fm_json_write($ratingsFile, $ratings)) {
            unlink($pending);
        } else {
            error_log('FaeroFM: ratings saved in pending snapshot; retrying on next vote');
        }
    }

    flock($lock, LOCK_UN); fclose($lock);
    if (!$saved) return ['success' => false, 'message' => 'Не удалось сохранить оценку.'];

    return [
        'success' => true,
        'request_id' => $requestId,
        'rating' => (float)$trackRating['rating'],
        'votes' => (int)$trackRating['votes'],
        'already_voted' => true
    ];
}

function get_weekly_top_requests($limit = 10, $clientIp = '') {
    $limit = max(1, min(50, (int)$limit));
    // The fallback period depends on the requested limit, so each limit needs
    // its own cache. Otherwise a top-1 request can truncate the top-10.
    $cacheFile = dirname(__DIR__, 2) . '/cache/weekly_top_' . $limit . '.json';
    $cacheTime = 300; // 5 min cache

    $ratings = get_all_ratings();
    $userVotes = get_user_votes($clientIp);

    if (file_exists($cacheFile) && (time() - filemtime($cacheFile) < $cacheTime)) {
        $cached = fm_json_read($cacheFile);
        if (is_array($cached) && !empty($cached)) {
            $rank = 1;
            foreach ($cached as &$cItem) {
                $rId = $cItem['request_id'] ?? '';
                $cItem['rank'] = $rank++;
                $cItem['rating'] = isset($ratings[$rId]['rating']) ? (float)$ratings[$rId]['rating'] : 0.0;
                $cItem['votes'] = isset($ratings[$rId]['votes']) ? (int)$ratings[$rId]['votes'] : 0;
            }
            return array_slice($cached, 0, $limit);
        }
    }

    $coverDir = dirname(__DIR__, 2) . '/cache/covers';
    $logFile = dirname(__DIR__, 2) . '/cache/requests_log.json';
    $log = file_exists($logFile) ? (@json_decode(@file_get_contents($logFile), true) ?: []) : [];

    $now = time();
    $sevenDaysAgo = $now - (7 * 86400);
    $thirtyDaysAgo = $now - (30 * 86400);

    // 1. Try 7 days first
    $counts = [];
    foreach ($log as $l) {
        $t = (int)($l['time'] ?? 0);
        if ($t >= $sevenDaysAgo) {
            $art = trim($l['artist'] ?? '');
            $tit = trim($l['title'] ?? '');
            if (empty($art) && empty($tit)) continue;
            $k = mb_strtolower($art . ' - ' . $tit, 'UTF-8');
            if (!isset($counts[$k])) {
                $counts[$k] = [
                    'count' => 0,
                    'artist' => $art,
                    'title' => $tit,
                    'req_id' => $l['request_id'] ?? '',
                    'max_time' => $t
                ];
            }
            $counts[$k]['count']++;
            if ($t > $counts[$k]['max_time']) $counts[$k]['max_time'] = $t;
        }
    }

    // 2. If fewer than $limit, expand to 30 days
    if (count($counts) < $limit) {
        foreach ($log as $l) {
            $t = (int)($l['time'] ?? 0);
            if ($t >= $thirtyDaysAgo && $t < $sevenDaysAgo) {
                $art = trim($l['artist'] ?? '');
                $tit = trim($l['title'] ?? '');
                if (empty($art) && empty($tit)) continue;
                $k = mb_strtolower($art . ' - ' . $tit, 'UTF-8');
                if (!isset($counts[$k])) {
                    $counts[$k] = [
                        'count' => 0,
                        'artist' => $art,
                        'title' => $tit,
                        'req_id' => $l['request_id'] ?? '',
                        'max_time' => $t
                    ];
                }
                $counts[$k]['count']++;
                if ($t > $counts[$k]['max_time']) $counts[$k]['max_time'] = $t;
            }
        }
    }

    // 3. If still fewer than $limit, take all recorded orders
    if (count($counts) < $limit) {
        foreach ($log as $l) {
            $t = (int)($l['time'] ?? 0);
            if ($t < $thirtyDaysAgo) {
                $art = trim($l['artist'] ?? '');
                $tit = trim($l['title'] ?? '');
                if (empty($art) && empty($tit)) continue;
                $k = mb_strtolower($art . ' - ' . $tit, 'UTF-8');
                if (!isset($counts[$k])) {
                    $counts[$k] = [
                        'count' => 0,
                        'artist' => $art,
                        'title' => $tit,
                        'req_id' => $l['request_id'] ?? '',
                        'max_time' => $t
                    ];
                }
                $counts[$k]['count']++;
                if ($t > $counts[$k]['max_time']) $counts[$k]['max_time'] = $t;
            }
        }
    }

    // Deterministic sort: order count DESC, max_time DESC, title ASC
    uasort($counts, function($a, $b) {
        if ($b['count'] !== $a['count']) {
            return $b['count'] <=> $a['count'];
        }
        if ($b['max_time'] !== $a['max_time']) {
            return $b['max_time'] <=> $a['max_time'];
        }
        return strcmp($a['title'], $b['title']);
    });

    $allTracks = get_all_requestable_tracks();
    $trackMap = [];
    foreach ($allTracks as $tr) {
        $k = mb_strtolower(trim($tr['artist']) . ' - ' . trim($tr['title']), 'UTF-8');
        $trackMap[$k] = $tr;
    }

    $topList = [];
    foreach (array_slice($counts, 0, $limit) as $k => $cData) {
        $matched = $trackMap[$k] ?? null;
        $uId = $matched['request_id'] ?? $cData['req_id'];
        $art = $matched['artist'] ?? $cData['artist'];
        $tit = $matched['title'] ?? $cData['title'];
        $alb = $matched['album'] ?? '';

        $coverHash = md5(mb_strtolower($art . ' - ' . $tit, 'UTF-8'));
        $localCover = $coverDir . '/' . $coverHash . '.jpg';
        $artUrl = (file_exists($localCover) && filesize($localCover) > 500)
            ? '/cache/covers/' . $coverHash . '.jpg'
            : '/api/requests.php?action=art&h=' . $coverHash . '&artist=' . urlencode($art) . '&title=' . urlencode($tit);

        $topList[] = [
            'request_id' => $uId,
            'artist' => $art,
            'title' => $tit,
            'album' => $alb,
            'art' => $artUrl,
            'orders_count' => $cData['count'],
            'count' => $cData['count'],
            'rating' => isset($ratings[$uId]['rating']) ? (float)$ratings[$uId]['rating'] : 0.0,
            'votes' => isset($ratings[$uId]['votes']) ? (int)$ratings[$uId]['votes'] : 0
        ];
    }

    if (!empty($topList)) {
        fm_json_write($cacheFile, $topList);
    }

    $rank = 1;
    foreach ($topList as &$tItem) {
        $tItem['rank'] = $rank++;
    }

    return array_slice($topList, 0, $limit);
}

function get_track_rating_for_meta($artist, $title, $clientIp = '') {
    if (empty($clientIp)) $clientIp = get_client_ip();
    $cleanA = mb_strtolower(trim((string)$artist), 'UTF-8');
    $cleanT = mb_strtolower(trim((string)$title), 'UTF-8');
    if (empty($cleanA) || empty($cleanT) || $cleanA === mb_strtolower(FM_NAME)) {
        return [
            'request_id' => null,
            'rating' => 0.0,
            'votes' => 0,
            'user_rating' => null
        ];
    }

    $tracks = get_all_requestable_tracks();
    $foundId = null;

    // 1. Exact match
    foreach ($tracks as $tr) {
        $ta = mb_strtolower(trim($tr['artist']), 'UTF-8');
        $tt = mb_strtolower(trim($tr['title']), 'UTF-8');
        if ($ta === $cleanA && $tt === $cleanT) {
            $foundId = $tr['request_id'];
            break;
        }
    }

    // 2. Fuzzy match
    if (!$foundId) {
        $normT = preg_replace('/\s*[\(\[].*?[\)\]]/u', '', $cleanT);
        $normT = preg_replace('/[^a-z0-9а-яё]/ui', '', $normT);

        foreach ($tracks as $tr) {
            $ta = mb_strtolower(trim($tr['artist']), 'UTF-8');
            $tt = mb_strtolower(trim($tr['title']), 'UTF-8');
            $tNorm = preg_replace('/\s*[\(\[].*?[\)\]]/u', '', $tt);
            $tNorm = preg_replace('/[^a-z0-9а-яё]/ui', '', $tNorm);

            if (!empty($normT) && $normT === $tNorm) {
                if ($ta === $cleanA || mb_strpos($ta, $cleanA) !== false || mb_strpos($cleanA, $ta) !== false) {
                    $foundId = $tr['request_id'];
                    break;
                }
            }
        }
    }

    $ratings = get_all_ratings();
    $userVotes = get_user_votes($clientIp);

    $rating = 0.0;
    $votes = 0;

    if ($foundId && isset($ratings[$foundId])) {
        $rating = (float)($ratings[$foundId]['rating'] ?? 0.0);
        $votes = (int)($ratings[$foundId]['votes'] ?? 0);
    }
    $hasVoted = ($foundId && isset($userVotes[$foundId]));

    return [
        'request_id' => $foundId,
        'rating' => $rating,
        'votes' => $votes,
        'has_voted' => $hasVoted
    ];
}

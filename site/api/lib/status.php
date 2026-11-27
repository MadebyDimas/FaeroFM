<?php
// Статус эфира: Icecast, AzuraCast, история.
require_once __DIR__ . '/common.php';
require_once __DIR__ . '/metadata.php';
require_once __DIR__ . '/requests.php';

if (!defined('ICECAST_ADMIN_USER')) { define('ICECAST_ADMIN_USER', 'admin'); }
if (!defined('ICECAST_ADMIN_PASS')) { define('ICECAST_ADMIN_PASS', ''); }

function get_stream_info() {
    // 1. Primary: Direct query to Icecast Admin Stats on localhost:8000
    // Icecast provides separate artist and title fields.
    $ch = curl_init("http://127.0.0.1:8000/admin/stats");
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_USERPWD, ICECAST_ADMIN_USER . ':' . ICECAST_ADMIN_PASS);
    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 1);
    curl_setopt($ch, CURLOPT_TIMEOUT, 2);
    $xmlData = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);

    if ($httpCode === 200 && !empty($xmlData)) {
        $xml = @simplexml_load_string($xmlData);
        if ($xml && isset($xml->source)) {
            foreach ($xml->source as $src) {
                if ((string)$src['mount'] === '/radio.mp3') {
                    $artist = html_entity_decode(trim((string)$src->artist), ENT_QUOTES, 'UTF-8');
                    $title = html_entity_decode(trim((string)$src->title), ENT_QUOTES, 'UTF-8');
                    $yp = html_entity_decode(trim((string)$src->yp_currently_playing), ENT_QUOTES, 'UTF-8');

                    if (!empty($artist) || !empty($title) || !empty($yp)) {
                        return [
                            'artist' => stripslashes($artist),
                            'title' => stripslashes($title),
                            'raw' => !empty($yp) ? $yp : (!empty($artist) && !empty($title) ? $artist . ' - ' . $title : ($title ?: $artist))
                        ];
                    }
                }
            }
        }
    }

    // 2. Secondary: AzuraCast nowplaying.txt if available
    $nowplayingFiles = [
        '/var/lib/docker/volumes/azuracast_station_data/_data/faerofm/config/nowplaying.txt',
        '/var/azuracast/stations/faerofm/config/nowplaying.txt'
    ];
    foreach ($nowplayingFiles as $npf) {
        if (@file_exists($npf) && @is_readable($npf)) {
            $txt = trim((string)@file_get_contents($npf));
            if (!empty($txt)) {
                return [
                    'artist' => '',
                    'title' => '',
                    'raw' => $txt
                ];
            }
        }
    }

    // 3. Tertiary fallback: ICY metadata stream connection
    // Use /radio.mp3 so Icecast delivers icy-metaint header properly
    $streamUrls = [
        "http://127.0.0.1:8000/radio.mp3",
        "http://potok.faero.top/radio.mp3"
    ];

    foreach ($streamUrls as $url) {
        $ch = curl_init($url);
        curl_setopt($ch, CURLOPT_HTTPHEADER, ["Icy-MetaData: 1"]);
        curl_setopt($ch, CURLOPT_USERAGENT, "VLC/3.0.18 (FaeroFM)");
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, false);
        curl_setopt($ch, CURLOPT_TIMEOUT, 3);
        curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 2);

        $rawTitle = '';
        curl_setopt($ch, CURLOPT_WRITEFUNCTION, function($ch, $chunk) use (&$rawTitle) {
            static $buffer = "";
            $buffer .= $chunk;
            // Allow apostrophes inside StreamTitle.
            if (preg_match("/StreamTitle=\x27(.*?)\x27;\s*(?:[a-zA-Z0-9_-]+=\x27|$)/is", $buffer, $m)) {
                $rawTitle = trim($m[1]);
                return 0; // stop reading stream
            }
            if (strlen($buffer) > 100000) return 0;
            return strlen($chunk);
        });

        @curl_exec($ch);
        curl_close($ch);

        if (!empty($rawTitle)) {
            return [
                'artist' => '',
                'title' => '',
                'raw' => $rawTitle
            ];
        }
    }

    return [
        'artist' => 'FaeroFM',
        'title' => 'Прямой Эфир',
        'raw' => 'FaeroFM - Прямой Эфир'
    ];
}

function normalize_track_for_history($trackStr) {
    if (empty($trackStr)) return '';
    // Strip common parenthetical noise like (re-recorded), (remastered), (remaster), (radio edit), (album version), etc.
    $cleaned = preg_replace('/\s*[\(\[](?:re-recorded|remastered|remaster|radio edit|original mix|bonus track|extended mix|album version|single version|feat\.?|ft\.?).*?[\)\]]/iu', '', $trackStr);
    // Convert to lowercase
    $cleaned = mb_strtolower($cleaned, 'UTF-8');
    // Strip any non-alphanumeric unicode characters (keeps cyrillic and latin letters and numbers)
    $cleaned = preg_replace('/[^\p{L}\p{N}]+/u', '', $cleaned);
    return trim($cleaned);
}

function get_track_history($currentArtist = '', $currentTitle = '') {
    // Read history from the local station API.
    $ch = curl_init("http://127.0.0.1:7492/api/nowplaying/1");
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 1);
    curl_setopt($ch, CURLOPT_TIMEOUT, 1);
    $res = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);

    if ($httpCode === 200 && !empty($res)) {
        $json = @json_decode($res, true);
        if (!empty($json['song_history']) && is_array($json['song_history'])) {
            $currentTrackStr = trim($currentArtist . ' — ' . $currentTitle);
            $normCurrent = normalize_track_for_history($currentTrackStr);

            $azHistory = [];
            $seen = !empty($normCurrent) ? [$normCurrent] : [];
            foreach ($json['song_history'] as $sh) {
                if (!empty($sh['song']['title'])) {
                    $sArtist = trim($sh['song']['artist'] ?? '');
                    $sTitle = trim($sh['song']['title'] ?? '');
                    if ($sArtist === 'FaeroFM' && ($sTitle === 'FaeroFM' || $sTitle === 'Прямой Эфир' || stripos($sTitle, 'jingle') !== false)) {
                        continue;
                    }
                    $trackStr = stripslashes(!empty($sArtist) ? $sArtist . ' — ' . $sTitle : $sTitle);
                    $norm = normalize_track_for_history($trackStr);
                    if ($norm === '' || in_array($norm, $seen, true)) {
                        continue;
                    }
                    $seen[] = $norm;
                    $azHistory[] = [
                        'track' => $trackStr,
                        'time' => !empty($sh['played_at']) ? (int)$sh['played_at'] : time()
                    ];
                }
            }

            if (!empty($azHistory)) {
                $historyFile = dirname(__DIR__, 2) . '/cache/tracks/history.json';
                $data = [
                    'current' => $currentTrackStr ?: ($json['now_playing']['song']['text'] ?? ''),
                    'history' => array_slice($azHistory, 0, 3)
                ];
                $cacheDir = dirname(__DIR__, 2) . '/cache/tracks';
                if (!is_dir($cacheDir)) @mkdir($cacheDir, 0777, true);
                @file_put_contents($historyFile, json_encode($data, JSON_UNESCAPED_UNICODE));

                return array_slice($azHistory, 0, 3);
            }
        }
    }

    // 2. Secondary fallback: Local cached history.json
    $historyFile = dirname(__DIR__, 2) . '/cache/tracks/history.json';
    $data = [
        'current' => '',
        'history' => []
    ];

    if (file_exists($historyFile)) {
        $saved = json_decode(@file_get_contents($historyFile), true);
        if (is_array($saved)) {
            if (isset($saved['current'])) $data['current'] = $saved['current'];
            if (isset($saved['history']) && is_array($saved['history'])) $data['history'] = $saved['history'];
        }
    }

    if (!empty($currentArtist) && !empty($currentTitle) && $currentArtist !== 'FaeroFM' && strpos($currentTitle, 'Загрузка') === false && strpos($currentTitle, 'Прямой Эфир') === false) {
        $currentTrackStr = trim($currentArtist . ' — ' . $currentTitle);
        $normCurrent = normalize_track_for_history($currentTrackStr);

        if (!empty($data['current'])) {
            $normSavedCurrent = normalize_track_for_history($data['current']);

            // Only transition if the track actually changed (not just a minor tag variation or remaster note)
            if ($normCurrent !== '' && $normSavedCurrent !== '' && $normCurrent !== $normSavedCurrent) {
                $prevTrack = $data['current'];
                $normPrev = normalize_track_for_history($prevTrack);

                // Rebuild history without duplicates and without the current track
                $newHistory = [];
                $seen = [$normCurrent, $normPrev];

                foreach ($data['history'] as $item) {
                    $itemTrack = is_array($item) ? (isset($item['track']) ? $item['track'] : '') : (string)$item;
                    $itemNorm = normalize_track_for_history($itemTrack);
                    if ($itemNorm === '' || in_array($itemNorm, $seen, true)) {
                        continue;
                    }
                    $seen[] = $itemNorm;
                    $newHistory[] = is_array($item) ? $item : ['track' => $itemTrack, 'time' => time()];
                }

                // Add the previous track to top of history
                array_unshift($newHistory, [
                    'track' => $prevTrack,
                    'time' => time()
                ]);

                $data['history'] = array_slice($newHistory, 0, 3);
                $data['current'] = $currentTrackStr;

                $cacheDir = dirname(__DIR__, 2) . '/cache/tracks';
                if (!is_dir($cacheDir)) @mkdir($cacheDir, 0777, true);
                @file_put_contents($historyFile, json_encode($data, JSON_UNESCAPED_UNICODE));
            } elseif ($normCurrent === $normSavedCurrent && $data['current'] !== $currentTrackStr) {
                // If it is the same track but just updated string formatting, don't trigger history change
                $data['current'] = $currentTrackStr;
                @file_put_contents($historyFile, json_encode($data, JSON_UNESCAPED_UNICODE));
            }
        } else {
            $data['current'] = $currentTrackStr;
            $cacheDir = dirname(__DIR__, 2) . '/cache/tracks';
            if (!is_dir($cacheDir)) @mkdir($cacheDir, 0777, true);
            @file_put_contents($historyFile, json_encode($data, JSON_UNESCAPED_UNICODE));
        }
    }

    // Extra safety: ensure returned history has strictly unique tracks and does not include current track
    $cleanHistory = [];
    $seenClean = [normalize_track_for_history($data['current'])];
    foreach ($data['history'] as $item) {
        $itemTrack = is_array($item) ? (isset($item['track']) ? $item['track'] : '') : (string)$item;
        $norm = normalize_track_for_history($itemTrack);
        if ($norm === '' || in_array($norm, $seenClean, true)) {
            continue;
        }
        $seenClean[] = $norm;
        $cleanHistory[] = is_array($item) ? $item : ['track' => $itemTrack, 'time' => time()];
    }

    return array_slice($cleanHistory, 0, 3);
}


if (!defined('LASTFM_API_KEY')) {
    define('LASTFM_API_KEY', '');
}

function get_fm_status() {
    $cacheFile = dirname(__DIR__, 2) . '/cache/tracks/status_cache.json';
    $cacheTime = 2; // Cache status for 2 seconds

    $clientIp = get_client_ip();

    $now = time();
    if (file_exists($cacheFile) && ($now - filemtime($cacheFile)) < $cacheTime) {
        $cached = @file_get_contents($cacheFile);
        if (!empty($cached)) {
            $data = json_decode($cached, true);
            if ($data) {
                $cArtist = isset($data['artist']) ? $data['artist'] : '';
                $cTitle = isset($data['title']) ? $data['title'] : '';
                if (empty($data['history'])) {
                    $data['history'] = get_track_history($cArtist, $cTitle);
                }
                $ratingMeta = get_track_rating_for_meta($cArtist, $cTitle, $clientIp);
                $data['request_id'] = $ratingMeta['request_id'];
                $data['rating'] = $ratingMeta['rating'];
                $data['votes'] = $ratingMeta['votes'];
                $data['has_voted'] = !empty($ratingMeta['has_voted']);
                return $data;
            }
        }
    }

    $streamInfo = get_stream_info();
    $rawTitle = $streamInfo['raw'];
    $artist = $streamInfo['artist'];
    $title = $streamInfo['title'];
    $album = "";

    // If artist or title was not separately provided, split rawTitle by any dash type
    if (empty($artist) || empty($title)) {
        if (!empty($rawTitle)) {
            $cleanRaw = preg_replace('/^\s*\d+[\.\s\-_]+/u', '', $rawTitle);
            $parts = preg_split('/\s+(?:-|—|–)\s+/u', $cleanRaw, 2);
            if (count($parts) === 2) {
                $artist = trim($parts[0]);
                $title = trim($parts[1]);
            } else {
                $artist = "FaeroFM";
                $title = trim($cleanRaw);
            }
        } else {
            $artist = "FaeroFM";
            $title = "Прямой Эфир";
            $rawTitle = "FaeroFM - Прямой Эфир";
        }
    }

    // Fallback to last known good cache during jingles or temporary glitches
    $isJingleOrStation = ($artist === 'FaeroFM' && (
        $title === 'FaeroFM' || 
        $title === 'Прямой Эфир' || 
        $title === 'Загрузка эфира...' || 
        stripos($title, 'jingle') !== false || 
        stripos($rawTitle, 'jingle') !== false
    ));

    if (empty($rawTitle) || $isJingleOrStation) {
        if (file_exists($cacheFile)) {
            $lastData = json_decode(@file_get_contents($cacheFile), true);
            if (!empty($lastData) && !empty($lastData['title']) && $lastData['title'] !== 'Прямой Эфир' && $lastData['title'] !== 'FaeroFM') {
                $cArtist = isset($lastData['artist']) ? $lastData['artist'] : '';
                $cTitle = isset($lastData['title']) ? $lastData['title'] : '';
                if (empty($lastData['history'])) {
                    $lastData['history'] = get_track_history($cArtist, $cTitle);
                }
                return $lastData;
            }
        }
    }

    $defaultCover = "/files/Cover.png";
    $coverAsset = $defaultCover;

    $coverHash = md5(mb_strtolower($artist . ' - ' . $title, 'UTF-8'));
    $coverDir = dirname(__DIR__, 2) . '/cache/covers';
    if (!is_dir($coverDir)) {
        @mkdir($coverDir, 0777, true);
    }
    $localCoverFile = $coverDir . '/' . $coverHash . '.jpg';
    $localCoverUrl = '/cache/covers/' . $coverHash . '.jpg';
    $coverMetaFile = $coverDir . '/' . $coverHash . '.json';

    // 1. Check local server cache
    $isCachedLocally = (file_exists($localCoverFile) && filesize($localCoverFile) > 500);
    $metaData = file_exists($coverMetaFile) ? json_decode(@file_get_contents($coverMetaFile), true) : null;

    if ($isCachedLocally) {
        $coverAsset = $localCoverUrl;
        if (!empty($metaData['album'])) {
            $album = $metaData['album'];
        }
    } elseif ($metaData && (
        (isset($metaData['cover']) && ($metaData['cover'] === $defaultCover || strpos($metaData['cover'], 'Cover.png') !== false || strpos($metaData['cover'], 'Logo.png') !== false)) ||
        (isset($metaData['source']) && in_array($metaData['source'], ['manual', 'default'], true)) ||
        (!empty($metaData['cached_at']) && (time() - $metaData['cached_at'] < 86400) && $artist === 'FaeroFM')
    )) {
        // Negative / default cache hit: already checked recently, don't spam APIs
        $coverAsset = $defaultCover;
        if (!empty($metaData['album'])) {
            $album = $metaData['album'];
        }
    } elseif ($artist === 'FaeroFM' && ($title === 'Прямой Эфир' || $title === 'Загрузка эфира...')) {
        $coverAsset = $defaultCover;
    } else {
        $downloaded = false;
        $apiKey = defined('LASTFM_API_KEY') ? LASTFM_API_KEY : '';
        $coverSource = 'default';

        // 2. Try fetching from Last.fm API
        if ($artist !== 'FaeroFM') {
            $lastfmData = fetch_lastfm_metadata($artist, $title, $apiKey);
            if ($lastfmData) {
                if (!empty($lastfmData['album'])) {
                    $album = $lastfmData['album'];
                }
                if (!empty($lastfmData['cover_url'])) {
                    if (download_image_to_file($lastfmData['cover_url'], $localCoverFile)) {
                        $downloaded = true;
                        $coverAsset = $localCoverUrl;
                        $coverSource = 'lastfm';
                    }
                }
            }
        }

        // 3. Fallback to iTunes API if Last.fm didn't have cover art (or if artist was FaeroFM)
        if (!$downloaded) {
            $itunesData = fetch_itunes_fallback($artist, $title);
            if ($itunesData) {
                if (!empty($itunesData['album']) && empty($album)) {
                    $album = $itunesData['album'];
                }
                if (!empty($itunesData['cover_url'])) {
                    if (download_image_to_file($itunesData['cover_url'], $localCoverFile)) {
                        $downloaded = true;
                        $coverAsset = $localCoverUrl;
                        $coverSource = 'itunes';
                    }
                }
            }
        }

        if (!$downloaded) {
            $coverAsset = $defaultCover;
        }

        // 4. Save metadata cache to server disk
        @file_put_contents($coverMetaFile, json_encode([
            'cover' => $coverAsset,
            'album' => $album,
            'source' => $coverSource,
            'cached_at' => time()
        ], JSON_UNESCAPED_UNICODE));
    }

    $history = get_track_history($artist, $title);
    $ratingMeta = get_track_rating_for_meta($artist, $title, $clientIp);

    $response = [
        'status' => 'online',
        'raw_title' => $rawTitle,
        'artist' => $artist,
        'title' => $title,
        'album' => $album,
        'cover' => $coverAsset,
        'bitrate' => '192 kbps MP3',
        'stream_url' => '//potok.faero.top',
        'history' => $history,
        'request_id' => $ratingMeta['request_id'],
        'rating' => $ratingMeta['rating'],
        'votes' => $ratingMeta['votes'],
        'has_voted' => !empty($ratingMeta['has_voted']),
        'updated_at' => time()
    ];

    $cacheData = $response;
    $cacheData['has_voted'] = false;
    $jsonOutput = json_encode($cacheData, JSON_UNESCAPED_UNICODE);
    @file_put_contents($cacheFile, $jsonOutput);

    return $response;
}

// If requested directly via HTTP / API
if (isset($_SERVER['SCRIPT_FILENAME']) && realpath($_SERVER['SCRIPT_FILENAME']) === realpath(__FILE__)) {
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-cache, must-revalidate');
    header('Access-Control-Allow-Origin: *');
    echo json_encode(get_fm_status(), JSON_UNESCAPED_UNICODE);
}

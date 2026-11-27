<?php
// Метаданные и обложки: Last.fm, iTunes, скачивание.
require_once __DIR__ . '/common.php';

function download_image_to_file($url, $destFile) {
    if (empty($url) || !filter_var($url, FILTER_VALIDATE_URL)) {
        return false;
    }

    $tmpFile = $destFile . '.' . uniqid('tmp_', true);
    $fp = @fopen($tmpFile, 'wb');
    if (!$fp) {
        return false;
    }

    $ch = curl_init($url);
    curl_setopt($ch, CURLOPT_FILE, $fp);
    curl_setopt($ch, CURLOPT_TIMEOUT, 4);
    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 2);
    curl_setopt($ch, CURLOPT_FOLLOWLOCATION, true);
    curl_setopt($ch, CURLOPT_USERAGENT, "FaeroFM/2.0");
    $success = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    fclose($fp);

    if ($success && $httpCode === 200 && file_exists($tmpFile) && filesize($tmpFile) > 500) {
        @rename($tmpFile, $destFile);
        @chmod($destFile, 0664);
        return true;
    }

    if (file_exists($tmpFile)) {
        @unlink($tmpFile);
    }
    return false;
}

/**
 * Perform a GET request to Last.fm 2.0 Web Services API
 */

function call_lastfm_api($method, $params, $apiKey) {
    $params['method'] = $method;
    $params['api_key'] = $apiKey;
    $params['format'] = 'json';

    $url = "https://ws.audioscrobbler.com/2.0/?" . http_build_query($params);
    $ch = curl_init($url);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 3);
    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 2);
    curl_setopt($ch, CURLOPT_USERAGENT, "FaeroFM/2.0");
    $json = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);

    if ($httpCode === 200 && !empty($json)) {
        return json_decode($json, true);
    }
    return null;
}

/**
 * Extract largest valid image URL from Last.fm image array
 */

function extract_lastfm_best_image($images) {
    if (!is_array($images)) {
        return '';
    }
    // Last.fm image sizes: small, medium, large, extralarge, mega
    // The placeholder star image has md5 2a96cbd8b46e442fc41c2b86b821562f
    foreach (array_reverse($images) as $img) {
        if (!empty($img['#text'])) {
            $url = trim($img['#text']);
            if (strpos($url, '2a96cbd8b46e442fc41c2b86b821562f') === false && filter_var($url, FILTER_VALIDATE_URL)) {
                return $url;
            }
        }
    }
    return '';
}

/**
 * Fetch track cover art and album information from Last.fm
 */

function fetch_lastfm_metadata($artist, $title, $apiKey) {
    if (empty($artist) || empty($title) || $artist === 'FaeroFM' || $title === 'Прямой Эфир') {
        return null;
    }

    $cleanArtist = trim($artist);
    $cleanTitle = trim($title);

    // 1. Query track.getInfo with autocorrect
    $meta = call_lastfm_api('track.getInfo', [
        'artist' => $cleanArtist,
        'track' => $cleanTitle,
        'autocorrect' => 1
    ], $apiKey);

    $albumName = '';
    $coverUrl = '';

    if (!empty($meta['track'])) {
        if (!empty($meta['track']['album']['title'])) {
            $albumName = trim($meta['track']['album']['title']);
        }
        if (!empty($meta['track']['album']['image']) && is_array($meta['track']['album']['image'])) {
            $coverUrl = extract_lastfm_best_image($meta['track']['album']['image']);
        }
    }

    // 2. If no cover was found, and title contains features/remixes, try simplified title
    if (empty($coverUrl)) {
        $simplifiedTitle = trim(preg_replace('/\s*[\(\[](?:feat|ft|featuring|remix|mix|radio edit|original|bonus).*?[\)\]]/iu', '', $cleanTitle));
        if (!empty($simplifiedTitle) && $simplifiedTitle !== $cleanTitle) {
            $meta2 = call_lastfm_api('track.getInfo', [
                'artist' => $cleanArtist,
                'track' => $simplifiedTitle,
                'autocorrect' => 1
            ], $apiKey);

            if (!empty($meta2['track'])) {
                if (empty($albumName) && !empty($meta2['track']['album']['title'])) {
                    $albumName = trim($meta2['track']['album']['title']);
                }
                if (!empty($meta2['track']['album']['image']) && is_array($meta2['track']['album']['image'])) {
                    $coverUrl = extract_lastfm_best_image($meta2['track']['album']['image']);
                }
            }
        }
    }

    // 3. If we have an album name but no image yet, query album.getInfo
    if (empty($coverUrl) && !empty($albumName)) {
        $albumMeta = call_lastfm_api('album.getInfo', [
            'artist' => $cleanArtist,
            'album' => $albumName,
            'autocorrect' => 1
        ], $apiKey);

        if (!empty($albumMeta['album']['image']) && is_array($albumMeta['album']['image'])) {
            $coverUrl = extract_lastfm_best_image($albumMeta['album']['image']);
        }
    }

    return [
        'album' => $albumName,
        'cover_url' => $coverUrl
    ];
}

/**
 * Fallback to iTunes API if Last.fm doesn't provide cover art
 */

function fetch_itunes_fallback($artist, $title) {
    if (empty($title) || $title === 'Прямой Эфир' || $title === 'Загрузка эфира...') {
        return null;
    }

    $query = ($artist !== 'FaeroFM' && !empty($artist)) ? ($artist . ' ' . $title) : $title;
    $searchQuery = urlencode(trim($query));
    $apiUrl = "https://itunes.apple.com/search?term={$searchQuery}&entity=song&limit=1";

    $ch = curl_init($apiUrl);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 3);
    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 2);
    curl_setopt($ch, CURLOPT_USERAGENT, "FaeroFM/2.0");
    $json = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);

    if ($httpCode === 200 && !empty($json)) {
        $res = json_decode($json, true);
        if (!empty($res['results'][0]['artworkUrl100'])) {
            $item = $res['results'][0];
            return [
                'cover_url' => str_replace('100x100bb', '600x600bb', $item['artworkUrl100']),
                'album' => !empty($item['collectionName']) ? $item['collectionName'] : ''
            ];
        }
    }
    return null;
}

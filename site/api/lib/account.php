<?php
declare(strict_types=1);

function fmScheme(): string
{
    return ($_SERVER['HTTPS'] ?? '') === 'on' ? 'https' : 'http';
}

function fmCookie(string $name): string
{
    return (fmScheme() === 'https' ? '__Host-' : 'legacy_').'fm'.$name;
}

function fmSetCookie(string $name, string $value, int $expires): void
{
    setcookie(fmCookie($name), $value, ['path'=>'/', 'expires'=>$expires,
        'secure'=>fmScheme()==='https', 'httponly'=>true, 'samesite'=>'Strict']);
}

function fmToken(string $name): string
{
    $token = $_COOKIE[fmCookie($name)] ?? '';
    return is_string($token) && preg_match('/^[a-f0-9]{64}$/D',$token) ? $token : '';
}

function fmIdRequest(string $action, array $params = []): array
{
    $key = getenv('ID_CLIENT_KEY');
    if (!$key || !extension_loaded('curl')) { return [503,[]]; }
    $ch = curl_init(getenv('ID_API_URL') ?: 'http://127.0.0.1:19172/v1/account');
    curl_setopt_array($ch, [
        CURLOPT_HTTPHEADER=>['Content-Type: application/json','X-ID-Client: fm','Authorization: Bearer '.$key],
        CURLOPT_POSTFIELDS=>json_encode(['action'=>$action,'session'=>fmToken('Session'),
            'secure'=>fmScheme()==='https'] + $params),
        CURLOPT_USERAGENT=>substr($_SERVER['HTTP_USER_AGENT'] ?? '',0,512),
        CURLOPT_PROXY=>'', CURLOPT_RETURNTRANSFER=>true, CURLOPT_CONNECTTIMEOUT_MS=>400,
        CURLOPT_TIMEOUT_MS=>2000,
    ]);
    $body = curl_exec($ch);
    $status = curl_getinfo($ch,CURLINFO_RESPONSE_CODE);
    $result = is_string($body) ? json_decode($body,true) : null;
    return is_array($result) && in_array($status,[200,403],true) ? [$status,$result] : [503,[]];
}

function fmProfile(bool $visit = true): array
{
    if (!fmToken('Session')) { return [401,[]]; }
    [$status,$result] = fmIdRequest('profile',['visit'=>$visit && !headers_sent()]);
    if ($status === 200 && !empty($result['identity']['public_id'])) {
        if (!headers_sent() && isset($result['expires'])) {
            fmSetCookie('Session',fmToken('Session'),$result['expires']);
        }
        return [200,$result['identity']];
    }
    if ($status === 403 && !headers_sent()) { fmSetCookie('Session','',1); }
    return [$status === 403 ? 401 : 503,[]];
}

function fmAccountRoute(string $path): never
{
    header('Cache-Control: private, no-store');
    header('Referrer-Policy: no-referrer');
    $id = fmScheme().'://id.faero.top';
    $auto = $path === '/account/auto';
    if ($auto) {
        header("Content-Security-Policy: frame-ancestors 'self'; default-src 'none'; script-src 'self'");
        if ($_SERVER['REQUEST_METHOD'] === 'GET') {
            if (fmProfile(false)[0] === 200) {
                exit('<script src="/files/js/auto-ready.js"></script>');
            }
            $proof = bin2hex(random_bytes(32));
            fmSetCookie('Auto',$proof,time()+180);
            header('Location: '.$id.'/silent?client=fm&challenge='.hash('sha256',$proof),true,303);
            exit;
        }
    }
    if ($path === '/account/status' && $_SERVER['REQUEST_METHOD'] === 'GET') {
        header('Content-Type: text/plain; charset=utf-8');
        header('X-Content-Type-Options: nosniff');
        [$status,$identity] = fmProfile(false);
        if ($status === 503) { http_response_code(503); }
        exit($identity['topbar_label'] ?? $identity['nick'] ?? '');
    }
    if ($path === '/account/login' && $_SERVER['REQUEST_METHOD'] === 'GET') {
        $proof = bin2hex(random_bytes(32));
        fmSetCookie('Proof',$proof,time()+1200);
        fmSetCookie('Next',($_GET['next'] ?? '') === 'suggest' ? 'suggest' : 'home',time()+1200);
        header('Location: '.$id.'/authorize?client=fm&challenge='.hash('sha256',$proof),true,303);
        exit;
    }
    $code = $_POST['code'] ?? '';
    $proofName = $auto ? 'Auto' : 'Proof';
    if (($auto || $path === '/account/callback') && $_SERVER['REQUEST_METHOD'] === 'POST'
        && ($_SERVER['HTTP_ORIGIN'] ?? $id) === $id && fmToken($proofName)
        && is_string($code) && preg_match('/^[a-f0-9]{64}$/D',$code)) {
        [$status,$result] = fmIdRequest('exchange',['proof'=>fmToken($proofName),'code'=>$code]);
        if ($status === 200) {
            fmSetCookie('Session',$result['session'],$result['expires']);
            fmSetCookie($proofName,'',1);
            if ($auto) { exit('<script src="/files/js/auto-ready.js"></script>'); }
            fmSetCookie('Next','',1);
            $target = ($_COOKIE[fmCookie('Next')] ?? '') === 'suggest' ? '/suggest' : '/';
            header('Location: '.$target,true,303);
            exit;
        }
        if ($status === 503) { http_response_code(503); exit('FaeroAccount временно недоступен.'); }
    }
    http_response_code(403);
    exit('Код недействителен. <a href="/account/login">Войти снова</a>');
}

<?php
declare(strict_types=1);
require_once __DIR__.'/station.php';

function fmScheme(): string
{
    if (getenv('FM_STANDALONE')) return parse_url(FM_SITE, PHP_URL_SCHEME);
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
    require_once dirname(__DIR__, 3).'/app/shared/id-http.php';
    return sharedIdRequest('fm', fmToken('Session'), fmScheme()==='https',
        $action, $params, $_SERVER['HTTP_USER_AGENT'] ?? '');
}

function fmProfile(bool $visit = true): array
{
    if (!FM_ID || !fmToken('Session')) { return [401,[]]; }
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
    $id = str_starts_with(FM_ID, '//') ? fmScheme().':'.FM_ID : FM_ID;
    $account = $id . (getenv('FM_STANDALONE') ? '' : '/account');
    $auto = $path === '/account/auto';
    if ($auto) {
        header("Content-Security-Policy: frame-ancestors 'self'; default-src 'none'; script-src 'self'");
        if ($_SERVER['REQUEST_METHOD'] === 'GET') {
            if (fmProfile(false)[0] === 200) {
                exit('<script src="/files/js/auto-ready.js"></script>');
            }
            $proof = bin2hex(random_bytes(32));
            fmSetCookie('Auto',$proof,time()+180);
            header('Location: '.$account.'/silent?client=fm&challenge='.hash('sha256',$proof),true,303);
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
        header('Location: '.$account.'/authorize?client=fm&challenge='.hash('sha256',$proof),true,303);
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

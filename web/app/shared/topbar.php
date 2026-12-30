<?php
// Same catalog for the home page, JSON API and server-rendered bars (including IE6).
function portalServices(): array
{
    return [
        ['FaeroChat', 'https://faerochat.t.me/', 'faerochat.gif'],
        ['FaeroFM', 'http://fm.faero.top/', 'radio.gif'],
        ['Файлы', 'http://files.faero.top/', 'files.gif'],
        ['Inori Aizawa', 'http://inori.faero.top/', 'inori.gif'],
    ];
}

function topbarData(): array
{
    $links = [['name'=>'Faero.Top','url'=>'//faero.top/']];
    foreach (portalServices() as [$name,$url]) {
        $links[] = ['name'=>defined('PORTAL_LANGUAGES') ? tr($name) : $name,
                    'url'=>preg_replace('~^https?:~','',$url)];
    }
    $links[] = ['name'=>'Telegram','url'=>'//faerotop.t.me/'];
    return ['links'=>$links,'account'=>['name'=>'FaeroAccount','url'=>'//id.faero.top/']];
}

// The original page keeps its state (including live audio) and refreshes SSO on focus.
function accountTab(string $element, string $client): void
{
    ?>
    <script type="text/javascript">
    (function () {
        var link = document.getElementById(<?= json_encode($element) ?>);
        if (!link) { return; }
        link.onclick = function (event) {
            event = event || window.event;
            if (event && (event.ctrlKey || event.shiftKey || event.altKey || event.metaKey)) { return true; }
            var tab = window.open('about:blank', '_blank');
            if (!tab) { return true; }
            tab.opener = null;
            tab.location.replace(location.protocol + '//id.faero.top/?from=<?= rawurlencode($client) ?>#service-tab');
            return false;
        };
    }());
    </script>
    <?php
}

function renderTopbar(?string $nick = null, ?string $accountUrl = null): void
{
    $bar = topbarData();
    $escape = static fn($v) => htmlspecialchars($v, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    ?>
<style type="text/css">
.faero-tb-wrap {
    width: 100% !important;
    background: #111 !important;
    background: -moz-linear-gradient(top, #1c1c1c, #0d0d0d) !important;
    background: -webkit-linear-gradient(top, #1c1c1c, #0d0d0d) !important;
    background: linear-gradient(to bottom, #1c1c1c, #0d0d0d) !important;
    filter: progid:DXImageTransform.Microsoft.gradient(startColorstr='#1c1c1c', endColorstr='#0d0d0d', GradientType=0) !important;
    border-bottom: 1px solid #292929 !important;
    font: bold 11px/26px 'Fira Sans Condensed', Ubuntu, Arial, sans-serif !important;
    position: relative !important; z-index: 2;
    margin: 0 !important;
    padding: 0 !important;
}
.faero-tb-wrap .faero-tb-inner { width: 850px !important; max-width: 96% !important; margin: 0 auto !important; border: 0 !important; border-collapse: collapse !important; }
.faero-tb-wrap .faero-tb-inner td { padding: 0 !important; height: 26px !important; vertical-align: middle !important; white-space: nowrap !important; border: 0 !important; background: transparent !important; }
.faero-tb-wrap .faero-tb-inner a { display: inline-block !important; vertical-align: middle !important; color: #dedbd2 !important; text-decoration: none !important; padding: 0 4px !important; font: inherit !important; }
.faero-tb-wrap .faero-tb-inner a:hover { color: #fff !important; text-decoration: none !important; }
.faero-tb-wrap .faero-tb-sep { display: inline-block !important; vertical-align: middle !important; color: #777 !important; padding: 0 2px !important; }
.faero-tb-wrap .faero-tb-right { text-align: right !important; }
.faero-tb-wrap .faero-tb-right a { max-width: 250px; overflow: hidden; text-overflow: ellipsis; }
@media screen and (min-width: 1400px) { .faero-tb-wrap .faero-tb-inner { width: 1080px !important; } .faero-tb-wrap { font-size: 12px !important; } }
@media screen and (min-width: 1900px) { .faero-tb-wrap .faero-tb-inner { width: 1180px !important; } .faero-tb-wrap { font-size: 13px !important; } }
@media screen and (max-width: 849px) {
    .faero-tb-wrap { display: none !important; }
}
</style>
<div class="faero-tb-wrap">
    <table class="faero-tb-inner" cellpadding="0" cellspacing="0" border="0" summary="">
        <tr>
            <td>
                <?php foreach ($bar['links'] as $index=>$link): ?>
                <?php if ($index): ?><span class="faero-tb-sep">|</span><?php endif; ?>
                <a class="faero-tb-link" href="<?= $escape($link['url']) ?>"><?= $escape($link['name']) ?></a>
                <?php endforeach; ?>
            </td>
            <td class="faero-tb-right"><a id="topbar-account" class="faero-tb-right-link" href="<?= $escape($accountUrl ?? $bar['account']['url']) ?>"><?= $escape($nick !== null && $nick !== '' ? $nick : $bar['account']['name']) ?></a></td>
        </tr>
    </table>
</div>
<?php
}

if (!defined('TOPBAR_LIBRARY')) {
    renderTopbar($topbarNick ?? null, $topbarAccountUrl ?? null);
    $host = $_SERVER['HTTP_HOST'] ?? '';
    if ($host === 'fm.faero.top' || $host === 'files.faero.top') {
        accountTab('topbar-account', $host === 'fm.faero.top' ? 'fm' : 'files');
    }
}

<!-- DASHED LINE DIVIDER -->
<div class="dashed-cutter"></div>

<!-- FOOTER NAVIGATION -->
<table class="fm-footer-table" cellpadding="0" cellspacing="0" border="0" style="table-layout: fixed;">
    <tr>
        <td valign="top" style="width: 20%; text-align: center; padding: 0;">
            <div class="fm-footer-hdr" style="font-size: 12px; letter-spacing: 0;">
                <a href="<?= empty($fmIdentity) ? '/account/login?next=suggest' : '/suggest' ?>" target="_blank" onclick="return openSongSuggestion(this);">Предложить песню</a>
            </div>
        </td>
        <td valign="top" style="width: 20%; text-align: center; padding: 0;">
            <div class="fm-footer-hdr" style="font-size: 12px; letter-spacing: 0;">
                <a href="/clients" target="_blank">Клиенты</a>
            </div>
        </td>
        <td valign="top" style="width: 20%; text-align: center; padding: 0;">
            <div class="fm-footer-hdr" style="font-size: 12px; letter-spacing: 0;">
                <a href="/about" target="_blank">О FaeroFM</a>
            </div>
        </td>
        <td valign="top" style="width: 20%; text-align: center; padding: 0;">
            <div class="fm-footer-hdr" style="font-size: 12px; letter-spacing: 0;">
                <a href="/apidocs" target="_blank">Документация API</a>
            </div>
        </td>
        <td valign="top" style="width: 20%; text-align: center; padding: 0;">
            <div class="fm-footer-hdr" style="font-size: 12px; letter-spacing: 0;">
                <a href="/copyright" target="_blank">Правообладателям</a>
            </div>
        </td>
    </tr>
</table>

<script type="text/javascript">
function openSongSuggestion(link) {
    var account = document.getElementById('topbar-account');
    if (!account || account.href.indexOf('/account/login') !== -1) {
        link.href = '/account/login?next=suggest';
        return true;
    }
    link.href = '/suggest';
    var popup = window.open(link.href, 'faerofmSuggestion', 'width=620,height=250,resizable=yes,scrollbars=yes');
    if (!popup) return true;
    try { popup.focus(); } catch (e) {}
    return false;
}
</script>

<!-- ССЫЛКИ ДЛЯ ТЕЛЕФОНОВ (в потоке; на десктопе скрыто, см. mobile.css) -->
<div class="fm-footlinks">
    <span class="fm-fl-row"><a href="<?= empty($fmIdentity) ? '/account/login?next=suggest' : '/suggest' ?>" target="_blank" onclick="return openSongSuggestion(this);">Предложить песню</a><span class="fm-mnav-dot">·</span><a href="/clients">Клиенты</a></span>
    <span class="fm-fl-row"><a href="/about">О FaeroFM</a><span class="fm-mnav-dot">·</span><a href="/apidocs">Документация API</a></span>
    <span class="fm-fl-row"><a href="/copyright">Правообладателям</a></span>
</div>

<div style="text-align: center; color: #888888; font-size: 12px; line-height: 1.5; padding: 0 8px 20px;">
    За предоставление прокси-сервера — спасибо
    <a href="//senko.digital/" target="_blank" rel="noopener noreferrer" style="color: #bbbbbb; text-decoration: none;">Senko://Digital</a>
</div>

<script type="text/javascript">
(function() {
    function setBlankTargets() {
        var links = document.getElementsByTagName('a');
        for (var i = 0; i < links.length; i++) {
            var a = links[i];
            var href = a.getAttribute('href');
            var onclick = a.getAttribute('onclick');
            if (onclick && onclick.indexOf('close') !== -1) {
                continue;
            }
            var target = a.getAttribute('target');
            if (target && target.toLowerCase() === '_self') {
                continue;
            }
            var className = a.className || '';
            if (className.indexOf('req-page-btn') !== -1 || className.indexOf('req-reset-btn') !== -1) {
                continue;
            }
            if (href && href !== '#' && href.indexOf('#') !== 0 && href.indexOf('javascript:') !== 0) {
                if (!target) {
                    a.setAttribute('target', '_blank');
                    try { a.setAttribute('rel', 'noopener noreferrer'); } catch(e) {}
                }
            }
        }
    }
    setBlankTargets();
    if (window.addEventListener) {
        window.addEventListener('DOMContentLoaded', setBlankTargets, false);
    } else if (window.attachEvent) {
        window.attachEvent('onload', setBlankTargets);
    }
})();
</script>

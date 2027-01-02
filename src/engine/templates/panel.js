    const stationName = document.body.dataset.name;
    // Keep a single logout form and site link across orientation changes.
    const narrowPanel = window.matchMedia('(max-width: 800px)');
    const barActions = document.querySelector('.app-bar-actions');
    const stationLinks = barActions.querySelectorAll('a, form');
    function placeStationLinks() {
      const parent = narrowPanel.matches ? document.getElementById('sidebar') : barActions;
      stationLinks.forEach(link => parent.appendChild(link));
    }
    placeStationLinks();
    narrowPanel.addEventListener('change', placeStationLinks);
    const sessionDialog = document.getElementById('session-expired');
    sessionDialog.addEventListener('cancel', event => event.preventDefault());
    async function studioFetch(url, options) {
      if (sessionDialog.open) throw new Error('Сессия завершена');
      const response = await window.fetch(url, options);
      if (response.status === 401 && url.startsWith('/api/') && !sessionDialog.open) {
        if (!sessionDialog.showModal) location.replace('/login');
        else sessionDialog.showModal();
      }
      return response;
    }
    async function resumeSession() {
      if (!sessionDialog.open) return;
      const status = sessionDialog.querySelector('[role=status]');
      try {
        const response = await window.fetch('/api/services/status', {cache:'no-store'});
        if (!response.ok) {
          status.textContent = response.status === 401 ? 'Сначала войдите в Studio.' : 'Сервис недоступен.';
          return;
        }
        sessionDialog.close();
        status.textContent = '';
        fetchNowPlaying();
        updateStudioHealth();
      } catch { status.textContent = 'Не удалось связаться со станцией.'; }
    }
    window.addEventListener('focus', resumeSession);
    let currentNowPlaying = null;
    let progressAnimation = null;

    function renderElapsed() {
      const label = document.getElementById('np-elapsed-txt');
      const text = formatTime((progressAnimation?.currentTime || 0) / 1000);
      if (label.textContent !== text) label.textContent = text;
    }
    setInterval(() => {
      if (!document.hidden && document.querySelector('#tab-nowplaying.active')) renderElapsed();
    }, 250);

    function syncProgress(np, previousId) {
      const duration = Math.max(0, Number(np.duration) || 0) * 1000;
      const position = Math.min(duration, Math.max(0, Number(np.elapsed) || 0) * 1000);
      if (!duration || !progressAnimation || previousId !== np.song?.id ||
          progressAnimation.effect.getTiming().duration !== duration) {
        progressAnimation?.cancel();
        progressAnimation = null;
        if (duration) {
          progressAnimation = document.getElementById('np-progress-fill').animate(
            [{transform:'scaleX(0)'}, {transform:'scaleX(1)'}],
            {duration, easing:'linear', fill:'forwards'}
          );
          progressAnimation.currentTime = position;
        }
      } else if (Math.abs(progressAnimation.currentTime - position) > 2000) {
        // Ignore rounding and cache jitter in the whole-second station clock.
        progressAnimation.currentTime = position;
        if (position < duration) progressAnimation.play();
      }
      document.getElementById('np-duration-txt').textContent = formatTime(duration / 1000);
      renderElapsed();
    }
    let fullLibrary = [];

    function escapeHtml(value) {
      return String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
      })[ch]);
    }

    // JavaScript arguments inside an HTML attribute need both encodings.
    function htmlJsArg(value) {
      return escapeHtml(JSON.stringify(String(value == null ? '' : value)));
    }

    let rowActionsButton = null;
    let menuAnchor;
    function closeRowActions() {
      const popup = document.getElementById('row-actions-popup');
      popup.hidden = true;
      if (rowActionsButton) rowActionsButton.setAttribute('aria-expanded', 'false');
      rowActionsButton = null;
    }
    function openRowActions(event, kind, id) {
      const button = event.currentTarget;
      if (rowActionsButton === button) { closeRowActions(); return; }
      closeRowActions();
      const popup = document.getElementById('row-actions-popup');
      const actions = kind === 'track'
        ? [['В очередь', () => orderTrack(id)], ['Метаданные', () => openMetadataEditor(id)],
           ['Обрезать аудио', () => openTrimEditor(id)], ['Удалить', () => deleteTrack(id)]]
        : [['Сыграть сейчас', () => triggerJingle(id)], ['Удалить', () => deleteJingle(id)]];
      popup.textContent = '';
      actions.forEach(([label, action]) => {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'btn btn-outline';
        item.setAttribute('role', 'menuitem');
        item.textContent = label;
        if (label === 'Удалить') item.style.color = 'var(--danger)';
        item.onclick = () => { closeRowActions(); action(); };
        popup.appendChild(item);
      });
      popup.hidden = false;
      rowActionsButton = button;
      button.setAttribute('aria-expanded', 'true');
      const rect = button.getBoundingClientRect();
      menuAnchor = rect;
      const width = popup.offsetWidth, height = popup.offsetHeight;
      popup.style.left = Math.max(8, Math.min(window.innerWidth - width - 8, rect.right - width)) + 'px';
      const below = rect.bottom + 4;
      popup.style.top = (below + height <= window.innerHeight - 8
        ? below : Math.max(8, rect.top - height - 4)) + 'px';
    }
    document.addEventListener('click', event => {
      const popup = document.getElementById('row-actions-popup');
      if (rowActionsButton && !popup.contains(event.target) && !rowActionsButton.contains(event.target)) closeRowActions();
    });
    document.addEventListener('keydown', event => { if (event.key === 'Escape' && rowActionsButton) closeRowActions(); });
    window.addEventListener('scroll', () => {
      if (!rowActionsButton) return;
      const rect = rowActionsButton.getBoundingClientRect();
      if (rect.left !== menuAnchor.left || rect.top !== menuAnchor.top) closeRowActions();
    }, true);
    window.addEventListener('resize', () => { if (rowActionsButton) closeRowActions(); });

    let snackbarTimer;
    function showSnackbar(msg) {
      clearTimeout(snackbarTimer);
      const s = document.getElementById('snackbar');
      s.textContent = msg;
      s.className = 'snackbar show';
      snackbarTimer = setTimeout(() => { s.className = 'snackbar'; }, 3200);
    }

    function formatTime(sec) {
      if (!sec || isNaN(sec)) return "00:00";
      sec = Math.floor(sec);
      const m = Math.floor(sec / 60);
      const s = sec % 60;
      return (m < 10 ? "0" + m : m) + ":" + (s < 10 ? "0" + s : s);
    }

    function toggleMenu(force) {
      const sidebar = document.getElementById('sidebar');
      const open = typeof force === 'boolean' ? force : !sidebar.classList.contains('open');
      sidebar.classList.toggle('open', open);
      document.querySelector('[aria-controls="sidebar"]').setAttribute('aria-expanded', String(open));
    }

    function switchTab(tabId) {
      const targetPanel = document.getElementById('tab-' + tabId);
      if (!targetPanel?.classList.contains('tab-panel')) return;
      document.querySelectorAll('studio-player audio').forEach(audio => audio.pause());
      toggleMenu(false);
      document.querySelectorAll('.tab-btn').forEach(btn => {
        const selected = btn.getAttribute('onclick') === `switchTab('${tabId}')`;
        btn.classList.toggle('active', selected);
        if (selected) {
          btn.setAttribute('aria-current','page');
          document.getElementById('section-title').textContent = btn.textContent;
          document.title = btn.textContent + ' — ' + stationName + ' Studio';
        } else btn.removeAttribute('aria-current');
      });
      document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
      targetPanel.classList.add('active');
      if (location.hash.slice(1) !== tabId && (location.hash || tabId !== 'nowplaying'))
        history.pushState(null, '', '#' + tabId);
      window.scrollTo(0,0);
      loadTab(tabId);
    }
    function restoreTab() {
      const hash = location.hash.slice(1);
      const id = hash === 'diagnostics' ? 'ipstats' : hash === 'calendar' ? 'podcasts' : hash;
      if (id !== hash || hash === 'transition') history.replaceState(null, '', '#' + (hash === 'transition' ? 'nowplaying' : id));
      switchTab(document.getElementById('tab-' + id)?.classList.contains('tab-panel') ? id : 'nowplaying');
    }
    window.addEventListener('hashchange', restoreTab);
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && document.querySelector('#sidebar.open')) {
        toggleMenu(false);
        document.querySelector('[aria-controls=sidebar]').focus();
      }
    });

    function loadTab(tabId) {
      const loaders = {
        queue: loadQueue, orders: loadOrders, podcasts: loadPodcasts, library: loadLibrary,
        downloads: loadPlaylistSync, duplicates: loadDuplicates, jingles: loadJingles,
        history: loadHistory, ipstats: loadIpStats
      };
      if (loaders[tabId]) return loaders[tabId]();
    }

    function studioIcon(name) {
      return `<svg class="icon" aria-hidden="true"><use href="#icon-${name}"/></svg>`;
    }
    document.addEventListener('play', event => {
      if (event.target.tagName === 'AUDIO') document.querySelectorAll('audio').forEach(other => {
        if (other !== event.target) other.pause();
      });
    }, true);
    customElements.define('studio-player', class extends HTMLElement {
      connectedCallback() {
        const pair = this.closest('.compare-pair');
        this.innerHTML = `<div class="listen-bar">
          <button type="button" title="Назад на 10 секунд">${studioIcon('replay_10')}</button>
          <button type="button" class="listen-play" title="Воспроизвести">${studioIcon('play_arrow')}</button>
          <button type="button" title="Вперёд на 10 секунд">${studioIcon('forward_10')}</button>
          <div class="listen-clock"><span>00:00</span><input type="range" min="0" max="1" step="0.01" value="0" aria-label="Позиция"><span>--:--</span></div>
          <button type="button" title="Выключить звук">${studioIcon('volume_up')}</button>
          <input class="listen-volume" type="range" min="0" max="1" step="0.01" value="1" aria-label="Громкость">
          ${pair ? '' : '<button type="button" class="listen-speed" title="Скорость воспроизведения">1×</button>'}
        </div><div class="listen-error" role="status"></div>`;
        const [back, play, next, mute, speed] = this.querySelectorAll('button');
        const [seek, volume] = this.querySelectorAll('input');
        volume.hidden = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
          (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
        const [elapsed, total] = this.querySelectorAll('.listen-clock > span');
        const error = this.querySelector('.listen-error');
        const options = pair ? [...pair.querySelectorAll('[data-src]:not(:disabled)')] : [this];
        const tracks = options.map(option => {
          const audio = document.createElement('audio');
          audio.preload = 'none';
          audio.src = option.dataset.src;
          this.append(audio);
          return audio;
        });
        let active = tracks[0];
        let pending = null;
        const duration = () => Number.isFinite(active.duration) ? active.duration : Number(this.dataset.duration) || 0;
        const paint = input => input.style.setProperty('--played', `${100 * input.value / input.max}%`);
        function draw() {
          const time = pending ?? active.currentTime;
          const stamp = formatTime(time);
          const length = duration() ? formatTime(duration()) : '--:--';
          if (elapsed.textContent !== stamp) {
            elapsed.textContent = stamp;
            seek.setAttribute('aria-valuetext', stamp);
          }
          if (total.textContent !== length) total.textContent = length;
          if (seek.disabled !== !duration()) seek.disabled = !duration();
          if (Number(seek.max) !== (duration() || 1)) seek.max = duration() || 1;
          seek.value = time;
          paint(seek);
        }
        const tick = () => {
          cancelAnimationFrame(this.frame);
          draw();
          if (!active.paused && this.isConnected) this.frame = requestAnimationFrame(tick);
        };
        function move(time) {
          pending = Math.max(0, time);
          if (active.readyState && duration()) {
            active.currentTime = Math.min(pending, duration());
            pending = null;
          } else active.preload = 'metadata';
          draw();
        }
        function start() {
          const audio = active;
          error.textContent = '';
          audio.play().catch(e => {
            if (audio === active && e.name !== 'AbortError') error.textContent = 'Не удалось воспроизвести запись.';
          });
        }
        function update() {
          play.title = active.paused ? 'Воспроизвести' : 'Пауза';
          play.innerHTML = studioIcon(active.paused ? 'play_arrow' : 'pause');
          tick();
        }
        function sound() {
          const silent = active.muted || !active.volume;
          mute.title = silent ? 'Включить звук' : 'Выключить звук';
          mute.innerHTML = studioIcon(silent ? 'volume_off' : 'volume_up');
          volume.value = silent ? 0 : active.volume;
          paint(volume);
        }
        tracks.forEach((audio, i) => {
          audio.onloadedmetadata = () => {
            if (pair && Number.isFinite(audio.duration)) options[i].querySelector('time').textContent = formatTime(audio.duration);
            if (active !== audio) return;
            if (pending !== null) move(pending);
            draw();
          };
          audio.onplay = audio.onpause = audio.onended = () => { if (audio === active) update(); };
          audio.onerror = () => { if (audio === active) error.textContent = 'Запись недоступна. Обновите страницу.'; };
          if (!pair) return;
          options[i].setAttribute('aria-pressed', String(i === 0));
          options[i].onclick = () => {
            if (audio === active) return;
            const resume = !active.paused;
            const position = pending ?? active.currentTime;
            active.pause();
            active = audio;
            error.textContent = '';
            options.forEach(option => option.setAttribute('aria-pressed', String(option === options[i])));
            move(position);
            if (resume) start();
            update();
          };
        });
        play.onclick = () => active.paused ? start() : active.pause();
        back.onclick = () => move((pending ?? active.currentTime) - 10);
        next.onclick = () => move((pending ?? active.currentTime) + 10);
        seek.oninput = () => move(Number(seek.value));
        volume.oninput = () => {
          tracks.forEach(a => { a.volume = Number(volume.value); a.muted = false; });
          sound();
        };
        mute.onclick = () => {
          tracks.forEach(a => { if (!a.volume) a.volume = 1; else a.muted = !a.muted; });
          sound();
        };
        if (speed) speed.onclick = () => {
          const rates = [1, 1.25, 1.5, 1.75, 2, 0.75];
          active.playbackRate = rates[(rates.indexOf(active.playbackRate)+1) % rates.length];
          speed.textContent = active.playbackRate + '×';
        };
        sound();
        draw();
        if (pair) {
          this.observer = new IntersectionObserver(entries => {
            if (!entries[0].isIntersecting) return;
            tracks.forEach(a => a.preload = 'metadata');
            this.observer.disconnect();
          });
          this.observer.observe(this);
        }
      }
      disconnectedCallback() {
        this.observer?.disconnect();
        cancelAnimationFrame(this.frame);
        this.querySelectorAll('audio').forEach(a => a.pause());
      }
    });
    async function podcastRequest(url, options) {
      const response = await studioFetch(url, options);
      const data = await response.json();
      if (!response.ok || data.success === false) throw new Error(data.error || 'Ошибка запроса');
      return data;
    }
    function podcastFileSelected(input) {
      if (input.files.length) uploadPodcast();
    }
    async function uploadPodcast() {
      const input = document.getElementById('podcast-file');
      const message = document.getElementById('podcast-message');
      const button = document.getElementById('podcast-upload-button');
      const filename = document.getElementById('podcast-filename');
      if (!input.files.length) { message.textContent = 'Выберите аудиофайл.'; return; }
      const body = new FormData();
      body.append('file', input.files[0]);
      filename.textContent = input.files[0].name;
      button.disabled = true;
      button.textContent = 'Загрузка...';
      message.textContent = 'Загрузка и проверка файла...';
      try {
        await podcastRequest('/api/podcasts/upload', {method: 'POST', body});
        message.textContent = 'Выпуск загружен.';
        await loadPodcasts();
      } catch (e) { message.textContent = e.message; }
      finally {
        input.value = '';
        button.disabled = false;
        button.textContent = 'Выбрать аудиофайл';
      }
    }
    let episodes = [];
    function editEpisode(id) {
      const item = episodes.find(row => row.id === id);
      if (!item) return;
      const form = document.getElementById('episode-form');
      form.dataset.id = id;
      for (const field of form.elements) {
        if (field.name) field.value = item[field.name] || '';
      }
      document.getElementById('episode-error').textContent = '';
      document.getElementById('episode-dialog').showModal();
    }

    async function saveEpisode(event) {
      event.preventDefault();
      const form = event.currentTarget;
      const button = form.querySelector('[type=submit]');
      const id = form.dataset.id;
      button.disabled = true;
      try {
        await podcastRequest('/api/podcasts/' + encodeURIComponent(id) + '/metadata', {
          method: 'POST', headers: {'Content-Type':'application/json'},
          body: JSON.stringify(Object.fromEntries(new FormData(form)))
        });
        document.getElementById('episode-dialog').close();
        await loadPodcasts();
        showSnackbar('Метаданные сохранены');
      } catch (e) {
        document.getElementById('episode-error').textContent = e.message;
      } finally { button.disabled = false; }
    }

    function podcastAirTime(item, upcoming) {
      const played = item.status === 'played';
      if (item.live || (!played && !upcoming)) return '';
      const timestamp = played ? item.played_at || item.scheduled_at : item.scheduled_at;
      const date = new Date(timestamp * 1000);
      if (!timestamp || !Number.isFinite(date.getTime())) return '';
      const when = date.toLocaleString('ru-RU', {
        day:'2-digit', month:'2-digit', year:'numeric', hour:'2-digit', minute:'2-digit'
      });
      return played && !item.played_at ? 'по плану ' + when : when;
    }

    let podcastRequestId = 0;
    async function loadPodcasts(background = false) {
      const requestId = ++podcastRequestId;
      const target = document.getElementById('podcast-list');
      try {
        const data = await podcastRequest('/api/podcasts');
        if (requestId !== podcastRequestId) return;
        const previous = new Map(episodes.map(item => [item.id, item]));
        episodes = data.items;
        const statuses = {draft:'Не запланирован', scheduled:'Ожидает эфира', dispatching:'Передаётся в эфир',
                          queued:'Ожидает начала', played:'Вышел в эфир', missed:'Пропущен — проверьте файл и время',
                          uncertain:'Неизвестный статус — проверьте эфир вручную'};
        if (!data.items.length) {
          target.innerHTML = '<div class="podcast-empty"><strong>Нет выпусков</strong><span>Загрузите первый аудиофайл, чтобы настроить его эфир.</span></div>';
          return;
        }
        const cards = data.items.map(item => {
          const id = escapeHtml(item.id);
          const upcoming = item.status === 'scheduled' && item.scheduled_at * 1000 > Date.now();
          const when = podcastAirTime(item, upcoming);
          const status = item.live ? 'Сейчас в эфире' : item.status === 'scheduled' && !upcoming ? 'Ожидает начала' : statuses[item.status] || item.status;
          const editable = !item.live && ['draft','scheduled','played','missed'].includes(item.status);
          const info = [item.album, item.season && 'Сезон ' + item.season, item.episode && 'Выпуск ' + item.episode,
            item.year, item.genre].filter(Boolean).join(' · ');
          const cover = item.cover ? `/api/podcasts/${id}/cover?v=${item.cover}` : '/files/Cover.png';
          return `<article class="podcast-item" id="episode-${id}">
            <div class="episode-art">
              <input type="file" accept="image/jpeg,image/png,image/webp" id="cover-${id}" hidden onchange="uploadPodcastCover('${id}')">
              <button class="episode-cover" type="button" onclick="document.getElementById('cover-${id}').click()">
                <img src="${cover}" loading="lazy" alt=""><span>${item.cover ? 'Сменить обложку' : 'Добавить обложку'}</span>
              </button>
              ${item.custom && item.embedded ? `<button class="restore-cover" onclick="episodeAction('${id}','restore-cover',this)">Вернуть из аудио</button>` : ''}
            </div>
            <div>
              <div class="podcast-item-head">
                <h3 class="podcast-item-title">${escapeHtml(item.title)}</h3>
                <div class="podcast-status${item.status === 'played' ? ' podcast-played' : ''}">${escapeHtml(status)}${when ? ' · ' + escapeHtml(when) : ''}</div>
              </div>
              <div class="episode-author">${escapeHtml(item.artist)}</div>
              <div class="podcast-item-meta">${escapeHtml(info)}</div>
              ${item.description ? `<div class="episode-description">${escapeHtml(item.description)}</div>` : ''}
              <studio-player data-duration="${Number(item.duration)}" data-src="/api/podcasts/${id}/preview"></studio-player>
              ${editable ? `<div class="podcast-controls">
                <button class="btn btn-raised" onclick="episodeAction('${id}','play',this)">В эфир сейчас</button>
                <button class="btn btn-outline" onclick="openSchedule('${id}')">${upcoming ? 'Перенести' : item.status === 'played' ? 'Запланировать повтор' : 'Запланировать'}</button>
                ${item.status === 'scheduled' ? `<button class="btn btn-flat" onclick="cancelPodcast('${id}')">Отменить эфир</button>` : ''}
                <button class="btn btn-outline" onclick="editEpisode('${id}')">Изменить</button>
                <button class="btn btn-outline-danger" onclick="episodeAction('${id}','delete',this)">Удалить</button>
              </div>` : ''}
            </div>
          </article>`;
        });
        if (!background || previous.size !== episodes.length || episodes.some(item => !previous.has(item.id))) target.innerHTML = cards.join('');
        else episodes.forEach((item, i) => {
          const card = document.getElementById('episode-' + item.id);
          const old = previous.get(item.id);
          if (card && (JSON.stringify(old) !== JSON.stringify(item) ||
            (item.status === 'scheduled' && item.scheduled_at * 1000 <= Date.now() && card.querySelector('.podcast-status').textContent.includes('·'))))
            card.outerHTML = cards[i];
        });
      } catch (e) { if (!background && requestId === podcastRequestId) target.textContent = e.message; }
    }
    async function episodeAction(id, action, button) {
      const item = episodes.find(row => row.id === id);
      if (!item) return;
      const scheduled = item.status === 'scheduled' ? ' Запланированный эфир будет отменён.' : '';
      if (action === 'play' && !confirm(`Прервать текущий эфир и включить «${item.title}»?${scheduled}`)) return;
      if (action === 'delete' && !confirm(`Безвозвратно удалить «${item.title}» вместе с аудиофайлом и обложками?${scheduled}`)) return;
      if (action === 'restore-cover' && !confirm('Заменить загруженную обложку встроенной картинкой из аудио?')) return;
      button.disabled = true;
      try {
        const result = await podcastRequest(`/api/podcasts/${id}/${action}`, {method:'POST'});
        await loadPodcasts(true);
        showSnackbar(action === 'delete' ? 'Выпуск удалён' : action === 'restore-cover' ? 'Обложка восстановлена' :
          result.started ? 'Выпуск передан в эфир' : 'Выпуск в очереди. Проверьте начало эфира.');
      } catch (e) { showSnackbar(e.message); }
      finally { button.disabled = false; }
    }
    function openSchedule(id) {
      const item = episodes.find(row => row.id === id);
      if (!item) return;
      const form = document.getElementById('schedule-form');
      form.dataset.id = id;
      const local = date => new Date(date.getTime() - date.getTimezoneOffset()*60000).toISOString().slice(0,16);
      const input = document.getElementById('schedule-date');
      input.min = local(new Date(Date.now()+10000));
      input.value = item.status === 'scheduled' && item.scheduled_at*1000 > Date.now() ? local(new Date(item.scheduled_at*1000)) : '';
      document.getElementById('schedule-title').textContent = item.title;
      document.getElementById('schedule-error').textContent = '';
      document.getElementById('schedule-dialog').showModal();
    }
    async function schedulePodcast(event) {
      event.preventDefault();
      const id = event.currentTarget.dataset.id;
      const date = new Date(document.getElementById('schedule-date').value);
      try {
        await podcastRequest('/api/podcasts/schedule', {method:'POST', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({id, scheduled_at:date.getTime()/1000})});
        document.getElementById('schedule-dialog').close();
        await loadPodcasts(true);
      } catch(e) { document.getElementById('schedule-error').textContent = e.message; }
    }
    async function cancelPodcast(id) {
      try {
        await podcastRequest('/api/podcasts/cancel', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({id})});
        await loadPodcasts();
      } catch(e) { showSnackbar(e.message); }
    }
    async function uploadPodcastCover(id) {
      const input = document.getElementById('cover-' + id);
      if (!input.files.length) { showSnackbar('Выберите изображение'); return; }
      const body = new FormData(); body.append('file', input.files[0]);
      try { await podcastRequest('/api/podcasts/' + id + '/cover', {method:'POST', body}); await loadPodcasts(true); showSnackbar('Обложка загружена'); }
      catch(e) { showSnackbar(e.message); }
      finally { input.value = ''; }
    }

    let displayedAlbumTrack = '';
    let savedPlaylistSettings = null;
    async function loadOrders() {
      const tbody = document.getElementById('orders-table-body');
      try {
        const response = await studioFetch('/api/station/1/orders', {cache: 'no-store'});
        if (!response.ok) throw new Error();
        const orders = await response.json();
        tbody.textContent = '';
        if (!orders.length) { tbody.innerHTML = '<tr><td colspan="4">Заказов пока нет.</td></tr>'; return; }
        orders.forEach(item => {
          const row = document.createElement('tr');
          const time = Number(item.time);
          const date = time ? new Date(time * 1000).toLocaleString('ru-RU') : 'Неизвестно';
          [date, item.artist || '—', item.title || '—', item.ip || 'Неизвестно'].forEach(value => {
            const cell = document.createElement('td');
            cell.textContent = value;
            row.appendChild(cell);
          });
          tbody.appendChild(row);
        });
      } catch (e) { tbody.textContent = 'Не удалось загрузить историю заказов.'; }
    }

    async function updateStudioHealth() {
      const box = document.getElementById('studio-warnings');
      try {
        const response = await studioFetch('/api/studio/health', {cache: 'no-store'});
        if (!response.ok) throw new Error();
        const data = await response.json();
        box.textContent = (data.warnings || []).join(' ');
        box.hidden = !(data.warnings && data.warnings.length);
      } catch (e) {
        box.textContent = 'Не удалось проверить состояние панели.';
        box.hidden = false;
      }
    }
    function currentPlaylistSettings() {
      return {
        url: document.getElementById('playlist-url').value,
        times: Array.from(document.querySelectorAll('#playlist-times input[type="time"]')).map(input => input.value),
        enabled: document.getElementById('playlist-enabled').checked,
        max_per_run: Number(document.getElementById('playlist-max-per-run').value)
      };
    }

    function addPlaylistTime(value = '') {
      const container = document.getElementById('playlist-times');
      const row = document.createElement('div');
      row.className = 'playlist-time-row';
      const input = document.createElement('input');
      input.type = 'time';
      input.required = true;
      input.value = value;
      input.setAttribute('aria-label', 'Время проверки');
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'btn btn-outline btn-sm';
      remove.textContent = 'Удалить';
      remove.onclick = () => {
        if (container.children.length === 1) { showSnackbar('Оставьте хотя бы одно время'); return; }
        row.remove();
      };
      row.append(input, remove);
      container.appendChild(row);
    }

    async function loadPlaylistSync(updateFields = true) {
      const status = document.getElementById('playlist-sync-status');
      try {
        const res = await studioFetch('/api/playlist-sync', {cache: 'no-store'});
        if (!res.ok) throw new Error('Ошибка загрузки состояния');
        const data = await res.json();
        if (updateFields) {
          document.getElementById('playlist-url').value = data.config.url || '';
          document.getElementById('playlist-times').textContent = '';
          (data.config.times && data.config.times.length ? data.config.times : ['03:00']).forEach(addPlaylistTime);
          document.getElementById('playlist-max-per-run').value = data.config.max_per_run == null ? 20 : data.config.max_per_run;
          document.getElementById('playlist-enabled').checked = !!data.config.enabled;
          savedPlaylistSettings = JSON.stringify(currentPlaylistSettings());
        }
        const lastRun = data.last_run ? new Date(data.last_run) : null;
        const lastRunText = lastRun && !isNaN(lastRun.getTime()) ? ' Последняя проверка: ' + lastRun.toLocaleString('ru-RU') + '.' : '';
        status.textContent = (data.running ? 'Выполняется. ' : '') + (data.message || 'Ожидание') + lastRunText;
        const history = document.getElementById('playlist-sync-history');
        history.textContent = '';
        if (!data.history || !data.history.length) {
          history.textContent = 'Загрузок и ошибок пока нет.';
        } else {
          data.history.forEach(entry => {
            const row = document.createElement('p');
            const date = new Date(entry.time);
            const time = isNaN(date.getTime()) ? entry.time : date.toLocaleString('ru-RU');
            row.textContent = time + ' — ' + (entry.kind === 'downloaded' ? 'Загружено: ' : 'Ошибка: ') +
              (entry.title || 'Проверка плейлиста') + (entry.message ? ' — ' + entry.message : '');
            history.appendChild(row);
          });
        }
      } catch (e) {
        status.textContent = 'Не удалось получить состояние автозагрузки';
      }
    }

    async function refreshPlaylistStatus() {
      const button = document.getElementById('playlist-sync-refresh');
      if (button) button.disabled = true;
      try {
        await loadPlaylistSync(false);
      } finally {
        if (button) button.disabled = false;
      }
    }

    async function loadDuplicates() {
      const list = document.getElementById('duplicates-list');
      list.textContent = 'Загрузка...';
      try {
        const res = await studioFetch('/api/playlist-sync/duplicates', {cache: 'no-store'});
        if (!res.ok) throw new Error();
        const pairs = await res.json();
        list.textContent = '';
        if (!pairs.length) { list.textContent = 'Нет пар для проверки.'; return; }
        pairs.forEach(pair => {
          const block = document.createElement('div');
          block.className = 'compare-pair';
          function option(letter, source, name, id) {
            return `<button type="button" ${id ? `data-src="/api/media/preview/${encodeURIComponent(id)}"` : 'disabled'}>
              <b>${letter}</b><span><small>${source}${id ? '' : ' · Запись недоступна'}</small>${escapeHtml(name)}</span><time></time></button>`;
          }
          block.innerHTML = `<div class="compare-options">
            ${option('A', 'В медиатеке', pair.existing_title, pair.existing_media_id)}
            ${option('B', 'Из плейлиста', pair.title, pair.downloaded_media_id)}
            </div>${pair.existing_media_id || pair.downloaded_media_id ? '<studio-player></studio-player>' : ''}`;
          const buttons = document.createElement('div');
          buttons.className = 'sync-actions';
          [['Оставить оба', 'both'], ['Удалить A', 'existing', pair.existing_title], ['Удалить B', 'downloaded', pair.title]].forEach(([label, choice, name]) => {
            const button = document.createElement('button');
            button.className = choice === 'both' ? 'btn btn-outline' : 'btn btn-outline-danger';
            button.type = 'button';
            button.textContent = label;
            button.onclick = () => resolveDuplicate(pair.id, choice, `${label} — «${name}»`);
            buttons.appendChild(button);
          });
          block.appendChild(buttons);
          list.appendChild(block);
        });
      } catch (e) { list.textContent = 'Не удалось загрузить список дубликатов.'; }
    }

    async function resolveDuplicate(id, choice, label) {
      if (choice !== 'both' && !confirm(label + '? Трек будет удалён без возможности восстановления.')) return;
      try {
        const res = await studioFetch('/api/playlist-sync/duplicates/resolve', {
          method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id, choice})
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || 'Не удалось сохранить выбор');
        showSnackbar('Выбор сохранён');
        await loadDuplicates();
      } catch (e) { showSnackbar(e.message || 'Ошибка сохранения'); }
    }

    async function savePlaylistSync(event) {
      event.preventDefault();
      const data = currentPlaylistSettings();
      try {
        const res = await studioFetch('/api/playlist-sync/config', {
          method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
        });
        const result = await res.json();
        if (!res.ok) throw new Error(result.error || 'Не удалось сохранить настройки');
        showSnackbar('Настройки сохранены');
        await loadPlaylistSync();
      } catch (e) { showSnackbar(e.message || 'Ошибка сохранения'); }
    }

    async function runPlaylistSync(full = false) {
      if (savedPlaylistSettings !== JSON.stringify(currentPlaylistSettings())) {
        showSnackbar('Сначала сохраните настройки плейлиста');
        return;
      }
      try {
        const res = await studioFetch('/api/playlist-sync/run', {method: 'POST',
          headers: {'Content-Type': 'application/json'}, body: JSON.stringify({full})});
        const result = await res.json();
        if (!res.ok) throw new Error(result.error || 'Не удалось запустить');
        showSnackbar('Проверка плейлиста запущена');
        await loadPlaylistSync();
      } catch (e) { showSnackbar(e.message || 'Ошибка запуска'); }
    }

    async function runOtherPlaylist(event) {
      event.preventDefault();
      const input = document.getElementById('playlist-once-url');
      try {
        const res = await studioFetch('/api/playlist-sync/run', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({url: input.value})
        });
        const result = await res.json();
        if (!res.ok) throw new Error(result.error || 'Не удалось запустить');
        showSnackbar('Разовая загрузка запущена');
        await loadPlaylistSync(false);
      } catch (e) { showSnackbar(e.message || 'Ошибка запуска'); }
    }

    function primaryArtist(value) {
      return String(value || '').split(/[,;]/, 1)[0].trim();
    }

    function albumTrackKey(song) {
      const normalize = value => String(value || '').trim().toLowerCase();
      return normalize(primaryArtist(song.artist)) + '\n' + normalize(song.title);
    }

    async function updateSiteAlbum(data) {
      try {
        const res = await window.fetch(document.body.dataset.site + '/api/status.php', { cache: 'no-store' });
        if (!res.ok) return;
        const status = await res.json();
        const song = (data.now_playing && data.now_playing.song) || {};
        const currentSong = (currentNowPlaying && currentNowPlaying.now_playing && currentNowPlaying.now_playing.song) || {};
        if (albumTrackKey(song) === albumTrackKey(currentSong) &&
            albumTrackKey(status) === albumTrackKey(song)) {
          document.getElementById('np-album-txt').textContent = status.album || '';
        }
      } catch (e) {
        console.warn('Site album unavailable:', e);
      }
    }

    let refreshingNow = false;
    let retryAlbumAt = 0;
    async function fetchNowPlaying() {
      if (refreshingNow) return;
      refreshingNow = true;
      try {
        const res = await studioFetch('/api/nowplaying/1?studio=1');
        if (!res.ok) return;
        const data = await res.json();
        const previousId = currentNowPlaying?.now_playing?.song?.id;
        currentNowPlaying = data;

        const np = data.now_playing || {};
        const song = np.song || {};
        if (previousId && song.id !== previousId) {
          if (document.querySelector('#tab-queue.active') && queueDragIdx === null) loadQueue();
          if (document.querySelector('#tab-history.active')) loadHistory();
        }
        const listeners = (data.listeners && data.listeners.current !== undefined) ? data.listeners.current : 0;
        updateTrackCount(data.track_count);
        const next = data.next_track;
        document.getElementById('np-next-txt').textContent = next
          ? (next.artist || stationName) + ' — ' + (next.title || 'Трек') : 'Ротация медиатеки';
        document.getElementById('top-listeners').textContent = 'Подключений: ' + listeners;
        document.getElementById('np-title-txt').textContent = song.title || 'Прямой Эфир';
        document.getElementById('np-artist-txt').textContent = primaryArtist(song.artist) || stationName;
        const albumKey = albumTrackKey(song);
        if (albumKey !== displayedAlbumTrack) {
          document.getElementById('np-album-txt').textContent = song.album || '';
          displayedAlbumTrack = albumKey;
          retryAlbumAt = 0;
        }
        if (document.querySelector('#tab-nowplaying.active') && Date.now() >= retryAlbumAt) {
          retryAlbumAt = Date.now() + 30000;
          updateSiteAlbum(data);
        }

        const coverEl = document.getElementById('np-cover-img');
        const artSrc = song.art || '/files/Cover.png';
        if (coverEl.getAttribute('src') !== artSrc) {
          coverEl.src = artSrc;
        }
        if (!song.art || artSrc.includes('default=1') || artSrc.includes('Cover.png') || (song.artist && song.artist.toLowerCase() === stationName.toLowerCase())) {
          coverEl.style.objectFit = 'contain';
          coverEl.style.background = '#000';
        } else {
          coverEl.style.objectFit = 'cover';
          coverEl.style.background = '#000';
        }

        syncProgress(np, previousId);
      } catch (e) {
        console.error('NP poll error:', e);
      } finally {
        refreshingNow = false;
      }
    }

    async function skipTrack() {
      try {
        const res = await studioFetch('/api/station/1/skip', { method: 'POST' });
        const data = await res.json();
        showSnackbar(data.message || data.error || (res.ok && data.success ? 'Трек пропущен' : 'Не удалось пропустить трек'));
        setTimeout(fetchNowPlaying, 800);
      } catch (e) {
        showSnackbar('Ошибка при пропуске трека');
      }
    }

    let isJingleDebounce = false;
    async function triggerJingle(id) {
      if (isJingleDebounce) {
        showSnackbar('Джингл уже запрошен');
        return;
      }
      isJingleDebounce = true;
      try {
        const res = await studioFetch('/api/jingles/play', { credentials: 'same-origin', method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(id ? {id} : {}) });
        const data = await res.json();
        if (data && data.success) {
          showSnackbar(data.message || 'Джингл выбран');
        } else {
          showSnackbar(data.message || data.error || 'Не удалось включить джингл');
        }
        setTimeout(fetchNowPlaying, 1000);
      } catch (e) {
        showSnackbar('Ошибка при запуске джингла');
      } finally {
        setTimeout(() => { isJingleDebounce = false; }, 3000);
      }
    }

    async function rescanLibrary() {
      try {
        showSnackbar('Сканирование медиатеки...');
        const res = await studioFetch('/api/station/1/rescan', { method: 'POST' });
        const data = await res.json();
        if (!res.ok || !data.success) throw new Error();
        showSnackbar('Треков в медиатеке: ' + data.count);
        fullLibrary = [];
        await loadLibrary();
      } catch (e) {
        showSnackbar('Ошибка сканирования');
      }
    }

    let currentQueueList = [];
    let queueDragIdx = null;

    async function loadQueue() {
      try {
        const res = await studioFetch('/api/station/1/queue');
        const list = await res.json();
        currentQueueList = list || [];
        const tbody = document.getElementById('queue-table-body');
        document.getElementById('queue-subtitle').textContent = 'Треков: ' + currentQueueList.length;

        if (!currentQueueList || currentQueueList.length === 0) {
          tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; color: var(--muted);">Очередь пуста</td></tr>';
          return;
        }

        let html = '';
        currentQueueList.forEach((item, idx) => {
          const art = item.art || '/files/Cover.png';
          const isDef = !item.art || art.includes('Cover.png') || art.includes('default=1');
          const src = item.source || 'Ротация медиатеки';
          const isReq = (src !== 'Ротация медиатеки');
          const isFirst = (idx === 0);
          const isLast = (idx === currentQueueList.length - 1);

          html += `<tr class="queue-row" data-index="${idx}" data-qid="${escapeHtml(item.id)}" draggable="true"
              ondragstart="queueDragStart(event, ${idx});"
              ondragover="queueDragOver(event, ${idx});"
              ondragleave="queueDragLeave(event, ${idx});"
              ondrop="queueDrop(event, ${idx});"
              ondragend="queueDragEnd(event);">
            <td style="text-align: center; white-space: nowrap;">
              <span class="drag-handle" title="Зажмите и перетащите для смены порядка">${studioIcon('drag_indicator')}</span>
              <div class="move-btn-group">
                <button type="button" class="move-btn" title="Переместить выше" ${isFirst ? 'disabled' : ''} onclick="queueMoveItem(${htmlJsArg(item.id)}, 'up');">${studioIcon('arrow_upward')}</button>
                <button type="button" class="move-btn" title="Переместить ниже" ${isLast ? 'disabled' : ''} onclick="queueMoveItem(${htmlJsArg(item.id)}, 'down');">${studioIcon('arrow_downward')}</button>
              </div>
              <span style="font-weight: 500; color: var(--muted); font-size: 12px;">${idx + 1}</span>
            </td>
            <td><img src="${escapeHtml(art)}" class="table-thumb" style="${isDef ? 'object-fit: contain; background: #000;' : 'object-fit: cover; background: #000;'}" alt="" onerror="if (this.src.indexOf('Cover.png') === -1) { this.src='/files/Cover.png'; this.style.objectFit='contain'; this.style.background='#000'; }"></td>
            <td style="font-weight: 500;">${escapeHtml(item.title || 'Трек')}</td>
            <td style="color: var(--accent);">${escapeHtml(primaryArtist(item.artist) || stationName)}</td>
            <td><span class="badge ${isReq ? 'badge-source-request' : 'badge-source'}">${escapeHtml(src)}</span></td>
            <td style="text-align: right; white-space: nowrap;">
              <button class="btn btn-flat btn-sm" style="color: var(--positive); margin-right: 4px;" onclick="queuePlayNow(${htmlJsArg(item.id)});">Сыграть</button>
              <button class="btn btn-flat btn-sm" style="color: var(--danger);" onclick="queueRemove(${htmlJsArg(item.id)});">Удалить</button>
            </td>
          </tr>`;
        });
        tbody.innerHTML = html;
      } catch (e) {
        document.getElementById('queue-table-body').innerHTML = '<tr><td colspan="6" style="color: var(--danger); text-align: center;">Ошибка загрузки очереди</td></tr>';
      }
    }

    async function queueMoveItem(id, direction) {
      try {
        const res = await studioFetch('/api/station/1/queue/move', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id: id, direction: direction })
        });
        const data = await res.json();
        if (data && data.success) {
          showSnackbar('Позиция в очереди изменена');
          loadQueue();
          fetchNowPlaying();
        } else {
          showSnackbar((data && data.message) || 'Не удалось переместить');
        }
      } catch (e) {
        showSnackbar('Ошибка перемещения трека');
      }
    }

    function queueDragStart(e, idx) {
      queueDragIdx = idx;
      e.dataTransfer.effectAllowed = 'move';
      e.dataTransfer.setData('text/plain', idx);
      const row = e.currentTarget;
      setTimeout(() => { row.classList.add('dragging'); }, 0);
    }

    function queueDragOver(e, idx) {
      e.preventDefault();
      if (queueDragIdx === null || queueDragIdx === idx) return;
      e.dataTransfer.dropEffect = 'move';
      const row = e.currentTarget;
      const rect = row.getBoundingClientRect();
      const midY = rect.top + rect.height / 2;
      if (e.clientY < midY) {
        row.classList.add('drag-over-top');
        row.classList.remove('drag-over-bottom');
      } else {
        row.classList.add('drag-over-bottom');
        row.classList.remove('drag-over-top');
      }
    }

    function queueDragLeave(e, idx) {
      const row = e.currentTarget;
      row.classList.remove('drag-over-top');
      row.classList.remove('drag-over-bottom');
    }

    async function queueDrop(e, targetIdx) {
      e.preventDefault();
      const row = e.currentTarget;
      const placeAfter = row.classList.contains('drag-over-bottom');
      row.classList.remove('drag-over-top');
      row.classList.remove('drag-over-bottom');

      if (queueDragIdx === null || queueDragIdx === targetIdx) return;

      const fromIdx = queueDragIdx;
      queueDragIdx = null;

      const itemToMove = currentQueueList[fromIdx];
      currentQueueList.splice(fromIdx, 1);
      let insertIdx = targetIdx;
      if (fromIdx < targetIdx && !placeAfter) insertIdx--;
      if (placeAfter && fromIdx > targetIdx) insertIdx++;
      if (insertIdx < 0) insertIdx = 0;
      if (insertIdx > currentQueueList.length) insertIdx = currentQueueList.length;

      currentQueueList.splice(insertIdx, 0, itemToMove);

      const orderIds = currentQueueList.map(it => it.id);
      try {
        const res = await studioFetch('/api/station/1/queue/reorder', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ order: orderIds })
        });
        const data = await res.json();
        showSnackbar(data.message || (data.success ? 'Порядок очереди сохранён' : 'Не удалось изменить порядок'));
        loadQueue();
        fetchNowPlaying();
      } catch (err) {
        showSnackbar('Ошибка сохранения порядка');
        loadQueue();
      }
    }

    function queueDragEnd(e) {
      queueDragIdx = null;
      document.querySelectorAll('.queue-row').forEach(r => {
        r.classList.remove('dragging', 'drag-over-top', 'drag-over-bottom');
      });
    }

    async function queuePlayNow(id) {
      try {
        const res = await studioFetch('/api/station/1/queue/play_now/' + id, { method: 'POST' });
        const data = await res.json();
        showSnackbar(data.message || data.error || (res.ok && data.success ? 'Трек выбран' : 'Не удалось включить трек'));
        setTimeout(loadQueue, 500);
        setTimeout(fetchNowPlaying, 800);
      } catch (e) {
        showSnackbar('Ошибка воспроизведения');
      }
    }

    async function queueRemove(id) {
      try {
        const res = await studioFetch('/api/station/1/queue/remove/' + id, { method: 'POST' });
        const data = await res.json();
        showSnackbar(data.message || (data.success ? 'Удалено из очереди' : 'Не удалось удалить трек'));
        loadQueue();
      } catch (e) {
        showSnackbar('Ошибка удаления');
      }
    }

    async function clearQueue() {
      if (!confirm('Заменить очередь новой подборкой? Ожидающие заказы будут отменены.')) return;
      try {
        const res = await studioFetch('/api/station/1/queue/clear', { method: 'POST' });
        const data = await res.json();
        showSnackbar(data.message || (data.success ? 'Очередь пересоздана' : 'Не удалось пересоздать очередь'));
        loadQueue();
        fetchNowPlaying();
      } catch (e) {
        showSnackbar('Не удалось пересоздать очередь');
      }
    }

    async function saveJingleConfig(event) {
      event.preventDefault();
      const enabled = document.getElementById('jingle-enabled').checked;
      const interval = document.getElementById('jingle-interval').valueAsNumber;
      try {
        const res = await studioFetch('/api/jingles/config', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({enabled, interval})
        });
        const result = await res.json();
        showSnackbar(res.ok && result.success ? 'Настройки сохранены' : result.error || 'Ошибка сохранения');
      } catch (e) { showSnackbar('Не удалось сохранить настройки'); }
    }

    async function loadJingles() {
      try {
        const res = await studioFetch('/api/jingles');
        const data = await res.json();
        document.getElementById('jingle-enabled').checked = data.config.enabled;
        document.getElementById('jingle-interval').value = data.config.interval;
        const jingles = data.jingles || [];
        const tbody = document.getElementById('jingles-table-body');

        if (jingles.length === 0) {
          tbody.innerHTML = '<tr><td colspan="3" style="text-align: center; color: var(--muted);">Нет джинглов</td></tr>';
          return;
        }

        let html = '';
        jingles.forEach(j => {
          html += `<tr>
            <td style="font-weight: 500;">${escapeHtml(j.filename || j.title)}</td>
            <td style="color: var(--muted);">${escapeHtml(j.size_mb || 0)} МБ</td>
            <td style="text-align: right; white-space: nowrap;">
              <button class="btn btn-outline row-actions-trigger" type="button" aria-label="Действия с джинглом" aria-haspopup="menu" aria-expanded="false" onclick="openRowActions(event, 'jingle', ${htmlJsArg(j.id)});">${studioIcon('more_horiz')}</button>
            </td>
          </tr>`;
        });
        tbody.innerHTML = html;
      } catch (e) {
        document.getElementById('jingles-table-body').innerHTML = '<tr><td colspan="3" style="color: var(--danger); text-align: center;">Ошибка загрузки джинглов</td></tr>';
      }
    }

    async function deleteJingle(id) {
      if (!confirm('Удалить этот джингл из папки станции?')) return;
      try {
        const res = await studioFetch('/api/jingles/delete/' + id, { method: 'POST' });
        const data = await res.json();
        if (res.ok && data.success) {
          showSnackbar('Джингл удалён');
          loadJingles();
        } else {
          showSnackbar(data.message || 'Не удалось удалить джингл');
        }
      } catch (e) {
        showSnackbar('Ошибка при удалении');
      }
    }

    async function uploadJingle(e) {
      e.preventDefault();
      const input = document.getElementById('jingle-file-input');
      if (!input.files || input.files.length === 0) return;

      const file = input.files[0];
      const fd = new FormData();
      fd.append('file', file);

      try {
        showSnackbar('Загрузка джингла ' + file.name + '...');
        const res = await studioFetch('/api/jingles/upload', { method: 'POST', body: fd });
        const data = await res.json();
        if (data.success) {
          showSnackbar('Джингл загружен');
          input.value = '';
          loadJingles();
        } else {
          showSnackbar('Ошибка: ' + (data.message || 'не удалось сохранить'));
        }
      } catch (e) {
        showSnackbar('Ошибка при загрузке');
      }
    }

    let libraryCurrentPage = 1;
    let libraryPageSize = 25;
    let currentFilteredLibrary = [];

    function uploadTrackClick() {
      const input = document.getElementById('library-upload-input');
      if (input) input.click();
    }

    async function uploadTrackFiles(input) {
      if (!input || !input.files || !input.files.length) return;
      const fd = new FormData();
      for (let i = 0; i < input.files.length; i++) {
        fd.append('file', input.files[i]);
      }
      showSnackbar('Загрузка файлов...');
      try {
        const res = await studioFetch('/api/station/1/library/upload', { method: 'POST', body: fd });
        const data = await res.json();
        showSnackbar(data.message || (data.success ? 'Загружено' : 'Ошибка загрузки'));
        if (data.success) {
          fullLibrary = [];
          await loadLibrary();
        }
      } catch (e) {
        showSnackbar('Ошибка загрузки файла');
      }
      input.value = '';
    }

    async function deleteTrack(id) {
      if (!id) return;
      if (!confirm('Удалить трек из фонотеки? Файл будет стёрт с диска.')) return;
      try {
        const res = await studioFetch('/api/station/1/library/delete/' + encodeURIComponent(id), { method: 'POST' });
        const data = await res.json();
        showSnackbar(data.message || (data.success ? 'Трек удалён' : 'Не удалось удалить'));
        if (data.success) {
          fullLibrary = [];
          await loadLibrary();
        }
      } catch (e) {
        showSnackbar('Ошибка удаления');
      }
    }

    function updateTrackCount(count) {
      const badge = document.getElementById('top-tracks');
      badge.textContent = 'Песен: ' + (Number.isInteger(count) ? count : '—');
    }

    let editingMetadataId = null;
    let trimLoader;
    async function openTrimEditor(id) {
      if (!trimLoader) {
        trimLoader = new Promise((resolve, reject) => {
          const script = document.createElement('script');
          script.src = '/studio/trim.js?v=' + document.body.dataset.revision;
          script.onload = resolve;
          script.onerror = reject;
          document.head.appendChild(script);
        });
      }
      try { await trimLoader; }
      catch {
        trimLoader = null;
        showSnackbar('Не удалось загрузить редактор. Обновите страницу.');
        return;
      }
      showTrimEditor(id);
    }
    function openMetadataEditor(id) {
      const track = fullLibrary.find(item => String(item.request_id || item.id) === String(id));
      if (!track) { showSnackbar('Трек не найден'); return; }
      editingMetadataId = id;
      document.getElementById('metadata-track-title').value = track.title || '';
      document.getElementById('metadata-artist').value = track.artist || '';
      document.getElementById('metadata-album').value = track.album || '';
      document.getElementById('metadata-year').value = track.year || '';
      document.getElementById('metadata-error').textContent = '';
      document.getElementById('metadata-dialog').showModal();
    }

    async function saveMetadata(event) {
      event.preventDefault();
      const button = document.getElementById('metadata-save');
      const error = document.getElementById('metadata-error');
      const data = {
        title: document.getElementById('metadata-track-title').value.trim(),
        artist: document.getElementById('metadata-artist').value.trim(),
        album: document.getElementById('metadata-album').value.trim(),
        year: document.getElementById('metadata-year').value.trim()
      };
      button.disabled = true;
      error.textContent = '';
      try {
        const response = await studioFetch('/api/media/edit/' + encodeURIComponent(editingMetadataId), {
          method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
        });
        const result = await response.json();
        if (!response.ok || !result.success) throw new Error(result.error || 'Не удалось сохранить метаданные');
        const track = fullLibrary.find(item => String(item.request_id || item.id) === String(editingMetadataId));
        if (track) Object.assign(track, data);
        filterLibrary();
        document.getElementById('metadata-dialog').close();
        showSnackbar('Метаданные сохранены');
      } catch (e) { error.textContent = e.message || 'Не удалось сохранить метаданные'; }
      finally { button.disabled = false; }
    }

    async function loadLibrary() {
      try {
        if (fullLibrary.length === 0) {
          const res = await studioFetch('/api/station/1/requests');
          fullLibrary = await res.json();
        }
        document.getElementById('top-tracks').textContent = 'Песен: ' + fullLibrary.length;
        filterLibrary();
      } catch (e) {
        document.getElementById('library-table-body').innerHTML = '<tr><td colspan="6" style="color: var(--danger); text-align: center;">Ошибка загрузки фонотеки</td></tr>';
      }
    }

    function filterLibrary() {
      const q = document.getElementById('library-search-input').value.toLowerCase().trim();
      if (!q) {
        currentFilteredLibrary = fullLibrary || [];
      } else {
        currentFilteredLibrary = (fullLibrary || []).filter(item => {
          const t = (item.title || '').toLowerCase();
          const a = (item.artist || '').toLowerCase();
          const alb = (item.album || '').toLowerCase();
          return t.includes(q) || a.includes(q) || alb.includes(q);
        });
      }
      renderLibraryPage(1);
    }

    function renderLibraryPage(page = 1) {
      const tbody = document.getElementById('library-table-body');
      const paginBox = document.getElementById('library-pagination');
      const pageInfo = document.getElementById('library-page-info');
      const pageControls = document.getElementById('library-page-controls');

      const totalItems = currentFilteredLibrary.length;
      document.getElementById('library-count-subtitle').textContent = 'Всего композиций: ' + fullLibrary.length + (totalItems !== fullLibrary.length ? ' (найдено: ' + totalItems + ')' : '');

      if (!currentFilteredLibrary || totalItems === 0) {
        tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; color: var(--muted);">Песни не найдены</td></tr>';
        if (paginBox) paginBox.style.display = 'none';
        return;
      }

      const totalPages = Math.ceil(totalItems / libraryPageSize) || 1;
      libraryCurrentPage = Math.max(1, Math.min(page, totalPages));

      const startIdx = (libraryCurrentPage - 1) * libraryPageSize;
      const endIdx = Math.min(startIdx + libraryPageSize, totalItems);
      const slice = currentFilteredLibrary.slice(startIdx, endIdx);

      let html = '';
      slice.forEach(item => {
        const art = item.art || '/files/Cover.png';
        const isDef = !item.art || art.includes('Cover.png') || art.includes('default=1');
        html += `<tr>
          <td><img src="${escapeHtml(art)}" class="table-thumb" style="${isDef ? 'object-fit: contain; background: #000;' : 'object-fit: cover; background: #000;'}" alt="" onerror="if (this.src.indexOf('Cover.png') === -1) { this.src='/files/Cover.png'; this.style.objectFit='contain'; this.style.background='#000'; }"></td>
          <td style="font-weight: 500;">${escapeHtml(item.title || 'Трек')}</td>
          <td style="color: var(--accent);">${escapeHtml(primaryArtist(item.artist) || stationName)}</td>
          <td style="color: var(--muted);">${escapeHtml(item.album || '')}</td>
          <td style="color: var(--muted);">${formatTime(item.duration)}</td>
          <td style="text-align: right; white-space: nowrap;">
            <button class="btn btn-outline row-actions-trigger" type="button" aria-label="Действия с треком" aria-haspopup="menu" aria-expanded="false" onclick="openRowActions(event, 'track', ${htmlJsArg(item.request_id || item.id)});">${studioIcon('more_horiz')}</button>
          </td>
        </tr>`;
      });
      tbody.innerHTML = html;

      if (paginBox) paginBox.style.display = 'flex';
      if (pageInfo) {
        pageInfo.textContent = `Показано ${startIdx + 1}–${endIdx} из ${totalItems} (Стр. ${libraryCurrentPage} из ${totalPages})`;
      }

      if (pageControls) {
        let btnsHtml = '';

        btnsHtml += `<button type="button" class="page-btn" ${libraryCurrentPage === 1 ? 'disabled' : ''} onclick="goToLibraryPage(1);" title="Первая страница">${studioIcon('first_page')}</button>`;
        btnsHtml += `<button type="button" class="page-btn" ${libraryCurrentPage === 1 ? 'disabled' : ''} onclick="goToLibraryPage(${libraryCurrentPage - 1});" title="Предыдущая страница">${studioIcon('chevron_left')}</button>`;

        const maxButtons = 5;
        let startPage = Math.max(1, libraryCurrentPage - Math.floor(maxButtons / 2));
        let endPage = Math.min(totalPages, startPage + maxButtons - 1);
        if (endPage - startPage + 1 < maxButtons) {
          startPage = Math.max(1, endPage - maxButtons + 1);
        }

        if (startPage > 1) {
          btnsHtml += `<button type="button" class="page-btn" onclick="goToLibraryPage(1);">1</button>`;
          if (startPage > 2) {
            btnsHtml += `<span class="page-ellipsis">...</span>`;
          }
        }

        for (let p = startPage; p <= endPage; p++) {
          btnsHtml += `<button type="button" class="page-btn ${p === libraryCurrentPage ? 'active' : ''}" onclick="goToLibraryPage(${p});">${p}</button>`;
        }

        if (endPage < totalPages) {
          if (endPage < totalPages - 1) {
            btnsHtml += `<span class="page-ellipsis">...</span>`;
          }
          btnsHtml += `<button type="button" class="page-btn" onclick="goToLibraryPage(${totalPages});">${totalPages}</button>`;
        }

        btnsHtml += `<button type="button" class="page-btn" ${libraryCurrentPage === totalPages ? 'disabled' : ''} onclick="goToLibraryPage(${libraryCurrentPage + 1});" title="Следующая страница">${studioIcon('chevron_right')}</button>`;
        btnsHtml += `<button type="button" class="page-btn" ${libraryCurrentPage === totalPages ? 'disabled' : ''} onclick="goToLibraryPage(${totalPages});" title="Последняя страница">${studioIcon('last_page')}</button>`;

        pageControls.innerHTML = btnsHtml;
      }
    }

    function goToLibraryPage(page) {
      renderLibraryPage(page);
      const card = document.querySelector('#tab-library .md-card');
      if (card) {
        card.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }

    function changeLibraryPageSize(val) {
      libraryPageSize = parseInt(val, 10) || 25;
      renderLibraryPage(1);
    }

    async function orderTrack(reqId) {
      try {
        const res = await studioFetch('/api/station/1/request/' + reqId, { method: 'POST' });
        const data = await res.json();
        showSnackbar(data.message || data.error || (res.ok && data.success ? 'Трек добавлен в очередь' : 'Не удалось добавить трек'));
        if (data.success) fetchNowPlaying();
      } catch (e) {
        showSnackbar('Ошибка при заказе трека');
      }
    }

    let ipStatsRequest = 0;
    async function loadIpStats(quiet = false) {
      if (!quiet) updateStationSummary();
      const tbody = document.getElementById('ipstats-table-body');
      const requestId = ++ipStatsRequest;
      const days = document.getElementById('ipstats-period').value;
      if (!quiet) tbody.innerHTML = '<tr><td colspan="9" style="text-align:center;color: var(--muted);">Загрузка...</td></tr>';
      try {
        const res = await studioFetch('/api/station/1/ip_stats?days=' + encodeURIComponent(days), {cache: 'no-store'});
        const data = await res.json();
        if (requestId !== ipStatsRequest) return;
        if (!res.ok || data.error) throw new Error(data.error || 'Ошибка загрузки');

        const note = document.getElementById('ipstats-note');
        const missing = data.unattributed_connections || 0;
        note.hidden = !missing;
        note.textContent = missing ? `Без IP: ${missing}. Эти подключения учтены только в итогах.` : '';
        const cardOnline = document.getElementById('stat-card-online');
        const cardUnique = document.getElementById('stat-card-unique');
        const cardConnections = document.getElementById('stat-card-connections');
        const cardTraffic = document.getElementById('stat-card-traffic');
        const cardHours = document.getElementById('stat-card-hours');
        if (cardOnline) cardOnline.textContent = data.online_count || 0;
        if (cardUnique) cardUnique.textContent = data.total_unique || 0;
        if (cardConnections) cardConnections.textContent = data.total_connections || 0;
        if (cardTraffic) cardTraffic.textContent = data.total_traffic_str || '0 МБ';
        if (cardHours) cardHours.textContent = data.total_hours_str || '0ч 0м';

        if (!data.items || data.items.length === 0) {
          if (!quiet) tbody.innerHTML = '<tr><td colspan="9" style="text-align:center;color: var(--muted);">Нет данных о подключениях</td></tr>';
          return;
        }
        let html = '';
        data.items.forEach(ip => {
          const statusBadge = ip.is_online
            ? '<span class="listener-status listener-online">Подключён</span>'
            : '<span class="listener-status listener-offline">Офлайн</span>';

          const actionBtn = (ip.is_online && ip.client_id)
            ? `<button class="btn btn-flat btn-sm" style="color: var(--danger);padding:2px 8px;font-size:12px;" onclick="kickListener(${htmlJsArg(ip.client_id)}, ${htmlJsArg(ip.ip)})">Отключить</button>`
            : (ip.is_online && ip.active_sessions > 1 ? '<span title="Несколько подключений с одного IP">Несколько сессий</span>' : '<span style="color: var(--muted);">—</span>');

          const rawUa = escapeHtml(ip.raw_user_agent || '');

          html += `<tr>
            <td data-label="IP" style="font-family:monospace;font-size:13px;font-weight:600;color: var(--text);">${escapeHtml(ip.ip)}</td>
            <td data-label="Локация" style="font-size:13px;color: var(--text);">${escapeHtml(ip.location)}</td>
            <td data-label="Плеер" style="font-size:13px;color:var(--accent);" title="${rawUa}">${escapeHtml(ip.user_agent)}</td>
            <td data-label="Подключений" style="text-align:center;font-size:13px;color: var(--muted);">${escapeHtml(ip.connections)}</td>
            <td data-label="Трафик" style="text-align:center;font-size:13px;font-weight:600;color: var(--positive);">${escapeHtml(ip.traffic_str)}</td>
            <td data-label="Время" style="text-align:center;font-size:13px;color: var(--muted);">${escapeHtml(ip.duration_str)}</td>
            <td data-label="Последний сеанс" style="color: var(--muted);font-size:12px;">${escapeHtml(ip.last_seen)}</td>
            <td data-label="Статус" style="text-align:center;">${statusBadge}</td>
            <td data-label="" style="text-align:center;">${actionBtn}</td>
          </tr>`;
        });
        tbody.innerHTML = html;
      } catch (e) {
        if (requestId !== ipStatsRequest) return;
        ['stat-card-online', 'stat-card-unique', 'stat-card-connections', 'stat-card-traffic', 'stat-card-hours'].forEach(id => {
          document.getElementById(id).textContent = '—';
        });
        tbody.innerHTML = '<tr><td colspan="9" style="color: var(--danger);text-align:center;">Ошибка загрузки</td></tr>';
      }
    }

    async function kickListener(clientId, ip) {
      if (!confirm('Отключить слушателя ' + ip + ' от прямого эфира?')) return;
      try {
        const res = await studioFetch('/api/station/1/listener/kick/' + clientId, { method: 'POST' });
        const data = await res.json();
        if (data.success) {
          showSnackbar('Слушатель ' + ip + ' отключен');
          setTimeout(loadIpStats, 600);
        } else {
          showSnackbar(data.message || 'Не удалось отключить слушателя');
        }
      } catch (e) {
        showSnackbar('Ошибка при отключении слушателя');
      }
    }

    async function loadHistory() {
      try {
        const res = await studioFetch('/api/station/1/history');
        const list = await res.json();
        const tbody = document.getElementById('history-table-body');

        if (!list || list.length === 0) {
          tbody.innerHTML = '<tr><td colspan="4" style="text-align: center; color: var(--muted);">История эфира пуста</td></tr>';
          return;
        }

        let html = '';
        list.slice(0, 30).forEach(item => {
          const song = item.song || {};
          const art = song.art || '/files/Cover.png';
          const isDef = !song.art || art.includes('Cover.png') || art.includes('default=1');
          const playedAt = item.played_at ? new Date(item.played_at * 1000).toLocaleTimeString() : 'Недавно';
          html += `<tr>
            <td><img src="${escapeHtml(art)}" class="table-thumb" style="${isDef ? 'object-fit: contain; background: #000;' : 'object-fit: cover; background: #000;'}" alt="" onerror="if (this.src.indexOf('Cover.png') === -1) { this.src='/files/Cover.png'; this.style.objectFit='contain'; this.style.background='#000'; }"></td>
            <td style="font-weight: 500;">${escapeHtml(song.title || song.text || 'Трек')}</td>
            <td style="color: var(--accent);">${escapeHtml(primaryArtist(song.artist) || stationName)}</td>
            <td style="color: var(--muted);">${escapeHtml(playedAt)}</td>
          </tr>`;
        });
        tbody.innerHTML = html;
      } catch (e) {
        document.getElementById('history-table-body').innerHTML = '<tr><td colspan="4" style="color: var(--danger); text-align: center;">Ошибка загрузки истории</td></tr>';
      }
    }


    async function restartBroadcast(button) {
      if (!confirm('Перезапустить эфир? Поток ненадолго прервётся.')) return;
      button.disabled = true;
      try {
        const res = await studioFetch('/api/services/restart', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({service: 'faerofm-engine'})
        });
        const data = await res.json();
        showSnackbar(res.ok && data.success ? 'Перезапуск эфира…' : 'Не удалось перезапустить эфир');
      } catch (e) {
        showSnackbar('Не удалось перезапустить эфир');
      } finally {
        setTimeout(() => { button.disabled = false; updateStudioHealth(); }, 5000);
      }
    }

    restoreTab();
    fetchNowPlaying();
    updateStudioHealth();
    pollWhenActive(fetchNowPlaying, 2500);
    function pollWhenActive(task, delay) {
      setInterval(() => { if (!document.hidden && !sessionDialog.open) task(); }, delay);
    }
    pollWhenActive(updateStudioHealth, 30000);
    pollWhenActive(() => {
      if (document.querySelector('#tab-ipstats.active')) updateStationSummary();
    }, 5000);
    pollWhenActive(() => {
      if (document.querySelector('#tab-podcasts.active')) loadPodcasts(true);
    }, 5000);
    pollWhenActive(() => {
      if (document.querySelector('#tab-ipstats.active')) loadIpStats(true);
    }, 15000);
    pollWhenActive(() => {
      const panel = document.getElementById('tab-downloads');
      if (panel && panel.classList.contains('active')) loadPlaylistSync(false);
    }, 10000);

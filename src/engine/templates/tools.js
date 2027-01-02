const studioTools = (() => {
  const el = id => document.getElementById(id);
  const node = (tag, text) => {
    const child = document.createElement(tag);
    child.textContent = text;
    return child;
  };
  const json = value => ({
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(value)
  });

  const audio = el('mix-audio');
  const first = el('mix-first'), second = el('mix-second'), mixMessage = el('mix-message');
  let version = 0;
  function resetMix() {
    version++;
    audio.pause();
    if (audio.src) URL.revokeObjectURL(audio.src);
    audio.removeAttribute('src');
    audio.hidden = true;
    mixMessage.textContent = '';
  }
  async function transition() {
    resetMix();
    el('mix-build').disabled = true;
    try {
      const tracks = await podcastRequest('/api/station/1/requests');
      for (const select of [first, second]) {
        const selected = select.value;
        const options = document.createDocumentFragment();
        for (const t of tracks) options.append(new Option(t.text || t.title, t.request_id));
        select.replaceChildren(options);
        if (tracks.some(t => t.request_id === selected)) select.value = selected;
      }
      if (tracks.length < 2) {
        mixMessage.textContent = 'Добавьте в фонотеку хотя бы два трека.';
        return;
      }
      if (first.value === second.value) second.selectedIndex = first.selectedIndex === 0 ? 1 : 0;
      el('mix-build').disabled = false;
    } catch (e) { mixMessage.textContent = e.message; }
  }
  el('mix-swap').onclick = () => {
    [first.value, second.value] = [second.value, first.value];
    resetMix();
  };
  el('mix-form').oninput = resetMix;
  el('mix-form').onsubmit = async event => {
    event.preventDefault();
    resetMix();
    const token = version;
    el('mix-build').disabled = true;
    mixMessage.textContent = 'Собираем фрагмент…';
    try {
      const value = el('mix-seconds').value;
      const response = await studioFetch('/api/studio/transition', json({
        first: first.value, second: second.value, seconds: value ? Number(value) : null
      }));
      if (!response.ok) throw new Error((await response.json()).error || 'Не удалось собрать переход.');
      const blob = await response.blob();
      if (token !== version) return;
      audio.src = URL.createObjectURL(blob);
      audio.hidden = false;
      mixMessage.textContent = `Перекрытие: ${response.headers.get('X-Overlap')} с`;
    } catch (e) {
      if (token === version) mixMessage.textContent = e.message;
    } finally { el('mix-build').disabled = false; }
  };

  let selected = new Date(), episodes = [], calendarRequest = 0;
  const episode = el('calendar-episode'), clock = el('calendar-time'), message = el('calendar-message');
  const stamp = date => date.toDateString();
  const localTime = date => date.toTimeString().slice(0, 5);
  const scheduledAt = row => new Date(1000 * (row.scheduled_at || row.played_at));
  function chooseDay(day) {
    selected = day;
    message.textContent = '';
    drawCalendar();
  }
  function changeMonth(step) {
    chooseDay(new Date(selected.getFullYear(), selected.getMonth() + step, 1));
  }
  el('month-prev').onclick = () => changeMonth(-1);
  el('month-next').onclick = () => changeMonth(1);
  el('month-today').onclick = () => chooseDay(new Date());
  el('calendar-zone').textContent = `Время устройства: ${Intl.DateTimeFormat().resolvedOptions().timeZone}. Цифра под датой — число выпусков.`;
  function drawCalendar() {
    const events = episodes.filter(row => row.scheduled_at || row.played_at)
      .sort((a, b) => scheduledAt(a) - scheduledAt(b));
    const date = new Date(selected.getFullYear(), selected.getMonth(), 1);
    const days = el('month-days');
    el('month-name').textContent = date.toLocaleDateString('ru-RU', {month:'long', year:'numeric'});
    days.replaceChildren(...['Пн','Вт','Ср','Чт','Пт','Сб','Вс'].map(d => node('span', d)));
    while (date.getMonth() === selected.getMonth()) {
      const day = new Date(date);
      const button = node('button', day.getDate());
      const count = events.filter(row => stamp(scheduledAt(row)) === stamp(day)).length;
      if (count) button.append(node('small', count));
      if (day.getDate() === 1) button.style.gridColumnStart = (day.getDay() + 6) % 7 + 1;
      button.setAttribute('aria-pressed', String(stamp(day) === stamp(selected)));
      if (stamp(day) === stamp(new Date())) button.setAttribute('aria-current', 'date');
      button.onclick = () => chooseDay(day);
      days.append(button);
      date.setDate(date.getDate() + 1);
    }
    el('day-name').textContent = selected.toLocaleDateString('ru-RU', {dateStyle:'full'});
    const agenda = el('day-events');
    agenda.replaceChildren();
    const labels = {scheduled:'Запланирован', played:'В эфире ранее', missed:'Пропущен',
      queued:'В очереди', dispatching:'Передаётся', uncertain:'Нужно проверить'};
    for (const row of events.filter(row => stamp(scheduledAt(row)) === stamp(selected))) {
      const entry = document.createElement('div');
      entry.className = 'day-event';
      const start = scheduledAt(row);
      const end = new Date(+start + row.duration * 1000);
      const nextDay = stamp(start) !== stamp(end) ? ' · ' + end.toLocaleDateString('ru-RU') : '';
      entry.append(node('span', `${localTime(start)} – ${localTime(end)}${nextDay}`),
        node('strong', row.title), node('span', row.live ? 'В эфире' : labels[row.status]));
      if (row.status === 'scheduled') {
        const move = node('button', 'Перенести'), cancel = node('button', 'Отменить эфир');
        move.className = cancel.className = 'btn btn-outline';
        move.onclick = () => {
          episode.value = row.id;
          clock.value = localTime(start);
          message.textContent = 'Выберите день и время, затем сохраните перенос.';
          episode.onchange();
        };
        cancel.onclick = () => {
          if (confirm(`Отменить эфир «${row.title}»?`)) saveSlot('cancel', {id:row.id});
        };
        entry.append(move, cancel);
      }
      agenda.append(entry);
    }
    if (!agenda.children.length) agenda.append(node('p', 'На этот день выпусков нет.'));
    const id = episode.value;
    const available = episodes.filter(row => !row.live && ['scheduled','draft','played','missed'].includes(row.status));
    episode.replaceChildren(new Option(available.length ? 'Выберите выпуск' : 'Добавьте выпуск в «Подкастах»', ''),
      ...available.map(row => new Option(row.title + (row.status === 'scheduled'
        ? ` · ${scheduledAt(row).toLocaleString('ru-RU')}` : ''), row.id)));
    if (available.some(row => row.id === id)) episode.value = id;
    episode.onchange();
  }
  episode.onchange = () => {
    el('calendar-submit').textContent = episodes.some(row => row.id === episode.value && row.status === 'scheduled')
      ? 'Сохранить перенос' : 'Запланировать';
  };
  async function calendar(background = false) {
    const key = ++calendarRequest;
    try {
      const {items} = await podcastRequest('/api/podcasts');
      if (key !== calendarRequest || (background && JSON.stringify(items) === JSON.stringify(episodes))) return;
      episodes = items;
      drawCalendar();
    } catch (e) { message.textContent = e.message; }
  }
  async function saveSlot(action, data) {
    el('calendar-submit').disabled = true;
    try {
      await podcastRequest('/api/podcasts/' + action, json(data));
      message.textContent = action === 'cancel' ? 'Эфир отменён.' : 'Расписание сохранено.';
      episode.value = '';
      await calendar();
    } catch (e) { message.textContent = e.message; }
    finally { el('calendar-submit').disabled = false; }
  }
  el('calendar-form').onsubmit = event => {
    event.preventDefault();
    const at = new Date(selected);
    at.setHours(...clock.value.split(':').map(Number), 0, 0);
    if (localTime(at) !== clock.value) {
      message.textContent = 'Такого времени нет из-за перевода часов.';
      return;
    }
    saveSlot('schedule', {id:episode.value, scheduled_at:at.getTime()/1000});
  };

  const samples = [];
  let updating = false;
  function plot(key) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const line = document.createElementNS(svg.namespaceURI, 'polyline');
    const peak = Math.max(1, ...samples.map(s => s[key]));
    svg.setAttribute('viewBox', '0 0 300 40');
    svg.setAttribute('preserveAspectRatio', 'none');
    line.setAttribute('points', samples.map(s => `${300-(Date.now()-s.time)/1000},${38-36*s[key]/peak}`).join(' '));
    line.setAttribute('stroke', 'var(--accent)');
    line.setAttribute('stroke-width', '2');
    line.setAttribute('fill', 'none');
    svg.append(line);
    return svg;
  }
  async function diagnostics() {
    if (updating) return;
    updating = true;
    const target = el('diag-values');
    try {
      const [d, {services}] = await Promise.all(['/api/studio/diagnostics','/api/services/status']
        .map(url => podcastRequest(url, {cache:'no-store'})));
      samples.push({...d, time:Date.now()});
      while (samples[0].time < Date.now() - 300000) samples.shift();
      const gib = n => n == null ? '—' : `${(n/2**30).toFixed(2)} ГиБ`;
      const state = ok => ok ? 'Работает' : 'Нет связи';
      const cards = [
        ['Эфир', d.online ? 'В сети' : 'Вне сети', null, d.online],
        ['Liquidsoap', state(services['faerofm-engine']), null, services['faerofm-engine']],
        ['Icecast', state(services.icecast2), null, services.icecast2],
        ['Studio · время работы', `${Math.floor(d.uptime/3600)} ч ${Math.floor(d.uptime/60)%60} мин`],
        ['CPU', d.cpu == null ? '—' : `${d.cpu}%`, 'cpu'],
        ['Память / лимит', `${gib(d.memory)} / ${gib(d.limit)}`, 'memory'],
        ['Слушатели', d.listeners, 'listeners'],
        ['В очереди', d.queue, 'queue'],
        ['Треков', d.tracks], ['Свободно · музыка', gib(d.music_free)],
        ['Свободно · данные', gib(d.data_free)], ['Остановки из-за нехватки памяти', d.oom ?? '—']
      ];
      target.replaceChildren(...cards.map(([label,value,key,ok]) => {
        const card = node('article', label);
        card.append(node('strong', value));
        if (ok != null) card.dataset.ok = ok;
        if (key && samples.length > 1) card.append(plot(key));
        return card;
      }));
      el('diag-time').textContent = 'Обновлено в ' + new Date().toLocaleTimeString('ru-RU');
    } catch { el('diag-time').textContent = 'Нет связи. Данные устарели.'; }
    finally { updating = false; }
  }
  return {calendar, transition, diagnostics};
})();

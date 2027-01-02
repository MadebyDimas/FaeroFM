// Keep the listener table usable even if a station service is unavailable.
const updateStationSummary = (() => {
  const byId = id => document.getElementById(id);
  const number = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 1});
  const bytes = value => {
    if (value == null) return '—';
    return value < 2**30 ? `${Math.round(value / 2**20)} МиБ` : `${number.format(value / 2**30)} ГиБ`;
  };
  const status = ok => ok ? 'Работает' : 'Нет связи';
  const state = byId('station-state');
  const metrics = byId('station-metrics');
  const updated = byId('station-updated');
  let busy = false;

  function row(label, value, ok) {
    const pair = document.createElement('div');
    const term = document.createElement('dt');
    const description = document.createElement('dd');
    term.textContent = label;
    description.textContent = value;
    if (ok === false) description.className = 'station-error';
    pair.append(term, description);
    return pair;
  }

  return async function update() {
    if (busy) return;
    busy = true;
    try {
      const [data, {services}] = await Promise.all(
        ['/api/studio/diagnostics', '/api/services/status'].map(url => podcastRequest(url, {cache:'no-store'}))
      );
      const engine = services['faerofm-engine'];
      const healthy = data.online && engine && services.icecast2;
      state.textContent = !data.online ? 'Нет эфира' : healthy ? 'Эфир в сети' : 'Сбой службы';
      state.dataset.ok = healthy;
      byId('station-cpu').textContent = 'CPU ' + (data.cpu == null ? '—' : number.format(data.cpu) + '%');
      byId('station-memory').textContent = 'Память ' + bytes(data.memory);
      const hours = Math.floor(data.uptime / 3600);
      const minutes = Math.floor(data.uptime / 60) % 60;
      metrics.replaceChildren(
        row('Liquidsoap', status(engine), engine),
        row('Icecast', status(services.icecast2), services.icecast2),
        row('Studio работает', `${hours} ч ${minutes} мин`),
        row('В очереди', data.queue),
        row('Лимит памяти', bytes(data.limit)),
        row('Остановки из-за нехватки памяти', data.oom ?? '—', !data.oom),
        row('Свободно · музыка', bytes(data.music_free)),
        row('Свободно · данные', bytes(data.data_free))
      );
      updated.textContent = `Обновлено в ${new Date().toLocaleTimeString('ru-RU')} · 100% CPU = одно ядро`;
    } catch {
      state.textContent = 'Нет данных';
      state.dataset.ok = false;
      byId('station-cpu').textContent = 'CPU —';
      byId('station-memory').textContent = 'Память —';
      metrics.replaceChildren();
      updated.textContent = 'Не удалось получить состояние станции. Повторная проверка через 5 секунд.';
    } finally {
      busy = false;
    }
  };
})();

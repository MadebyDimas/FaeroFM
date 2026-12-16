const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const source = fs.readFileSync(path.join(__dirname, '../engine/templates/panel.html'), 'utf8');

function extract(start, end) {
  const from = source.indexOf(start);
  const to = source.indexOf(end, from);
  assert(from >= 0 && to > from);
  return source.slice(from, to);
}

async function main() {
  const artistCtx = vm.createContext({});
  vm.runInContext(extract('    function primaryArtist(value)', '    async function updateSiteAlbum(data)'), artistCtx);
  assert.strictEqual(artistCtx.primaryArtist('ТНМК, Олег Михайлюта'), 'ТНМК');
  assert.strictEqual(artistCtx.primaryArtist('AC/DC'), 'AC/DC');
  assert.strictEqual(artistCtx.albumTrackKey({artist: 'ТНМК, Олег', title: 'Фідель'}),
                     artistCtx.albumTrackKey({artist: 'ТНМК', title: 'Фідель'}));
  assert(source.includes('Ниже — прошлые загрузки и ошибки'));
  assert(source.includes('Последняя проверка: '));
  assert(source.includes('class="sync-history-details"'));
  assert(source.includes('Показать историю загрузок'));
  assert(source.includes('Скрыть историю загрузок'));
  const elements = {};
  const document = {
    getElementById(id) {
      if (!elements[id]) elements[id] = {};
      return elements[id];
    }
  };
  const ctx = vm.createContext({
    document,
    fetch: async () => ({ json: async () => ({ compressor_gain: 0, limiter_threshold: 0 }) })
  });
  vm.runInContext(extract('    async function loadSoundConfig()', '    async function saveSoundConfig()'), ctx);
  await ctx.loadSoundConfig();
  assert.strictEqual(elements['cfg-comp-gain'].value, 0);
  assert.strictEqual(elements['cfg-limiter'].value, 0);
  assert.strictEqual(elements['cfg-crossfade'].value, 3.5);

  const trackElements = { 'top-tracks': { textContent: '' } };
  const tracksCtx = vm.createContext({
    document: { getElementById: id => trackElements[id] },
    fetch: async () => ({ ok: true, json: async () => [{}, {}, {}] })
  });
  vm.runInContext(extract('    async function updateTrackCount()', '    async function loadLibrary()'), tracksCtx);
  await tracksCtx.updateTrackCount();
  assert.strictEqual(trackElements['top-tracks'].textContent, 'Песен: 3');
  tracksCtx.fetch = async () => ({ ok: false });
  await tracksCtx.updateTrackCount();
  assert.strictEqual(trackElements['top-tracks'].textContent, 'Песен: —');

  let menuOpen = false;
  let expanded = '';
  const menuCtx = vm.createContext({
    document: {
      getElementById: () => ({ classList: {
        contains: () => menuOpen,
        toggle: (_, value) => { menuOpen = value; }
      } }),
      querySelector: () => ({ setAttribute: (_, value) => { expanded = value; } })
    }
  });
  vm.runInContext(extract('    function toggleMenu(force)', '    function switchTab(tabId)'), menuCtx);
  menuCtx.toggleMenu();
  assert.strictEqual(menuOpen, true);
  assert.strictEqual(expanded, 'true');
  menuCtx.toggleMenu(false);
  assert.strictEqual(menuOpen, false);
  assert.strictEqual(expanded, 'false');

  const messages = [];
  let reloads = 0;
  const jingleCtx = vm.createContext({
    confirm: () => true,
    fetch: async () => ({ ok: true, json: async () => ({ success: false }) }),
    showSnackbar: message => messages.push(message),
    loadJingles: () => { reloads++; }
  });
  vm.runInContext(extract('    async function deleteJingle(id)', '    async function uploadJingle(e)'), jingleCtx);
  await jingleCtx.deleteJingle('test');
  assert.strictEqual(messages[0], 'Не удалось удалить джингл');
  assert.strictEqual(reloads, 0);

  const soundMessages = [];
  const soundCtx = vm.createContext({
    document: { getElementById: () => ({ value: '0' }) },
    fetch: async () => ({ json: async () => ({ success: false, error: 'Ошибка сохранения' }) }),
    showSnackbar: message => soundMessages.push(message)
  });
  vm.runInContext(extract('    async function saveSoundConfig()', '    // Logs'), soundCtx);
  await soundCtx.saveSoundConfig();
  assert.strictEqual(soundMessages[soundMessages.length - 1], 'Ошибка сохранения');

  const trimElements = {};
  for (const id of ['trim-start', 'trim-end', 'trim-preview', 'trim-selected', 'trim-start-label',
                    'trim-end-label', 'trim-length-label', 'trim-playhead', 'trim-position',
                    'trim-start-text', 'trim-end-text']) {
    trimElements[id] = {style: {}, value: '', textContent: '', setCustomValidity: () => {}};
  }
  trimElements['trim-start'].value = '50';
  trimElements['trim-end'].value = '150';
  trimElements['trim-preview'].currentTime = 0;
  trimElements['trim-preview'].pause = () => {};
  const trimCtx = vm.createContext({
    document: {getElementById: id => trimElements[id]},
    formatTime: value => String(Math.floor(value))
  });
  vm.runInContext(extract('    let trimmingTrackId = null;', '    function openMetadataEditor(id)'), trimCtx);
  vm.runInContext('trimDuration = 200', trimCtx);
  trimCtx.updateTrimSelection('start');
  assert.strictEqual(trimElements['trim-selected'].style.left, '25%');
  assert.strictEqual(trimElements['trim-selected'].style.right, '25%');
  assert.strictEqual(trimElements['trim-preview'].currentTime, 50);
  trimElements['trim-start'].value = '150';
  trimCtx.updateTrimSelection('start');
  assert.strictEqual(trimElements['trim-start'].value, 149);
  trimElements['trim-start-text'].value = '01:20';
  trimCtx.setTrimTime('start');
  assert.strictEqual(trimElements['trim-start'].value, 80);
  assert.strictEqual(trimElements['trim-preview'].currentTime, 80);

  const statElements = {'ipstats-period': {value: '30'}};
  const statDocument = {getElementById(id) {
    if (!statElements[id]) statElements[id] = {textContent: '', innerHTML: ''};
    return statElements[id];
  }};
  let requestedStatsUrl = '';
  const statsCtx = vm.createContext({
    document: statDocument,
    fetch: async url => {
      requestedStatsUrl = url;
      return {ok: true, json: async () => ({online_count: 2, total_unique: 3,
        total_connections: 7, total_traffic_str: '1 МБ', total_hours_str: '5м', items: []})};
    }
  });
  vm.runInContext(extract('    let ipStatsRequest = 0;', '    async function kickListener('), statsCtx);
  await statsCtx.loadIpStats();
  assert.strictEqual(requestedStatsUrl, '/api/station/1/ip_stats?days=30');
  assert.strictEqual(statElements['stat-card-connections'].textContent, 7);
  assert.strictEqual(statElements['stat-card-online'].textContent, 2);
  console.log('Panel tests passed');
}

main().catch(error => { console.error(error); process.exitCode = 1; });

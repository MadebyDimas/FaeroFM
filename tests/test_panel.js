const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const template = name => fs.readFileSync(path.join(__dirname, '../src/engine/templates', name), 'utf8');
const source = template('panel.html') + template('panel.js');

function extract(start, end) {
  const from = source.indexOf(start);
  const to = source.indexOf(end, from);
  assert(from >= 0 && to > from);
  return source.slice(from, to);
}

async function main() {
  const podcast = vm.createContext({});
  vm.runInContext(extract('    function podcastAirTime(', '    let podcastRequestId'), podcast);
  const time = new Date(2026, 11, 31, 19, 5).getTime() / 1000;
  const episode = {status:'played', scheduled_at:time, played_at:time + 120};
  assert.strictEqual(podcast.podcastAirTime(episode, false), '31.12.2026, 19:07');
  assert.strictEqual(podcast.podcastAirTime({...episode, live:true}, false), '');
  assert.strictEqual(podcast.podcastAirTime({...episode, status:'scheduled'}, true), '31.12.2026, 19:05');
  assert.strictEqual(podcast.podcastAirTime({...episode, played_at:null}, false), 'по плану 31.12.2026, 19:05');
  assert.strictEqual(podcast.podcastAirTime({status:'played'}, false), '');
  const artistCtx = vm.createContext({});
  vm.runInContext(extract('    function primaryArtist(value)', '    async function updateSiteAlbum(data)'), artistCtx);
  assert.strictEqual(artistCtx.primaryArtist('ТНМК, Олег Михайлюта'), 'ТНМК');
  assert.strictEqual(artistCtx.primaryArtist('AC/DC'), 'AC/DC');
  assert.strictEqual(artistCtx.albumTrackKey({artist: 'ТНМК, Олег', title: 'Фідель'}),
                     artistCtx.albumTrackKey({artist: 'ТНМК', title: 'Фідель'}));
  assert(/<details class="sync-history-details">[\s\S]*?id="playlist-sync-history"[\s\S]*?<\/details>/.test(source));
  assert(source.includes('Последняя проверка: '));
  assert(source.includes('class="sync-history-details"'));
  assert(source.includes('Показать историю загрузок'));
  assert(source.includes('Скрыть историю загрузок'));
  const trackElements = { 'top-tracks': { textContent: '' } };
  const tracksCtx = vm.createContext({
    document: { getElementById: id => trackElements[id] }
  });
  vm.runInContext(extract('    function updateTrackCount(', '    let editingMetadataId'), tracksCtx);
  tracksCtx.updateTrackCount(3);
  assert.strictEqual(trackElements['top-tracks'].textContent, 'Песен: 3');
  tracksCtx.updateTrackCount(0);
  assert.strictEqual(trackElements['top-tracks'].textContent, 'Песен: 0');
  tracksCtx.updateTrackCount();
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
    studioFetch: async () => ({ ok: true, json: async () => ({ success: false }) }),
    showSnackbar: message => messages.push(message),
    loadJingles: () => { reloads++; }
  });
  vm.runInContext(extract('    async function deleteJingle(id)', '    async function uploadJingle(e)'), jingleCtx);
  await jingleCtx.deleteJingle('test');
  assert.strictEqual(messages[0], 'Не удалось удалить джингл');
  assert.strictEqual(reloads, 0);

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
  vm.runInContext(template('trim.js'), trimCtx);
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
  const statDocument = {createElement: () => ({append(...children) {this.children = children;}}), getElementById(id) {
    if (!statElements[id]) statElements[id] = {textContent: '', innerHTML: '', dataset: {},
      replaceChildren(...children) {this.children = children;}};
    return statElements[id];
  }};
  let requestedStatsUrl = '';
  const statsCtx = vm.createContext({
    document: statDocument,
    podcastRequest: async url => url.endsWith('/status')
      ? {services: {'faerofm-engine': true, icecast2: true}}
      : {online: true, cpu: 20, memory: 104857600, uptime: 120, queue: 15},
    studioFetch: async url => {
      requestedStatsUrl = url;
      return {ok: true, json: async () => ({online_count: 2, total_unique: 3,
        total_connections: 7, total_traffic_str: '1 МБ', total_hours_str: '5м', items: []})};
    }
  });
  vm.runInContext(template('tools.js'), statsCtx);
  vm.runInContext(extract('    let ipStatsRequest = 0;', '    async function kickListener('), statsCtx);
  await statsCtx.loadIpStats();
  assert.strictEqual(requestedStatsUrl, '/api/station/1/ip_stats?days=30');
  assert.strictEqual(statElements['stat-card-connections'].textContent, 7);
  assert.strictEqual(statElements['stat-card-online'].textContent, 2);
  assert.strictEqual(statElements['station-state'].textContent, 'Эфир в сети');
  assert.strictEqual(statElements['station-memory'].textContent, 'Память 100 МиБ');
  statsCtx.podcastRequest = async () => {throw new Error('offline');};
  await vm.runInContext('updateStationSummary()', statsCtx);
  assert.strictEqual(statElements['station-state'].textContent, 'Нет данных');
  assert.strictEqual(statElements['station-metrics'].children.length, 0);
  assert.strictEqual(statElements['stat-card-online'].textContent, 2);
  console.log('Panel tests passed');
}

main().catch(error => { console.error(error); process.exitCode = 1; });

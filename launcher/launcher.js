const byId = id => document.getElementById(id);
const statusBox = byId('status');
const statusText = byId('status-text');
const launchButton = byId('launch');
const refreshButton = byId('refresh');
const updateButton = byId('update');
const serverAddress = byId('server-address');
const instanceSelect = byId('instance-select');
const instanceRow = byId('instance-row');
let state;
let history = [];
let historyStatus = 'idle';

function showView(view) {
  byId('play-view').hidden = view !== 'play';
  byId('updates-view').hidden = view !== 'updates';
  for (const tab of document.querySelectorAll('.nav-tab')) {
    if (tab.dataset.view === view) tab.setAttribute('aria-current', 'page');
    else tab.removeAttribute('aria-current');
  }
  byId('release-strip').hidden = view !== 'play' || !state?.notes;
  if (view === 'updates' && ['idle', 'error'].includes(historyStatus)) loadHistory();
}

function showStatus(tone, message) {
  statusBox.dataset.tone = tone;
  statusText.textContent = message;
}

function render() {
  const { notes, packVersion, latest } = state;
  const selected = state.instance || '';
  const empty = new Option('실행할 팩을 선택하세요', '');
  const instances = (state.instances ?? []).map(name => new Option(name, name));
  instanceSelect.replaceChildren(empty, ...instances);
  instanceSelect.value = selected;
  instanceRow.hidden = instances.length <= 1;
  if (!instanceRow.hidden && !selected) instanceRow.open = true;
  byId('pack-version').textContent = packVersion ? `v${packVersion}` : '미설치';
  byId('pack-help').hidden = Boolean(packVersion);
  byId('notes-version').textContent = state.compatible && !state.needsPack && latest ? `v${latest}` : '미확인';
  byId('latest-version').textContent = latest ? `v${latest}` : '미확인';
  updateButton.textContent = state.available ? (state.needsPack ? '팩 업데이트' : '업데이트') : '업데이트';

  serverAddress.textContent = state.server;
  byId('release-title').textContent = notes?.title ?? '';
  byId('release-summary').textContent = notes?.summary ?? '';
  byId('release-strip').hidden = byId('play-view').hidden || !notes;
  renderHistory();
}

function renderHistory() {
  const list = byId('changes-list');
  const expanded = new Set(Array.from(list.querySelectorAll('details[open]'), detail => detail.dataset.version));
  const seen = new Set(Array.from(list.children, detail => detail.dataset.version));
  const byVersion = new Map(history.map(note => [note.version, note]));
  if (state?.notes) byVersion.set(state.notes.version, state.notes);
  const notes = Array.from(byVersion.values()).sort((first, second) => {
    const a = first.version.split('.').map(Number);
    const b = second.version.split('.').map(Number);
    return b[0] - a[0] || b[1] - a[1] || b[2] - a[2];
  });
  const empty = byId('changes-empty');
  empty.hidden = notes.length > 0 && historyStatus !== 'error';
  empty.textContent = historyStatus === 'error'
    ? 'GitHub 기록을 받지 못했어요. 패치 노트 탭을 다시 눌러 확인하세요.'
    : historyStatus === 'ready' ? '공개된 패치 노트가 없어요.' : 'GitHub에서 패치 노트 기록을 불러오고 있어요.';
  list.replaceChildren(...notes.map((note, index) => {
    const item = document.createElement('details');
    item.className = 'patch-release';
    item.dataset.version = note.version;
    item.open = seen.has(note.version) ? expanded.has(note.version) : index === 0;
    const heading = document.createElement('summary');
    heading.textContent = note.title;
    if (state?.latest === note.version) {
      const label = document.createElement('small');
      label.textContent = '현재 서버';
      heading.append(label);
    }
    const summary = document.createElement('p');
    summary.textContent = note.summary;
    const changes = document.createElement('ul');
    changes.className = 'changes';
    changes.append(...note.changes.map(([title, description]) => {
      const row = document.createElement('li');
      const label = document.createElement('strong');
      const detail = document.createElement('span');
      label.textContent = title;
      detail.textContent = description;
      row.append(label, detail);
      return row;
    }));
    item.append(heading, summary, changes);
    return item;
  }));
}

async function loadHistory() {
  historyStatus = 'loading';
  renderHistory();
  try {
    history = (await request('api/history')).history;
    historyStatus = 'ready';
  } catch {
    historyStatus = 'error';
  }
  renderHistory();
}

function setBusy(busy) {
  document.body.setAttribute('aria-busy', String(busy));
  const changed = !instanceRow.hidden && instanceSelect.value !== state?.instance;
  launchButton.disabled = busy || changed;
  refreshButton.disabled = busy;
  instanceSelect.disabled = busy;
  updateButton.disabled = busy || changed || !state?.available;
}

for (const button of document.querySelectorAll('[data-view]')) {
  button.addEventListener('click', () => showView(button.dataset.view));
}

async function request(path, method = 'GET') {
  const options = { method, cache: 'no-store' };
  if (path === 'api/refresh') {
    options.headers = {'Content-Type': 'application/json'};
    options.body = JSON.stringify({instance: instanceSelect.value});
  }
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.message);
  return data;
}

async function operate(action) {
  setBusy(true);
  const messages = {
    refresh: '접속 서버 버전 확인 중…',
    update: '파일 다운로드 및 확인 중…',
    launch: '서버 버전을 확인하고 게임 파일을 맞추는 중…',
  };
  showStatus('busy', messages[action]);
  try {
    state = await request(`api/${action}`, 'POST');
    render();
    if (action === 'refresh' && state.instance) instanceRow.open = false;
    const message = state.available && action === 'refresh'
      ? '게임 시작을 누르면 업데이트를 적용해요.'
      : state.message;
    showStatus(state.available ? 'available' : 'ready', message);
  } catch (error) {
    if (state) {
      const live = await request('api/status').catch(() => null);
      if (live) state = live;
      else {
      state.available = false;
      state.compatible = false;
      state.latest = null;
      state.notes = null;
      }
      render();
    }
    showStatus('error', error.message || '런처 연결을 확인해 주세요.');
  } finally {
    setBusy(false);
  }
}

launchButton.addEventListener('click', () => operate('launch'));
refreshButton.addEventListener('click', () => operate('refresh'));
updateButton.addEventListener('click', () => operate('update'));
for (const link of document.querySelectorAll('[data-external]')) {
  link.addEventListener('click', async event => {
    event.preventDefault();
    try {
      await request(`api/${link.dataset.external}`, 'POST');
    } catch {
      showStatus('error', '기본 브라우저에서 링크를 열지 못했어요.');
    }
  });
}
instanceSelect.addEventListener('change', () => setBusy(false));
request('api/status').then(result => {
  state = result;
  render();
  setBusy(false);
  if (state.server) operate('refresh');
  else showStatus('idle', '새로고침으로 서버 버전을 확인하세요.');
}).catch(() => showStatus('error', '런처 실행 파일로 다시 열어 주세요.'));

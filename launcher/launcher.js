const byId = id => document.getElementById(id);
const statusBox = byId('status');
const statusText = byId('status-text');
const launchButton = byId('launch');
const refreshButton = byId('refresh');
const updateButton = byId('update');
let state;

function showView(view) {
  byId('play-view').hidden = view !== 'play';
  byId('updates-view').hidden = view !== 'updates';
  for (const tab of document.querySelectorAll('.nav-tab')) {
    if (tab.dataset.view === view) tab.setAttribute('aria-current', 'page');
    else tab.removeAttribute('aria-current');
  }
}

function showStatus(tone, message) {
  statusBox.dataset.tone = tone;
  statusText.textContent = message;
}

function render() {
  const { notes, packVersion, latest } = state;
  byId('pack-version').textContent = packVersion ? `v${packVersion}` : 'Prism에서 가져오기';
  byId('notes-version').textContent = notes ? `v${notes.version}` : '미설치';
  byId('latest-version').textContent = latest ? `v${latest}` : '미확인';
  updateButton.textContent = state.available ? (state.needsPack ? '팩 업데이트' : '업데이트') : '업데이트';

  byId('changes-title').textContent = notes?.title ?? '업데이트 내역';
  byId('release-title').textContent = notes?.title ?? '업데이트 내역';
  byId('release-summary').textContent = notes?.summary ?? '최근 변경 사항을 확인해요.';
  byId('changes-empty').hidden = Boolean(notes);
  const rows = (notes?.changes ?? []).map(([title, description]) => {
    const row = document.createElement('li');
    const label = document.createElement('strong');
    const detail = document.createElement('span');
    label.textContent = title;
    detail.textContent = description;
    row.append(label, detail);
    return row;
  });
  byId('changes-list').replaceChildren(...rows);
}

function setBusy(busy) {
  document.body.setAttribute('aria-busy', String(busy));
  launchButton.disabled = refreshButton.disabled = busy;
  updateButton.disabled = busy || !state?.available;
}

for (const button of document.querySelectorAll('[data-view]')) {
  button.addEventListener('click', () => showView(button.dataset.view));
}

async function request(path, method = 'GET') {
  const response = await fetch(path, { method, cache: 'no-store' });
  const data = await response.json();
  if (!response.ok) throw new Error(data.message);
  return data;
}

async function operate(action) {
  setBusy(true);
  const messages = {
    refresh: 'GitHub에서 최신 배포를 확인하는 중…',
    update: '다운로드 및 파일 검증 중…',
    launch: 'Prism을 여는 중…',
  };
  showStatus('busy', messages[action]);
  try {
    state = await request(`api/${action}`, 'POST');
    render();
    const message = state.needsPack && action === 'refresh'
      ? '새 게임 팩이 있어요. 게임을 종료한 뒤 업데이트하세요.'
      : state.message;
    showStatus(state.available ? 'available' : 'ready', message);
  } catch (error) {
    if (action === 'refresh' && state) {
      state.available = false;
      state.latest = null;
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
request('api/status').then(result => {
  state = result;
  render();
  setBusy(false);
  showStatus('idle', '새로고침으로 업데이트를 확인하세요.');
}).catch(() => showStatus('error', '런처 실행 파일로 다시 열어 주세요.'));

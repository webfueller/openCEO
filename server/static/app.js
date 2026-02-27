/* ── State ───────────────────────────────────────────── */
let ws = null;
let wsRetries = 0;
let lastFeedId = 0;
let currentSection = 'feed';

const FEED_ICONS = {
  thought: '💭',
  action:  '⚡',
  result:  '✓',
  error:   '✗',
  info:    '·',
};

/* ── WebSocket ───────────────────────────────────────── */
function connectWS() {
  const url = `ws://${location.host}/ws`;
  ws = new WebSocket(url);

  ws.onopen = () => {
    wsRetries = 0;
    document.getElementById('sbWs').textContent = 'Connected';
    document.getElementById('sbWs').style.color = '#3dba6e';
  };

  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.type === 'state')       handleState(msg.data);
    if (msg.type === 'feed')        appendFeedEntry(msg.data);
    if (msg.type === 'feed_batch')  msg.data.forEach(appendFeedEntry);
    if (msg.type === 'memory')      renderMemory(msg.data);
  };

  ws.onclose = () => {
    document.getElementById('sbWs').textContent = 'Reconnecting...';
    document.getElementById('sbWs').style.color = '#e8b84b';
    wsRetries++;
    setTimeout(connectWS, Math.min(wsRetries * 1500, 8000));
  };

  ws.onerror = () => ws.close();
}

/* ── State handler ───────────────────────────────────── */
function handleState(data) {
  const { company, metrics, control } = data;

  // Header
  document.getElementById('companyName').textContent = company.name || '–';
  const badge = document.getElementById('statusBadge');
  badge.textContent = company.status;
  badge.className = 'badge ' + company.status.toLowerCase();

  // Control buttons
  const isRunning = control === 'running';
  const isPaused  = control === 'paused';
  const isStopped = control === 'stopped';

  document.getElementById('btnStart').style.display  = isStopped ? '' : 'none';
  document.getElementById('btnPause').style.display  = isRunning ? '' : 'none';
  document.getElementById('btnResume').style.display = isPaused  ? '' : 'none';
  document.getElementById('btnStop').style.display   = (isRunning || isPaused) ? '' : 'none';

  // Mission bar — compose vs display mode + state class
  const bar = document.getElementById('missionBar');
  const compose = document.getElementById('missionCompose');
  const display = document.getElementById('missionDisplay');
  const missionText = document.getElementById('missionText');

  bar.className = 'mission-bar' + (isRunning ? ' running' : isPaused ? ' paused' : '');

  if (isStopped) {
    compose.style.display = '';
    display.style.display = 'none';
  } else {
    compose.style.display = 'none';
    display.style.display = '';
    const idea = document.getElementById('ideaDirection').value.trim();
    missionText.textContent = idea || '(no direction set)';
  }

  // Status bar
  document.getElementById('sbControl').textContent = control.charAt(0).toUpperCase() + control.slice(1);

  // Overview
  document.getElementById('ovName').textContent   = company.name   || '–';
  document.getElementById('ovStatus').textContent = company.status || '–';
  document.getElementById('ovPitch').textContent  = company.pitch  || 'Not set yet';
  document.getElementById('ovAge').textContent    = formatAge(company.age_seconds);
  document.getElementById('ovSteps').textContent  = metrics.steps_completed;
  document.getElementById('ovRevenue').textContent = '$' + (metrics.revenue || 0).toFixed(2);

  // Metrics section
  document.getElementById('mViews').textContent       = metrics.page_views    || 0;
  document.getElementById('mSignups').textContent     = metrics.signups       || 0;
  document.getElementById('mConversions').textContent = metrics.conversions   || 0;
  document.getElementById('mRevenue').textContent     = '$' + (metrics.revenue || 0).toFixed(2);
  document.getElementById('mApiCalls').textContent    = metrics.api_calls     || 0;
  document.getElementById('mSteps').textContent       = metrics.steps_completed || 0;
}

/* ── Feed ────────────────────────────────────────────── */
function appendFeedEntry(entry) {
  if (entry.id <= lastFeedId) return;
  lastFeedId = entry.id;

  const container = document.getElementById('feedContainer');
  const el = document.createElement('div');
  el.className = `feed-entry ${entry.action_type}`;
  el.innerHTML =
    `<span class="feed-time">${entry.time_str}</span>` +
    `<span class="feed-icon">${FEED_ICONS[entry.action_type] || '·'}</span>` +
    `<span class="feed-msg">${escHtml(entry.message)}</span>`;
  container.appendChild(el);

  const autoScroll = document.getElementById('autoScroll');
  if (autoScroll && autoScroll.checked) {
    container.scrollTop = container.scrollHeight;
  }
}

/* ── Memory ──────────────────────────────────────────── */
function renderMemory(data) {
  const container = document.getElementById('memoryContainer');
  const entries = Object.entries(data);
  if (entries.length === 0) {
    container.innerHTML = '<span class="muted">No memories yet.</span>';
    return;
  }
  container.innerHTML = entries.map(([k, v]) =>
    `<div class="memory-entry">
      <div class="memory-key">${escHtml(k)}</div>
      <div class="memory-value">${escHtml(String(v))}</div>
    </div>`
  ).join('');
}

/* ── Files ───────────────────────────────────────────── */
async function loadFiles() {
  const treeEl = document.getElementById('fileTree');
  treeEl.innerHTML = '<span class="muted">Loading...</span>';
  try {
    const res = await fetch('/api/files');
    const tree = await res.json();
    treeEl.innerHTML = '';
    treeEl.appendChild(renderTreeNode(tree));
  } catch (e) {
    treeEl.innerHTML = `<span class="muted">Error: ${e.message}</span>`;
  }
}

function renderTreeNode(node) {
  const el = document.createElement('div');
  el.className = 'tree-node';

  if (node.type === 'file') {
    el.className = 'tree-file';
    el.textContent = node.name;
    el.title = node.path;
    el.onclick = (ev) => { ev.stopPropagation(); loadFileContent(node.path, node.name); };
  } else {
    const header = document.createElement('div');
    header.className = 'tree-dir';
    header.textContent = '▸ ' + node.name;

    const children = document.createElement('div');
    children.className = 'tree-children';
    children.style.display = 'none';

    (node.children || []).forEach(child => children.appendChild(renderTreeNode(child)));

    header.onclick = () => {
      const open = children.style.display !== 'none';
      children.style.display = open ? 'none' : 'block';
      header.textContent = (open ? '▸ ' : '▾ ') + node.name;
    };

    el.appendChild(header);
    el.appendChild(children);
  }

  return el;
}

async function loadFileContent(path, name) {
  document.getElementById('fileViewerPath').textContent = path;
  document.getElementById('fileViewerContent').textContent = 'Loading...';
  try {
    const res = await fetch(`/api/files/content?path=${encodeURIComponent(path)}`);
    const data = await res.json();
    document.getElementById('fileViewerContent').textContent = data.content;
  } catch (e) {
    document.getElementById('fileViewerContent').textContent = `Error loading file: ${e.message}`;
  }
}

/* ── Mission bar ─────────────────────────────────────── */
function updateIdeaCounter() {
  const input = document.getElementById('ideaDirection');
  const counter = document.getElementById('ideaCounter');
  const len = input.value.length;
  counter.textContent = `${len}/100`;
  counter.classList.toggle('near', len >= 90);
}

async function loadSavedIdeas() {
  try {
    const res = await fetch('/api/ideas');
    const ideas = await res.json();
    const historyWrap = document.getElementById('missionHistory');
    const dropdown = document.getElementById('savedIdeasDropdown');
    historyWrap.style.display = ideas.length ? '' : 'none';
    dropdown.innerHTML = '<option value="">History</option>';
    ideas.forEach(idea => {
      const opt = document.createElement('option');
      opt.value = idea.id;
      opt.textContent = `${idea.saved_at}  ${idea.text.slice(0, 48)}${idea.text.length > 48 ? '…' : ''}`;
      opt.dataset.text = idea.text;
      dropdown.appendChild(opt);
    });
  } catch (e) { /* silent */ }
}

function restoreIdea(id) {
  if (!id) return;
  const dropdown = document.getElementById('savedIdeasDropdown');
  const opt = dropdown.querySelector(`option[value="${id}"]`);
  if (opt && opt.dataset.text) {
    document.getElementById('ideaDirection').value = opt.dataset.text;
    updateIdeaCounter();
  }
  dropdown.value = '';
}

async function saveCurrentIdea() {
  const text = document.getElementById('ideaDirection').value.trim();
  if (!text) return;
  try {
    await fetch('/api/ideas', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    await loadSavedIdeas();
    // Brief flash on save button
    const btn = document.querySelector('.mission-btn-save');
    btn.textContent = 'Saved!';
    setTimeout(() => { btn.textContent = 'Save'; }, 1500);
  } catch (e) {
    console.error('Save idea error:', e);
  }
}

/* ── Controls ────────────────────────────────────────── */
async function control(action) {
  try {
    const body = { action };
    if (action === 'start') {
      body.idea_direction = document.getElementById('ideaDirection').value.trim().slice(0, 100);
    }
    await fetch('/api/control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch (e) {
    console.error('Control error:', e);
  }
}

function confirmReset() {
  if (confirm('Reset OpenCEO? This will clear all company data and memory.')) {
    control('reset');
    document.getElementById('feedContainer').innerHTML = '';
    document.getElementById('memoryContainer').innerHTML = '<span class="muted">No memories yet.</span>';
    lastFeedId = 0;
  }
}

/* ── Settings ────────────────────────────────────────── */
async function loadSettings() {
  try {
    const res = await fetch('/api/config');
    const cfg = await res.json();
    if (cfg.model)       setSelect('cfgModel', cfg.model);
    if (cfg.risk_level)  setSelect('cfgRisk', cfg.risk_level);
    if (cfg.max_steps)   document.getElementById('cfgMaxSteps').value = cfg.max_steps;
    if (cfg.step_delay !== undefined) document.getElementById('cfgDelay').value = cfg.step_delay;
    if (cfg.budget_limit !== undefined) document.getElementById('cfgBudget').value = cfg.budget_limit;
    if (cfg.idea_direction !== undefined) {
      document.getElementById('ideaDirection').value = cfg.idea_direction;
      updateIdeaCounter();
    }
    if (cfg.git_remote_url !== undefined) document.getElementById('cfgGitRemote').value = cfg.git_remote_url || '';
    if (cfg.git_username !== undefined)   document.getElementById('cfgGitUsername').value = cfg.git_username || '';
    if (cfg.git_email !== undefined)      document.getElementById('cfgGitEmail').value = cfg.git_email || '';

    const keyInput = document.getElementById('cfgApiKey');
    const authEl   = document.getElementById('authStatus');

    if (cfg.has_api_key) {
      const label = cfg.auth_mode === 'oauth'
        ? '✓ Using Claude subscription account (OAuth)'
        : '✓ API key is set';
      authEl.textContent = label;
      authEl.className = 'auth-status ok';
      authEl.style.display = 'block';
      keyInput.placeholder = 'Paste a new key to replace current auth';
      keyInput.style.borderColor = '';
    } else {
      authEl.textContent = '⚠ No authentication set — paste an API key or use Auto-detect';
      authEl.className = 'auth-status warn';
      authEl.style.display = 'block';
      keyInput.placeholder = 'sk-ant-api... or sk-ant-oat...';
      keyInput.style.borderColor = 'var(--yellow)';
    }
  } catch (e) { console.warn('Could not load config', e); }
}

async function refreshSession() {
  const btn = document.getElementById('btnRefreshSession');
  btn.textContent = 'Refreshing…';
  btn.disabled = true;
  try {
    const res = await fetch('/api/auth/refresh', { method: 'POST' });
    const data = await res.json();
    if (data.status === 'ok') {
      showSaveMsg(`✓ Session refreshed: ${data.mode_label}`);
      await loadSettings();
    } else {
      showSaveMsg(data.message || 'Could not refresh — run: claude auth login', true);
    }
  } catch (e) {
    showSaveMsg('Refresh failed', true);
  }
  btn.textContent = '🔄 Refresh Session';
  btn.disabled = false;
}

async function useClaudeSubscription() {
  const btn = document.getElementById('btnUseSubscription');
  btn.textContent = 'Detecting...';
  btn.disabled = true;
  try {
    const res = await fetch('/api/auth/detect', { method: 'POST' });
    const data = await res.json();
    if (data.status === 'ok') {
      showSaveMsg(`✓ ${data.mode_label}`);
      await loadSettings();
    } else {
      showSaveMsg('Not found — paste key manually', true);
    }
  } catch (e) {
    showSaveMsg('Detection failed', true);
  }
  btn.textContent = '⚡ Auto-detect Claude Subscription';
  btn.disabled = false;
}

function showSaveMsg(text, isError = false) {
  const msg = document.getElementById('saveMsg');
  msg.textContent = text;
  msg.style.color = isError ? 'var(--red)' : 'var(--green)';
  setTimeout(() => { msg.textContent = ''; msg.style.color = ''; }, 3000);
}

async function saveSettings() {
  const apiKey = document.getElementById('cfgApiKey').value.trim();
  const body = {
    model:        document.getElementById('cfgModel').value,
    risk_level:   document.getElementById('cfgRisk').value,
    max_steps:    parseInt(document.getElementById('cfgMaxSteps').value),
    step_delay:   parseInt(document.getElementById('cfgDelay').value),
    budget_limit: parseFloat(document.getElementById('cfgBudget').value),
  };
  try {
    await fetch('/api/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (apiKey) {
      await fetch('/api/auth', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ api_key: apiKey }),
      });
      document.getElementById('cfgApiKey').value = '';
    }
    showSaveMsg('Saved!');
    await loadSettings();
  } catch (e) {
    showSaveMsg('Error saving.', true);
  }
}

async function saveGitSettings() {
  const body = {
    git_remote_url: document.getElementById('cfgGitRemote').value.trim(),
    git_username:   document.getElementById('cfgGitUsername').value.trim(),
    git_email:      document.getElementById('cfgGitEmail').value.trim(),
  };
  const msgEl = document.getElementById('saveGitMsg');
  try {
    await fetch('/api/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    msgEl.textContent = 'Saved!';
    msgEl.style.color = 'var(--green)';
  } catch (e) {
    msgEl.textContent = 'Error saving.';
    msgEl.style.color = 'var(--red)';
  }
  setTimeout(() => { msgEl.textContent = ''; msgEl.style.color = ''; }, 3000);
}

/* ── Navigation ──────────────────────────────────────── */
function showSection(name) {
  document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  document.getElementById('section-' + name).classList.add('active');
  document.querySelector(`[data-section="${name}"]`).classList.add('active');
  currentSection = name;

  if (name === 'files')    loadFiles();
  if (name === 'memory')   fetchAndRenderMemory();
  if (name === 'settings') loadSettings();
}

async function fetchAndRenderMemory() {
  try {
    const res = await fetch('/api/memory');
    renderMemory(await res.json());
  } catch (e) {}
}

/* ── Clock ───────────────────────────────────────────── */
function updateClock() {
  const now = new Date();
  document.getElementById('sbTime').textContent = now.toLocaleTimeString();
}

/* ── Helpers ─────────────────────────────────────────── */
function escHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function formatAge(seconds) {
  if (!seconds) return '–';
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

function setSelect(id, value) {
  const el = document.getElementById(id);
  for (const opt of el.options) {
    if (opt.value === value) { el.value = value; break; }
  }
}

/* ── Init ────────────────────────────────────────────── */
window.addEventListener('DOMContentLoaded', () => {
  connectWS();
  setInterval(updateClock, 1000);
  updateClock();
  loadSettings();
  loadSavedIdeas();
});

const state = {
  token: localStorage.getItem('token') || '',
  user: JSON.parse(localStorage.getItem('user') || 'null'),
  residents: [],
  records: [],
  events: [],
  familyReports: [],
  shiftReports: [],
  securityStatus: null,
  currentResidentId: null,
  currentView: 'nurse',
  previewFamilyMode: false,
  recorder: null,
  chunks: [],
  editingResidentId: null
};

const $ = (id) => document.getElementById(id);

function toast(msg) {
  const el = $('toast');
  el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.add('hidden'), 3000);
}

async function api(path, options = {}) {
  const headers = options.headers || {};
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (options.body && !(options.body instanceof FormData)) headers['Content-Type'] = 'application/json';
  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
      if (Array.isArray(detail)) detail = detail.map(x => x.msg || JSON.stringify(x)).join('\n');
    } catch (_) {}
    throw new Error(detail);
  }
  return res.json();
}

function roleName(role) {
  return { nurse: '护理员', admin: '院方管理员', family: '家属' }[role] || role;
}

function fmtDate(value, withTime = true) {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  const opts = withTime
    ? { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }
    : { year: 'numeric', month: '2-digit', day: '2-digit' };
  return d.toLocaleString('zh-CN', opts).replace(',', ' ');
}

function dateInputValue(date = new Date()) {
  const tzOffset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - tzOffset).toISOString().slice(0, 10);
}

function timeInputValue(date = new Date()) {
  const hh = String(date.getHours()).padStart(2, '0');
  const mm = String(date.getMinutes()).padStart(2, '0');
  return `${hh}:${mm}`;
}

function residentInitial(name = '') {
  return name ? name.slice(0, 1) : '护';
}

function selectedResident() {
  return state.residents.find(r => r.id === state.currentResidentId) || state.residents[0] || null;
}

function recordsForResident(residentId = state.currentResidentId) {
  return state.records.filter(r => r.resident_id === residentId).sort((a, b) => new Date(b.record_time) - new Date(a.record_time));
}

function eventsForResident(residentId = state.currentResidentId) {
  return state.events.filter(e => e.resident_id === residentId).sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
}

function familyReportsForResident(residentId = state.currentResidentId) {
  return state.familyReports.filter(r => r.resident_id === residentId).sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
}

function memoKey(residentId) {
  return `yht_memos_${residentId}`;
}

function getMemos(residentId = state.currentResidentId) {
  try {
    return JSON.parse(localStorage.getItem(memoKey(residentId)) || '[]');
  } catch (_) {
    return [];
  }
}

function saveMemos(residentId, list) {
  localStorage.setItem(memoKey(residentId), JSON.stringify(list));
}


function splitTags(value) {
  return (value || '')
    .split(/[、,，;；\n]/)
    .map(item => item.trim())
    .filter(Boolean);
}

function joinTags(value) {
  return Array.isArray(value) ? value.join('、') : '';
}

function resetResidentForm() {
  $('residentNameInput').value = '';
  $('residentAgeInput').value = '';
  $('residentGenderInput').value = '女';
  $('residentRoomInput').value = '';
  $('residentCareInput').value = '二级护理';
  $('residentDiseasesInput').value = '';
  $('residentAllergyInput').value = '';
  $('residentNoteInput').value = '';
}

function openResidentModal(mode = 'create') {
  state.editingResidentId = mode === 'edit' ? state.currentResidentId : null;
  $('residentModalTitle').textContent = mode === 'edit' ? '修改长者信息' : '新增长者信息';
  resetResidentForm();
  if (mode === 'edit') {
    const resident = selectedResident();
    if (!resident) return toast('请先选择长者');
    $('residentNameInput').value = resident.name || '';
    $('residentAgeInput').value = resident.age || '';
    $('residentGenderInput').value = resident.gender || '女';
    $('residentRoomInput').value = resident.room_no || '';
    $('residentCareInput').value = resident.care_level || '二级护理';
    $('residentDiseasesInput').value = joinTags(resident.diseases);
    $('residentAllergyInput').value = joinTags(resident.allergy_history);
    $('residentNoteInput').value = resident.note || '';
  }
  $('residentModal').classList.remove('hidden');
}

function closeResidentModal() {
  $('residentModal').classList.add('hidden');
  state.editingResidentId = null;
}

function residentPayloadFromForm() {
  const name = $('residentNameInput').value.trim();
  const age = Number($('residentAgeInput').value);
  const room = $('residentRoomInput').value.trim();
  if (!name) throw new Error('请填写姓名或脱敏编号');
  if (!age || age < 1 || age > 120) throw new Error('请填写正确年龄');
  if (!room) throw new Error('请填写床位或房间');
  return {
    name,
    age,
    gender: $('residentGenderInput').value,
    room_no: room,
    care_level: $('residentCareInput').value,
    diseases: splitTags($('residentDiseasesInput').value),
    allergy_history: splitTags($('residentAllergyInput').value),
    note: $('residentNoteInput').value.trim() || null,
    family_user_id: null
  };
}

async function saveResidentInfo() {
  try {
    const payload = residentPayloadFromForm();
    let data;
    if (state.editingResidentId) {
      data = await api(`/api/residents/${state.editingResidentId}`, {
        method: 'PUT',
        body: JSON.stringify(payload)
      });
      toast('长者信息已更新');
    } else {
      data = await api('/api/residents', {
        method: 'POST',
        body: JSON.stringify(payload)
      });
      toast('长者信息已新增');
    }
    state.currentResidentId = data.id;
    closeResidentModal();
    await reloadAllData();
  } catch (err) {
    toast(err.message);
  }
}

function buildNarrativeFromForm() {
  const date = $('recordDate').value || dateInputValue();
  const time = $('recordTime').value || timeInputValue();
  const temp = $('tempInput').value.trim();
  const bp = $('bpInput').value.trim();
  const oxygen = $('oxygenInput').value.trim();
  const hr = $('hrInput').value.trim();
  const glucose = $('glucoseInput').value.trim();
  const note = $('nursingText').value.trim();

  const bits = [`[${date} ${time}]`];
  if (temp) bits.push(`体温${temp}℃`);
  if (bp) bits.push(`血压${bp}mmHg`);
  if (oxygen) bits.push(`血氧${oxygen}%`);
  if (hr) bits.push(`心率${hr}次/分`);
  if (glucose) bits.push(`血糖${glucose}mmol/L`);
  let prefix = bits.join('，');
  if (note) prefix += `。${note}`;
  return prefix;
}

function tagHtml(text, cls = 'mint') {
  return `<span class="tag ${cls}">${text}</span>`;
}

function badgeHtml(text, cls = '') {
  return `<span class="badge ${cls}">${text}</span>`;
}

function metricStatusLabel(events) {
  if (events.some(e => e.risk_level === 'high' && e.status !== 'ignored')) return '重点关注';
  if (events.some(e => e.risk_level === 'medium' && e.status !== 'ignored')) return '持续观察';
  return '平稳';
}

function setupDefaultFormTime() {
  $('recordDate').value = dateInputValue();
  $('recordTime').value = timeInputValue();
  $('memoDate').value = dateInputValue();
  $('memoTime').value = timeInputValue();
}

function showView(view) {
  state.currentView = view;
  $('loginView').classList.add('hidden');
  $('nurseView').classList.toggle('hidden', view !== 'nurse');
  $('familyView').classList.toggle('hidden', view !== 'family');
  $('backToNurseBtn').classList.toggle('hidden', !state.previewFamilyMode);
  if (view === 'family') bindFamilyNav();
}

function logout() {
  state.token = '';
  state.user = null;
  localStorage.removeItem('token');
  localStorage.removeItem('user');
  showLogin();
}

function showLogin() {
  $('loginView').classList.remove('hidden');
  $('nurseView').classList.add('hidden');
  $('familyView').classList.add('hidden');
}

async function login() {
  $('loginError').textContent = '';
  try {
    const data = await api('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username: $('username').value.trim(), password: $('password').value })
    });
    state.token = data.access_token;
    state.user = data.user;
    localStorage.setItem('token', state.token);
    localStorage.setItem('user', JSON.stringify(state.user));
    await initData();
  } catch (err) {
    $('loginError').textContent = err.message;
  }
}

async function initData() {
  setupDefaultFormTime();
  $('userBadge').textContent = `${state.user.full_name} · ${roleName(state.user.role)}`;
  state.residents = await api('/api/residents');
  state.currentResidentId = state.residents[0]?.id || null;
  state.records = await api('/api/records');
  state.events = state.user.role === 'family' ? [] : await api('/api/abnormal-events');
  state.familyReports = await api('/api/reports/family');
  if (state.user.role !== 'family') {
    try { state.shiftReports = await api('/api/reports/shift'); } catch (_) { state.shiftReports = []; }
    try { state.securityStatus = await api('/api/security/status'); } catch (_) { state.securityStatus = null; }
    renderResidentChips();
    renderNurseDashboard();
    showView('nurse');
  } else {
    state.currentResidentId = state.residents[0]?.id || null;
    renderFamilyView();
    showView('family');
  }
}

function renderResidentChips() {
  $('residentChips').innerHTML = state.residents.map(r => `
    <button class="resident-chip ${r.id === state.currentResidentId ? 'active' : ''}" data-id="${r.id}">
      <span class="mini-avatar">${residentInitial(r.name)}</span>
      <span>${r.name}</span>
    </button>
  `).join('');
  document.querySelectorAll('.resident-chip').forEach(btn => {
    btn.addEventListener('click', async () => {
      state.currentResidentId = Number(btn.dataset.id);
      renderResidentChips();
      renderNurseDashboard();
    });
  });
}

function latestStructured(residentId = state.currentResidentId) {
  return recordsForResident(residentId).find(r => r.structured)?.structured || null;
}

function renderHero() {
  const resident = selectedResident();
  if (!resident) return;
  $('residentAvatar').textContent = residentInitial(resident.name);
  $('residentName').textContent = resident.name;
  $('residentMeta').textContent = `${resident.age}岁 · ${resident.gender} · ${resident.room_no} · ${resident.care_level}`;
  $('residentDiseaseTags').innerHTML = [
    ...(resident.diseases || []).map(d => tagHtml(d, 'light')),
    ...((resident.allergy_history || []).length ? [`过敏史：${resident.allergy_history.join('、')}`].map(t => tagHtml(t, 'light')) : [])
  ].join('');

  const residentRecords = recordsForResident();
  const residentEvents = eventsForResident();
  const today = new Date().toDateString();
  const todayCount = residentRecords.filter(r => new Date(r.record_time).toDateString() === today).length;
  $('todayRecordCount').textContent = String(todayCount || residentRecords.length);
  $('pendingCount').textContent = String(residentEvents.filter(e => e.status === 'pending').length);
  $('focusLabel').textContent = metricStatusLabel(residentEvents);
}

function renderTimeline() {
  const records = recordsForResident();
  $('recordTotalCount').textContent = `${records.length}条记录`;
  $('recordsTimeline').innerHTML = records.length ? records.map(r => {
    const s = r.structured || {};
    const tags = [];
    if (s.temperature != null) tags.push(badgeHtml(`体温 ${s.temperature}℃`, 'orange'));
    if (s.systolic_bp != null || s.diastolic_bp != null) tags.push(badgeHtml(`血压 ${(s.systolic_bp ?? '--')}/${(s.diastolic_bp ?? '--')} mmHg`, 'red'));
    if (s.heart_rate != null) tags.push(badgeHtml(`心率 ${s.heart_rate}`, 'green'));
    if (s.blood_glucose != null) tags.push(badgeHtml(`血糖 ${s.blood_glucose} mmol/L`, 'orange'));
    if (s.risk_keywords?.length) tags.push(...s.risk_keywords.slice(0, 2).map(v => badgeHtml(v, 'blue')));
    return `
      <div class="timeline-item">
        <div class="timeline-node"></div>
        <div class="timeline-card">
          <div class="timeline-header">
            <div class="timeline-time">${fmtDate(r.record_time)}</div>
            <div>${r.confirmed ? badgeHtml('已归档', 'green') : badgeHtml('待确认', 'blue')}</div>
          </div>
          <div class="badge-row">${tags.join('')}</div>
          <div class="record-text">${r.raw_text}</div>
        </div>
      </div>`;
  }).join('') : '<div class="muted">暂无记录</div>';
}

function buildAnalysisBlocks() {
  const resident = selectedResident();
  const records = recordsForResident();
  const events = eventsForResident();
  const latest = latestStructured() || {};
  const latestText = records[0]?.raw_text || '';

  const dietLines = [];
  if (latest.meal_status) dietLines.push(`最近一次记录显示${latest.meal_status}，建议继续按实际进食量登记。`);
  if (/喝了半碗粥|胃口一般|食欲差|吃不下/.test(latestText)) dietLines.push('今日食欲一般，少量多餐更合适，餐后注意补充温水。');
  if (!dietLines.length) dietLines.push('今日进食情况总体平稳，继续保持定时进餐和饮水记录。');
  if (latest.blood_glucose != null) {
    dietLines.push(latest.blood_glucose >= 10 ? '血糖偏高，建议控制甜食和含糖点心。' : '血糖记录基本平稳，继续按餐前餐后要求监测。');
  }

  const medicineLines = [];
  if (latest.action_taken?.length) medicineLines.push(`本次已处理：${latest.action_taken.join('、')}。`);
  const activeEvent = events.find(e => e.status !== 'ignored');
  if (activeEvent) {
    medicineLines.push(activeEvent.reason);
    if (activeEvent.suggestion_json?.length) medicineLines.push(...activeEvent.suggestion_json.slice(0, 2));
  } else {
    medicineLines.push('暂无新增异常处置，按常规护理和服药计划执行即可。');
  }

  const rehabLines = [];
  if (/乏困|不想下床|头晕|嘴巴干|尿少/.test(latestText)) {
    rehabLines.push('活动量以轻度为主，先在床边或室内缓慢活动，注意防跌倒。');
    rehabLines.push('巡视时继续关注精神状态、口渴情况和排尿变化。');
  } else {
    rehabLines.push('今日可按日常作息进行轻度活动，活动前后留意耐受情况。');
  }
  rehabLines.push('交接时说明需要继续观察的重点，便于下一班次连续跟进。');

  const cards = [
    { title: '饮食食谱', cls: 'green', lines: dietLines },
    { title: '用药建议', cls: 'orange', lines: medicineLines },
    { title: '康复建议', cls: 'purple', lines: rehabLines }
  ];
  $('analysisPanels').innerHTML = cards.map(card => `
    <div class="analysis-card ${card.cls}">
      <h4>${card.title}</h4>
      <ul>${card.lines.map(line => `<li>${line}</li>`).join('')}</ul>
    </div>
  `).join('');
  $('analysisStamp').textContent = `${fmtDate(new Date().toISOString())}`;
}

function renderMemos() {
  const memos = getMemos();
  $('memoList').innerHTML = memos.length ? memos.map((m, idx) => `
    <div class="memo-item">
      <div>
        <div class="memo-meta">${m.date} ${m.time}</div>
        <div class="memo-content">${m.text}</div>
      </div>
      <button class="icon-btn" onclick="window.deleteMemo(${idx})">🗑️</button>
    </div>
  `).join('') : '<div class="muted">暂无备忘，按回车或点击加号即可添加。</div>';
}
window.deleteMemo = (idx) => {
  const list = getMemos();
  list.splice(idx, 1);
  saveMemos(state.currentResidentId, list);
  renderMemos();
  renderTaskList();
};

function renderTaskList() {
  const items = [];
  const latest = latestStructured() || {};
  const latestText = (recordsForResident()[0]?.raw_text || '');
  const memos = getMemos();
  const activeEvents = eventsForResident().filter(e => e.status !== 'ignored');

  if (latest.systolic_bp != null && latest.diastolic_bp != null && (latest.systolic_bp >= 150 || latest.diastolic_bp >= 95)) {
    items.push({ level: 'high', meta: '体征复测', text: '加测血压，若再次≥150/95mmHg，按院内流程上报值班医生。' });
  }
  if (latest.blood_glucose != null && latest.blood_glucose >= 8.5) {
    items.push({ level: 'medium', meta: '血糖观察', text: '记录空腹或餐后血糖变化，连续异常时及时汇报。' });
  }
  if (/口干|尿少/.test(latestText)) {
    items.push({ level: 'high', meta: '补液观察', text: '关注饮水量与排尿次数，必要时联系医生评估。' });
  }
  activeEvents.forEach(ev => {
    items.push({ level: ev.risk_level === 'high' ? 'high' : 'medium', meta: '重点交接', text: ev.reason });
  });
  memos.forEach(m => items.push({ level: 'medium', meta: `${m.date} ${m.time}`, text: m.text }));
  if (!items.length) {
    items.push({ level: 'medium', meta: '常规护理', text: '按计划进行巡视、体征测量和用药记录。' });
  }
  $('taskList').innerHTML = items.map(item => `
    <div class="task-item ${item.level}">
      <div class="task-check"></div>
      <div>
        <div class="task-meta">${item.meta}</div>
        <div class="task-content">${item.text}</div>
      </div>
    </div>
  `).join('');
}


function renderShiftPreview() {
  if (!state.shiftReports.length) {
    $("shiftSummaryPreview").innerHTML = '生成后可在弹窗中查看、复制或下载。';
    return;
  }
  const latest = state.shiftReports[0];
  $("shiftSummaryPreview").innerHTML = `<div class="memo-meta">${fmtDate(latest.created_at || new Date().toISOString())}</div><div>${summaryFromReportText(latest.content)}</div>`;
}


function renderTrialStats() {
  if (!$('trialStats')) return;
  const pendingEvents = state.events.filter(e => e.status === 'pending').length;
  const shiftCount = state.shiftReports.length;
  const familyCount = state.familyReports.length;
  const today = new Date().toDateString();
  const todayRecords = state.records.filter(r => new Date(r.record_time).toDateString() === today).length;
  $('trialStats').innerHTML = `
    <div class="trial-stat"><span>在试老人</span><strong>${state.residents.length}</strong></div>
    <div class="trial-stat"><span>今日记录</span><strong>${todayRecords}</strong></div>
    <div class="trial-stat"><span>待关注事项</span><strong>${pendingEvents}</strong></div>
    <div class="trial-stat"><span>交接文档</span><strong>${shiftCount}</strong></div>
    <div class="trial-stat"><span>家属日报</span><strong>${familyCount}</strong></div>
  `;
}

function exportTrialReport() {
  const today = new Date().toLocaleString('zh-CN');
  const pendingEvents = state.events.filter(e => e.status === 'pending').length;
  const highEvents = state.events.filter(e => e.risk_level === 'high' && e.status !== 'ignored').length;
  const lines = [
    '语护通护理记录与交接试用报告',
    `导出时间：${today}`,
    '',
    '一、试用概况',
    `在试老人数量：${state.residents.length}`,
    `护理记录数量：${state.records.length}`,
    `待关注事项数量：${pendingEvents}`,
    `重点事项数量：${highEvents}`,
    `交接文档数量：${state.shiftReports.length}`,
    `家属日报数量：${state.familyReports.length}`,
    '',
    '二、老人列表',
    ...state.residents.map(r => `- ${r.name}｜${r.age}岁｜${r.room_no}｜${r.care_level}`),
    '',
    '三、最近护理记录',
    ...state.records.slice(0, 10).map(r => `- ${fmtDate(r.record_time)}｜${r.raw_text}`),
    '',
    '四、待关注事项',
    ...(state.events.length ? state.events.slice(0, 10).map(e => `- ${e.risk_level}｜${e.reason}`) : ['- 暂无']),
    '',
    '说明：本报告用于试用过程复盘，不作为医疗诊断依据。'
  ];
  const blob = new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `语护通试用报告_${dateInputValue()}.txt`;
  a.click();
  URL.revokeObjectURL(url);
}

function renderFamilyPreview() {
  const reports = familyReportsForResident();
  if (!reports.length) {
    $('familyPreview').className = 'family-preview empty';
    $('familyPreview').textContent = '尚未生成家属同步内容。点击上方按钮即可整理今日简报。';
    return;
  }
  const latest = reports[0];
  $('familyPreview').className = 'family-preview';
  $('familyPreview').innerHTML = `<div class="memo-meta">${fmtDate(latest.created_at)}</div><div>${latest.content.replace(/\n/g, '<br>')}</div>`;
}


function renderSecurityPanel() {
  const box = $('securityPanel');
  if (!box) return;
  const s = state.securityStatus || {};
  const ldp = s.personalized_ldp || {};
  const eps = ldp.epsilon_profile || {};
  box.innerHTML = `
    <div class="security-grid">
      <div><strong>家属端隔离</strong><span>${s.family_access_scope || '仅展示已确认内容'}</span></div>
      <div><strong>原始记录</strong><span>${s.family_raw_records_enabled ? '家属可查看' : '家属不可查看'}</span></div>
      <div><strong>语音大小</strong><span>单个文件不超过 ${s.max_audio_upload_mb || 20}MB</span></div>
      <div><strong>试用数据</strong><span>可由管理员清理</span></div>
      <div><strong>出站保护</strong><span>${ldp.enabled ? '已启用个性化本地扰动' : '未启用'}</span></div>
      <div><strong>保护预算</strong><span>身份${eps.identifier ?? '-'} / 健康标签${eps.health_tag ?? '-'} / 体征${eps.vital ?? '-'}</span></div>
    </div>
    <div class="notice-line">正式部署时请启用HTTPS，并确保环境变量、数据库和上传文件不进入公开仓库。外部文本整理请求会先经过本地脱敏、泛化和数值扰动处理。</div>
  `;
}

function renderNurseDashboard() {
  renderHero();
  renderTimeline();
  renderMemos();
  buildAnalysisBlocks();
  renderTaskList();
  renderFamilyPreview();
  renderShiftPreview();
  renderTrialStats();
}


function summaryFromReportText(text) {
  const clean = (text || '').replace(/\s+/g, ' ').trim();
  if (!clean) return '今日整体状态平稳，护理配合度较好。';
  return clean.length > 120 ? `${clean.slice(0, 118)}…` : clean;
}

function renderFamilyView() {
  const resident = selectedResident();
  if (!resident) return;
  $('familyAvatar').textContent = residentInitial(resident.name);
  $('familyResidentName').textContent = resident.name;
  $('familyResidentMeta').textContent = `${resident.age}岁 · ${resident.room_no}`;
  $('familyProfileTags').innerHTML = [tagHtml(`护理等级：${resident.care_level}`, 'light'), ...(resident.diseases || []).map(d => tagHtml(d, 'light'))].join('');

  const latest = latestStructured() || {};
  const reports = familyReportsForResident();
  const reportText = reports[0]?.content || recordsForResident()[0]?.raw_text || '今日整体情况平稳，护理人员会继续观察。';
  const moodText = summaryFromReportText(reportText);
  $('familyReportText').innerHTML = reportText.replace(/\n/g, '<br>');
  $('familyMoodText').textContent = moodText;
  $('familyMoodTitle').textContent = /精神|配合/.test(reportText) ? '精神不错' : '状态平稳';

  const cards = [
    { label: '血压', value: latest.systolic_bp != null ? `${latest.systolic_bp}/${latest.diastolic_bp} mmHg` : '--', time: recordsForResident()[0] ? `${fmtDate(recordsForResident()[0].record_time)}` : '暂无记录' },
    { label: '心率', value: latest.heart_rate != null ? `${latest.heart_rate} 次/分` : '--', time: recordsForResident()[0] ? `${fmtDate(recordsForResident()[0].record_time)}` : '暂无记录' },
    { label: '体温', value: latest.temperature != null ? `${latest.temperature} ℃` : '--', time: recordsForResident()[0] ? `${fmtDate(recordsForResident()[0].record_time)}` : '暂无记录' },
    { label: '血糖', value: latest.blood_glucose != null ? `${latest.blood_glucose} mmol/L` : '--', time: recordsForResident()[0] ? `${fmtDate(recordsForResident()[0].record_time)}` : '暂无记录' }
  ];
  $('familyVitals').innerHTML = cards.map(card => `
    <div class="vital-card">
      <div class="vital-label">${card.label}</div>
      <div class="vital-value">${card.value}</div>
      <div class="vital-time">${card.time}</div>
    </div>
  `).join('');
}

async function submitTextRecord() {
  const resident = selectedResident();
  if (!resident) return toast('请先选择老人');
  const rawText = buildNarrativeFromForm();
  if (!rawText || $('nursingText').value.trim() === '') return toast('请先填写观察记录');

  const recordTime = new Date(`${$('recordDate').value}T${$('recordTime').value || '00:00'}`);
  try {
    await api('/api/records/text', {
      method: 'POST',
      body: JSON.stringify({
        resident_id: resident.id,
        raw_text: rawText,
        confirm_after_ai: $('confirmAfterAi').value === 'true',
        record_time: recordTime.toISOString()
      })
    });
    toast('记录已保存');
    clearRecordForm(false);
    await reloadResidentData();
  } catch (err) {
    toast(err.message);
  }
}

function clearRecordForm(resetDateTime = true) {
  ['tempInput', 'bpInput', 'oxygenInput', 'hrInput', 'glucoseInput', 'nursingText'].forEach(id => $(id).value = '');
  if (resetDateTime) setupDefaultFormTime();
}

async function reloadAllData() {
  state.residents = await api('/api/residents');
  if (!state.residents.some(r => r.id === state.currentResidentId)) {
    state.currentResidentId = state.residents[0]?.id || null;
  }
  state.records = await api('/api/records');
  if (state.user.role !== 'family') state.events = await api('/api/abnormal-events');
  state.familyReports = await api('/api/reports/family');
  if (state.user.role !== 'family') {
    try { state.shiftReports = await api('/api/reports/shift'); } catch (_) { state.shiftReports = []; }
    try { state.securityStatus = await api('/api/security/status'); } catch (_) { state.securityStatus = null; }
    renderResidentChips();
    renderNurseDashboard();
  }
  if (state.currentView === 'family') renderFamilyView();
}

async function reloadResidentData() {
  await reloadAllData();
}

async function generateShiftReport() {
  const hours = Number($('shiftRange').value || 12);
  const end = new Date();
  const start = new Date(end.getTime() - hours * 3600 * 1000);
  try {
    const data = await api('/api/reports/shift/generate', {
      method: 'POST',
      body: JSON.stringify({ shift_name: $('shiftName').value.trim() || '白班交接', start_time: start.toISOString(), end_time: end.toISOString() })
    });
    state.shiftReports.unshift(data);
    $('shiftSummaryPreview').innerHTML = `<div class="memo-meta">${fmtDate(data.created_at || new Date().toISOString())}</div><div>${summaryFromReportText(data.content)}</div>`;
    openReportModal(`${$('shiftName').value.trim() || '白班交接'} — 交接文档`, data.content);
    toast('交接文档已生成');
  } catch (err) {
    toast(err.message);
  }
}

async function generateFamilyReport() {
  const resident = selectedResident();
  if (!resident) return;
  try {
    const data = await api('/api/reports/family/generate', {
      method: 'POST',
      body: JSON.stringify({ resident_id: resident.id, visible_to_family: $('visibleToFamily').checked })
    });
    state.familyReports.unshift(data);
    renderFamilyPreview();
    if (state.currentView === 'family') renderFamilyView();
    toast('家属同步内容已生成');
  } catch (err) {
    toast(err.message);
  }
}

async function startRecording() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    state.chunks = [];
    state.recorder = new MediaRecorder(stream);
    state.recorder.ondataavailable = e => state.chunks.push(e.data);
    state.recorder.start();
    $('recordBtn').disabled = true;
    $('stopRecordBtn').disabled = false;
    $('audioStatus').textContent = '录音中…';
  } catch (err) {
    toast(`无法访问麦克风：${err.message}`);
  }
}

function stopRecording() {
  if (!state.recorder) return;
  state.recorder.onstop = async () => {
    const resident = selectedResident();
    const blob = new Blob(state.chunks, { type: 'audio/webm' });
    const form = new FormData();
    form.append('resident_id', resident.id);
    form.append('confirm_after_ai', $('confirmAfterAi').value === 'true');
    form.append('record_time', new Date(`${$('recordDate').value}T${$('recordTime').value || '00:00'}`).toISOString());
    form.append('file', blob, 'nursing_audio.webm');
    $('audioStatus').textContent = '正在上传录音并整理内容…';
    try {
      await api('/api/records/audio', { method: 'POST', body: form });
      toast('语音记录已保存');
      await reloadResidentData();
    } catch (err) {
      toast(err.message);
    }
    $('audioStatus').textContent = '';
  };
  state.recorder.stop();
  state.recorder.stream.getTracks().forEach(t => t.stop());
  $('recordBtn').disabled = false;
  $('stopRecordBtn').disabled = true;
}

function addMemo() {
  const text = $('memoText').value.trim();
  if (!text) return;
  const list = getMemos();
  list.unshift({ date: $('memoDate').value, time: $('memoTime').value, text });
  saveMemos(state.currentResidentId, list.slice(0, 20));
  $('memoText').value = '';
  renderMemos();
  renderTaskList();
}

function openReportModal(title, content) {
  $('modalTitle').textContent = title;
  $('modalContent').textContent = content;
  $('reportModal').classList.remove('hidden');
}

function closeReportModal() {
  $('reportModal').classList.add('hidden');
}

function copyReport() {
  const content = $('modalContent').textContent;
  navigator.clipboard.writeText(content).then(() => toast('已复制到剪贴板')).catch(() => toast('复制失败，请手动复制'));
}

function downloadReport() {
  const content = $('modalContent').textContent;
  const title = $('modalTitle').textContent.replace(/\s+/g, '_');
  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${title}.txt`;
  a.click();
  URL.revokeObjectURL(url);
}

function previewFamily() {
  state.previewFamilyMode = true;
  renderFamilyView();
  showView('family');
}

function backToNurse() {
  state.previewFamilyMode = false;
  showView('nurse');
}

$('loginBtn').addEventListener('click', login);
$('submitTextBtn').addEventListener('click', submitTextRecord);
$('clearFormBtn').addEventListener('click', () => clearRecordForm(true));
$('recordBtn').addEventListener('click', startRecording);
$('stopRecordBtn').addEventListener('click', stopRecording);
$('generateShiftBtn').addEventListener('click', generateShiftReport);
$('generateFamilyBtn').addEventListener('click', generateFamilyReport);
$('buildTaskBtn').addEventListener('click', renderTaskList);
$('exportTrialBtn')?.addEventListener('click', exportTrialReport);
$('addResidentBtn')?.addEventListener('click', () => openResidentModal('create'));
$('editResidentBtn')?.addEventListener('click', () => openResidentModal('edit'));
$('closeResidentModalBtn')?.addEventListener('click', closeResidentModal);
$('saveResidentBtn')?.addEventListener('click', saveResidentInfo);
$('resetResidentFormBtn')?.addEventListener('click', resetResidentForm);
$('residentModal')?.addEventListener('click', (e) => { if (e.target.id === 'residentModal' || e.target.classList.contains('modal-backdrop')) closeResidentModal(); });
$('addMemoBtn').addEventListener('click', addMemo);
$('memoText').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); addMemo(); } });
$('refreshBtn').addEventListener('click', reloadResidentData);
$('logoutBtn').addEventListener('click', logout);
$('familyLogoutBtn').addEventListener('click', logout);
$('previewFamilyBtn').addEventListener('click', previewFamily);
$('backToNurseBtn').addEventListener('click', backToNurse);
$('closeModalBtn').addEventListener('click', closeReportModal);
$('copyReportBtn').addEventListener('click', copyReport);
$('downloadReportBtn').addEventListener('click', downloadReport);
$('reportModal').addEventListener('click', (e) => { if (e.target.id === 'reportModal' || e.target.classList.contains('modal-backdrop')) closeReportModal(); });

$('viewSecurityBtn')?.addEventListener('click', openSecurityProtocol);
$('clearTrialBtn')?.addEventListener('click', clearTrialData);
bindFamilyNav();



function buildSecurityProtocolText() {
  return [
    '数据安全与隐私保护说明',
    '',
    '1. 系统仅用于护理记录整理、班次交接辅助和家属信息同步，不作为医疗诊断依据。',
    '2. 试用阶段优先使用脱敏编号，不采集身份证号、家庭住址、银行卡号等非必要信息。',
    '3. 家属账号只能查看绑定老人且已确认的同步内容。',
    '4. 语音文件仅用于护理记录转写，试用结束后可删除。',
    '5. 正式部署应通过HTTPS访问，后端服务不直接暴露到公网。',
    '6. 环境变量、数据库、上传文件和运行日志不得提交到公开仓库。',
    '7. 导出试用材料前应对老人姓名、床位、联系方式和健康细节进行脱敏。',
    '8. 系统启用个性化本地差分隐私保护：在数据发送到外部文本整理服务前，先在本地完成身份替换、类别泛化和体征数值扰动。',
    '9. 不同字段使用不同保护强度，身份标识和健康标签保护更强，体征数据在可用范围内加入随机扰动。'
  ].join('\n');
}

async function clearTrialData() {
  if (!confirm('确认清理试用记录、交接文档、家属同步内容和上传文件？老人基础信息和账号会保留。')) return;
  try {
    await api('/api/security/trial/clear', { method: 'POST', body: JSON.stringify({}) });
    toast('试用数据已清理');
    await reloadResidentData();
  } catch (err) {
    toast(err.message);
  }
}



async function openSecurityProtocol() {
  try {
    const data = await api('/api/security/protocol');
    const lines = [data.title || '数据安全与隐私保护说明', '', ...(data.items || [])];
    openReportModal('数据安全与隐私保护说明', lines.join('\n'));
  } catch (_) {
    openReportModal('数据安全与隐私保护说明', buildSecurityProtocolText());
  }
}

function buildFamilyTrendText() {
  const records = recordsForResident();
  if (!records.length) {
    return '暂无可展示的体征记录。';
  }

  const lines = ['近期体征记录', ''];
  records.slice(0, 8).forEach((r, idx) => {
    const st = r.structured || {};
    const items = [];
    if (st.systolic_bp != null || st.diastolic_bp != null) {
      items.push(`血压：${st.systolic_bp ?? '--'}/${st.diastolic_bp ?? '--'} mmHg`);
    }
    if (st.heart_rate != null) items.push(`心率：${st.heart_rate}次/分`);
    if (st.temperature != null) items.push(`体温：${st.temperature}℃`);
    if (st.blood_glucose != null) items.push(`血糖：${st.blood_glucose}mmol/L`);

    lines.push(`${idx + 1}. ${fmtDate(r.record_time)}`);
    lines.push(items.length ? `   ${items.join('；')}` : '   本条记录暂无体征数据。');
    lines.push('');
  });

  lines.push('说明：该内容仅用于家属了解日常照护情况，具体护理安排以机构记录为准。');
  return lines.join('\n');
}

function familyMessageKey() {
  return `family_messages_${state.currentResidentId || 'default'}`;
}

function getFamilyMessages() {
  try {
    return JSON.parse(localStorage.getItem(familyMessageKey()) || '[]');
  } catch (_) {
    return [];
  }
}

function buildFamilyMessageText() {
  const list = getFamilyMessages();
  if (!list.length) {
    return '暂无留言。家属如需沟通，可通过电话联系护理人员。';
  }
  return ['家属留言记录', '', ...list.map((m, idx) => `${idx + 1}. ${m.time}\n   ${m.text}`)].join('\n');
}

function addFamilyMessage() {
  const text = prompt('请输入留言内容：');
  if (!text || !text.trim()) {
    openReportModal('留言', buildFamilyMessageText());
    return;
  }
  const list = getFamilyMessages();
  list.unshift({ time: fmtDate(new Date().toISOString()), text: text.trim() });
  localStorage.setItem(familyMessageKey(), JSON.stringify(list.slice(0, 20)));
  openReportModal('留言', buildFamilyMessageText());
}

function buildFamilyProfileText() {
  const resident = selectedResident();
  if (!resident) return '暂无绑定老人信息。';

  return [
    '我的绑定信息',
    '',
    `绑定老人：${resident.name}`,
    `年龄：${resident.age}岁`,
    `床位：${resident.room_no}`,
    `护理等级：${resident.care_level}`,
    `基础标签：${(resident.diseases || []).join('、') || '暂无'}`,
    '',
    '隐私说明：',
    '家属端仅展示绑定老人的已确认内容，不展示其他老人信息、内部交接记录和未确认护理记录。'
  ].join('\n');
}

function showFamilyHomePanel() {
  renderFamilyView();
  toast('已返回首页');
}

function bindFamilyNav() {
  const nav = document.getElementById('familyNav') || document.querySelector('.family-nav');
  if (!nav || nav.dataset.bound === '1') return;
  nav.dataset.bound = '1';

  nav.addEventListener('click', (event) => {
    const item = event.target.closest('button, span');
    if (!item || !nav.contains(item)) return;

    nav.querySelectorAll('button, span').forEach(x => x.classList.remove('active'));
    item.classList.add('active');

    const tab = item.dataset.tab || item.textContent.trim();
    if (tab === 'home' || tab === '首页') {
      showFamilyHomePanel();
    } else if (tab === 'trend' || tab === '趋势') {
      openReportModal('体征趋势', buildFamilyTrendText());
    } else if (tab === 'message' || tab === '留言') {
      addFamilyMessage();
    } else if (tab === 'profile' || tab === '我的') {
      openReportModal('我的', buildFamilyProfileText());
    }
  });
}


if (state.token && state.user) {
  initData().catch(err => {
    toast(err.message);
    logout();
  });
} else {
  showLogin();
}

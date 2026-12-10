(function () {
  'use strict';

  const ROOM_STATUSES = ['清扫完成，未质检', '可入住', '维修中', '质检不通过', '清扫完成，质检通过'];
  const CATEGORIES = ['入住规则', '押金标准', '退房时间', '房型说明', '报销相关FAQ'];
  const TITLES = {
    rooms: '房态看板', orders: '入住与退房工单', logs: '值班日志', chat: '智能问答', admin: '问答管理'
  };

  const state = {
    user: null, rooms: [], logs: [], checkinRequests: [], documents: [], history: [], reviews: [],
    roomFilter: 'all', roomSearch: '', orderType: 'all', orderSearch: '', logSearch: '',
    modalAction: null, busy: false, config: null, authMode: 'login'
  };
  const MAX_QUESTION_LENGTH = 500;

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  async function api(path, method, body, form) {
    const options = { method: method || 'GET', credentials: 'same-origin', headers: {} };
    if (form) {
      options.body = body;
    } else if (body !== undefined) {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch('/api' + path, options);
    } catch (e) {
      throw new Error('无法连接酒店服务，请检查网络');
    }
    let data = null;
    try { data = await res.json(); } catch (e) { /* empty */ }
    if (res.status === 401 && state.user) {
      showLogin();
      throw new Error('登录已过期，请重新登录');
    }
    if (!res.ok) throw new Error((data && data.detail) || ('操作失败（' + res.status + '）'));
    return data;
  }

  function fmtDate(v, withTime) {
    if (!v) return '—';
    // 后端 created_at 存的是「秒级」Unix 时间戳（如 1795088807.47）。
    // 秒级值小于 1e11，若直接传给 new Date() 会被当成毫秒解析而回退到 1970 年，
    // 因此需换算成毫秒；毫秒级（13 位）时间戳直接使用；
    // 已是 "YYYY-MM-DD HH:mm:ss" 等可读字符串的，保持原有解析方式不变。
    const n = Number(v);
    const d = Number.isFinite(n) && n > 0
      ? new Date(n > 1e11 ? n : n * 1000)
      : new Date(v);
    if (isNaN(d.getTime())) return String(v);
    const p = (num) => String(num).padStart(2, '0');
    const base = d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
    return withTime ? base + ' ' + p(d.getHours()) + ':' + p(d.getMinutes()) : base;
  }

  function toast(msg, type) {
    const el = document.createElement('div');
    el.className = 'toast ' + (type || '');
    el.innerHTML = '<span>' + esc(msg) + '</span>';
    $('#toastWrap').appendChild(el);
    setTimeout(() => {
      el.style.opacity = '0';
      setTimeout(() => el.remove(), 260);
    }, 3200);
  }

  function showLoading(show) { $('#loadingMask').classList.toggle('hidden', !show); }

  function isAdmin() { return state.user && state.user.role === 'admin'; }

  function setAuthMode(mode) {
    state.authMode = mode;
    const register = mode === 'register';
    $('#authTitle').textContent = register ? '注册普通用户' : '账号登录';
    $('#authSubtitle').textContent = register ? '设置你的账号与密码，注册后即可登录' : '请输入你的账号与密码';
    $('#authSubmit').textContent = register ? '注 册 账 号' : '登 录 系 统';
    $('#authSwitchText').textContent = register ? '已有账号？' : '还没有账号？';
    $('#authSwitchBtn').textContent = register ? '返回登录' : '注册普通用户';
    $('#confirmRow').classList.toggle('hidden', !register);
    $('#demoAccounts').classList.toggle('hidden', register);
    $('#confirmInput').required = register;
    $('#loginError').textContent = '';
    $('#loginError').style.color = '';
  }

  function showLogin() {
    state.user = null;
    $('#appView').classList.add('hidden');
    $('#loginView').classList.remove('hidden');
    $('#loginError').textContent = '';
    $('#loginError').style.color = '';
    $('#passwordInput').value = '';
    $('#confirmInput').value = '';
    setAuthMode('login');
  }

  function applyRoleUI() {
    const admin = isAdmin();
    $$('[data-admin]').forEach(el => el.classList.toggle('hidden', !admin));
    $('#userName').textContent = admin ? '管理员' : '住客服务';
    $('#userRoleText').textContent = admin ? '管理员' : '普通用户';
    $('#userAvatar').textContent = admin ? '管' : '住';
    $('#userAvatar').style.background = admin ? 'var(--primary)' : 'var(--purple)';
  }

  function switchPage(page) {
    // 普通用户与管理员均可访问原有业务页面与智能问答；仅问答管理后台限管理员
    const allowed = ['rooms', 'orders', 'logs', 'chat'];
    if (!isAdmin() && !allowed.includes(page)) return;
    $$('.nav-item[data-page]').forEach(n => n.classList.toggle('active', n.dataset.page === page));
    $$('.page').forEach(p => p.classList.toggle('active', p.id === 'page-' + page));
    $('#breadcrumbCurrent').textContent = TITLES[page] || '';
    $('.sidebar').classList.remove('open');
    if (page === 'chat' && $('#chatMessages').children.length === 0) addWelcome();
  }

  async function loadAll() {
    showLoading(true);
    try {
      const [roomRes, logRes, checkinRes] = await Promise.all([
        api('/rooms'), api('/logs'), api('/checkin-requests')
      ]);
      state.rooms = (roomRes.rooms || []).map(r => ({
        id: r[0], room_no: String(r[1]), status: r[2] || '', remark: r[3] || '',
        floor: parseInt(String(r[1]).charAt(0), 10) || 1
      }));
      state.logs = (logRes.logs || []).map(l => ({
        id: l[0], operator: l[1] || 'system', content: l[2] || '', create_time: l[3]
      })).sort((a, b) => (b.create_time || 0) - (a.create_time || 0));
      state.checkinRequests = checkinRes.requests || [];
      renderRooms(); renderOrders(); renderLogs();
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      showLoading(false);
    }
  }

  function canCheckin(status) {
    const s = status || '';
    if (s.includes('维修')) return { ok: false, reason: '维修中，暂不可入住，需工程处理' };
    if (s.includes('可入住') || (s.includes('清扫完成') && s.includes('质检通过'))) {
      return { ok: true, reason: '清扫完成且质检通过，可办理入住' };
    }
    if (s.includes('清扫完成') && s.includes('未质检')) {
      return { ok: false, reason: '仅完成清扫尚未质检，需质检复查' };
    }
    if (s.includes('质检不通过')) return { ok: false, reason: '质检不通过，需重新清扫并复查' };
    return { ok: false, reason: '房态需人工核查后再办理' };
  }

  function statusKind(status) {
    const s = status || '';
    if (s.includes('维修')) return 'maintenance';
    if (s.includes('可入住') || s.includes('质检通过')) return 'available';
    if (s.includes('未质检') || s.includes('清扫完成')) return 'cleaning';
    return 'other';
  }

  function renderKPI() {
    const total = state.rooms.length;
    const count = (k) => state.rooms.filter(r => statusKind(r.status) === k).length;
    const available = count('available');
    const rate = total ? Math.round(available / total * 100) : 0;
    const cards = [
      { label: '客房总数', value: total, sub: '当前在管客房', color: '#64748b' },
      { label: '可入住', value: available, sub: '清扫完成且质检通过', color: '#16a34a' },
      { label: '清扫 / 待质检', value: count('cleaning'), sub: '尚未通过质检', color: '#ea580c' },
      { label: '维修中', value: count('maintenance'), sub: '暂不可入住', color: '#dc2626' },
      { label: '其他房态', value: count('other'), sub: '需人工核查', color: '#64748b' },
      { label: '可入住率', value: rate, unit: '%', sub: '按当前房态统计', color: '#7c3aed' }
    ];
    $('#kpiGrid').innerHTML = cards.map(c => `
      <div class="kpi-card" style="--accent:${c.color}">
        <div class="kpi-label"><i class="kpi-dot"></i>${c.label}</div>
        <div class="kpi-value">${c.value}${c.unit ? '<small>' + c.unit + '</small>' : ''}</div>
        <div class="kpi-sub">${c.sub}</div>
      </div>`).join('');
  }

  function renderRooms() {
    renderKPI();
    const list = state.rooms.filter(r => {
      const okStatus = state.roomFilter === 'all' || statusKind(r.status) === state.roomFilter;
      const q = state.roomSearch.toLowerCase();
      const okSearch = !q || (r.room_no + r.status + r.remark).toLowerCase().includes(q);
      return okStatus && okSearch;
    });
    $('#roomCountText').textContent = list.length + ' 间';
    $('#roomEmpty').classList.toggle('hidden', list.length > 0);
    const floors = [...new Set(list.map(r => r.floor))].sort((a, b) => a - b);
    $('#roomGrid').innerHTML = floors.map(f => `
      <div class="floor-group">
        <div class="floor-label">${f} 楼 · 共 ${list.filter(r => r.floor === f).length} 间</div>
        <div class="room-grid">${list.filter(r => r.floor === f).map(roomCard).join('')}</div>
      </div>`).join('');
    $$('#roomGrid [data-act]').forEach(btn => btn.addEventListener('click', () => {
      const room = state.rooms.find(r => r.id === Number(btn.dataset.id));
      if (room) handleRoomAction(btn.dataset.act, room);
    }));
  }

  function roomCard(r) {
    const k = statusKind(r.status);
    const cls = k === 'available' ? 'st-available' : k === 'cleaning' ? 'st-cleaning' : k === 'maintenance' ? 'st-maintenance' : 'st-available';
    const verdict = canCheckin(r.status);
    return `<div class="room-card s-${k}">
      <div class="room-top">
        <div><div class="room-no">${esc(r.room_no)}</div><div class="room-type">客房 · ${r.floor} 楼</div></div>
        <span class="status-pill ${cls}">${esc(r.status)}</span>
      </div>
      <div class="room-info">
        <div class="info-row"><span>入住判定：${verdict.ok ? '符合条件' : '暂不符合条件'}</span></div>
        <div class="info-row"><span>${esc(verdict.reason)}</span></div>
      </div>
      ${r.remark ? '<div class="room-note">备注：' + esc(r.remark) + '</div>' : ''}
      ${isAdmin() ? `<div class="room-actions">
        <button class="btn btn-primary btn-sm" data-act="verify" data-id="${r.id}" type="button">入住校验</button>
        <button class="btn btn-outline btn-sm" data-act="edit" data-id="${r.id}" type="button">更新房态</button>
      </div>` : ''}
    </div>`;
  }

  function handleRoomAction(act, room) {
    if (act === 'verify') verifyCheckin(room);
    else if (act === 'edit') openStatusEdit(room);
  }

  async function verifyCheckin(room) {
    const verdict = canCheckin(room.status);
    openModal('入住校验 · ' + room.room_no, [
      { key: 'detail', type: 'html', full: true, html: `
        <div style="line-height:2">
          <div><b>房间：</b>${esc(room.room_no)}（${room.floor} 楼）</div>
          <div><b>当前房态：</b>${esc(room.status)}</div>
          <div><b>是否可入住：</b>${verdict.ok ? '符合条件' : '暂不符合条件'}</div>
          <div><b>判定说明：</b>${esc(verdict.reason)}</div>
          <div><b>人工闸门：</b>系统只给建议；需前台复核勾选下面确认项，异常房间才会生成质检复查工单。</div>
        </div>` },
      { key: 'confirm', label: '我已人工复核以上房态并确认处理', type: 'checkbox', full: true, value: false },
      { key: 'note', label: '复核备注（可选）', type: 'text', full: true, value: '', placeholder: '如：已电话联系保洁主管' }
    ], async (v) => {
      if (!v.confirm) { toast('请先勾选人工复核确认', 'error'); return false; }
      try {
        const res = await api('/room/' + room.id + '/checkin-verify', 'POST', {
          confirm: true, note: v.note || ''
        });
        await loadAll();
        openModal('校验结果 · ' + room.room_no, [
          { key: 'result', type: 'html', full: true, html: `
            <div style="line-height:2">
              <div><b>房间：</b>${esc(res.room_no)}</div>
              <div><b>判定：</b>${res.ok ? '符合条件' : '暂不符合条件'}</div>
              <div><b>说明：</b>${esc(res.reason)}</div>
              <div><b>处理：</b>${esc(res.handled)}</div>
              <div><b>人工复核：</b>${res.confirmed ? '已确认（操作留痕）' : '未确认'}</div>
            </div>` }
        ], null, true);
        toast('已记录人工复核结果', 'success');
        return true;
      } catch (e) { toast(e.message, 'error'); return false; }
    });
  }

  function openStatusEdit(room) {
    openModal('更新房态 · ' + room.room_no, [
      { key: 'status', label: '房态', type: 'select', value: ROOM_STATUSES.includes(room.status) ? room.status : ROOM_STATUSES[0], options: ROOM_STATUSES.map(v => ({ value: v, label: v })) },
      { key: 'remark', label: '备注', type: 'text', full: true, value: room.remark, placeholder: '如：水管故障 / 已质检通过' }
    ], async (v) => {
      try {
        await api('/room/' + room.id + '/status', 'PUT', { status: v.status, remark: v.remark || '' });
        await loadAll();
        toast('房态已更新', 'success');
        return true;
      } catch (e) { toast(e.message, 'error'); return false; }
    });
  }

  function orderEntries() {
    const fromLogs = state.logs.map(l => {
      const isOrder = /工单/.test(l.content);
      const m = l.content.match(/工单\s*(\d+)/);
      return {
        id: l.id, no: m ? 'WO-' + String(m[1]).padStart(4, '0') : 'LOG-' + l.id,
        type: isOrder ? 'workorder' : 'room',
        typeLabel: isOrder ? '工单创建' : '房态变更',
        operator: l.operator, content: l.content, time: l.create_time
      };
    }).filter(e => /工单|状态更新|房态/.test(e.content));
    const fromRequests = (state.checkinRequests || []).map(r => ({
      id: 'cr-' + r.id,
      no: 'CR-' + String(r.id).padStart(4, '0'),
      type: 'workorder',
      typeLabel: '入住申请',
      operator: r.applicant || '—',
      content: '入住申请｜客人 ' + r.guest_name + '｜电话 ' + r.phone
        + '｜房间 ' + r.room_no + '｜入住 ' + r.checkin_date + '｜退房 ' + r.checkout_date,
      time: r.created_at
    }));
    return fromLogs.concat(fromRequests)
      .sort((a, b) => (Number(b.time) || 0) - (Number(a.time) || 0));
  }

  function renderOrders() {
    const list = orderEntries().filter(e => {
      const okType = state.orderType === 'all' || e.type === state.orderType;
      const q = state.orderSearch.toLowerCase();
      return okType && (!q || (e.no + e.operator + e.content).toLowerCase().includes(q));
    });
    $('#orderCountText').textContent = list.length + ' 条';
    $('#orderEmpty').classList.toggle('hidden', list.length > 0);
    $('#orderTableBody').innerHTML = list.map(e => `<tr>
      <td>${esc(e.no)}</td>
      <td><span class="type-tag ${e.type === 'workorder' ? 'type-checkin' : 'type-checkout'}"><i></i>${e.typeLabel}</span></td>
      <td>${esc(e.operator)}</td>
      <td style="white-space:normal;max-width:420px">${esc(e.content)}</td>
      <td>${fmtDate(e.time, true)}</td>
      <td class="align-right"><button class="link-btn" data-order="${e.id}" type="button">详情</button></td>
    </tr>`).join('');
    $$('#orderTableBody [data-order]').forEach(b => b.addEventListener('click', () => {
      const e = list.find(x => String(x.id) === String(b.dataset.order));
      if (!e) return;
      openModal('记录详情 · ' + e.no, [
        { key: 'd', type: 'html', full: true, html: `
          <div style="line-height:2">
            <div><b>编号：</b>${esc(e.no)}</div>
            <div><b>类型：</b>${e.typeLabel}</div>
            <div><b>操作人：</b>${esc(e.operator)}</div>
            <div><b>内容：</b>${esc(e.content)}</div>
            <div><b>时间：</b>${fmtDate(e.time, true)}</div>
          </div>` }
      ], null, true);
    }));
  }

  function openCheckinRequest() {
    openModal('新建入住申请', [
      { key: 'guest_name', label: '客人姓名', type: 'text', required: true, value: '', placeholder: '如：张三' },
      { key: 'phone', label: '联系电话', type: 'tel', required: true, value: '', placeholder: '如：13800138000' },
      { key: 'checkin_date', label: '入住日期', type: 'date', required: true, value: '' },
      { key: 'checkout_date', label: '退房日期', type: 'date', required: true, value: '' },
      { key: 'room_no', label: '房间号', type: 'text', required: true, value: '', placeholder: '如：401' }
    ], async (v) => {
      const required = [
        ['guest_name', '客人姓名'], ['phone', '联系电话'],
        ['checkin_date', '入住日期'], ['checkout_date', '退房日期'], ['room_no', '房间号']
      ];
      for (const pair of required) {
        if (!v[pair[0]] || !String(v[pair[0]]).trim()) {
          toast('请填写' + pair[1], 'error');
          return false;
        }
      }
      if (v.checkout_date < v.checkin_date) {
        toast('退房日期不能早于入住日期', 'error');
        return false;
      }
      try {
        await api('/checkin-request', 'POST', v);
        await loadAll();
        toast('入住申请已提交，工单已生成', 'success');
        return true;
      } catch (e) { toast(e.message, 'error'); return false; }
    });
  }

  function openNewOrder() {
    openModal('新建工单', [
      { key: 'room_id', label: '客房', type: 'select', required: true, value: '', options: state.rooms.map(r => ({ value: r.id, label: r.room_no + ' · ' + r.status })) },
      { key: 'wtype', label: '工单类型', type: 'select', value: '入住', options: ['入住', '退房', '质检复查'].map(v => ({ value: v, label: v })) },
      { key: 'result', label: '说明 / 结果', type: 'text', full: true, value: '', placeholder: '如：客人已办理入住，发放房卡' }
    ], async (v) => {
      try {
        const res = await api('/workorder', 'POST', {
          room_id: Number(v.room_id), wtype: v.wtype, result: v.result || ''
        });
        await loadAll();
        toast('工单已创建，编号 ' + res.workorder_id, 'success');
        return true;
      } catch (e) { toast(e.message, 'error'); return false; }
    });
  }

  function renderLogs() {
    const q = state.logSearch.toLowerCase();
    const list = state.logs.filter(l => !q || (l.operator + l.content).toLowerCase().includes(q));
    $('#logCountText').textContent = list.length + ' 条';
    $('#logEmpty').classList.toggle('hidden', list.length > 0);
    $('#logList').innerHTML = list.map(l => `<div class="log-item">
      <div class="log-head">
        <span class="log-avatar">${esc(l.operator.slice(0, 1).toUpperCase())}</span>
        <div><div class="log-author">${esc(l.operator)}</div><div class="log-meta">值班记录</div></div>
      </div>
      <div class="log-title">${esc(l.content)}</div>
      <div class="log-time">记录于 ${fmtDate(l.create_time, true)}</div>
    </div>`).join('');
  }

  function openNewLog() {
    openModal('写值班日志', [
      { key: 'content', label: '日志内容', type: 'textarea', full: true, required: true, value: '', placeholder: '记录交接、巡检或重要事项' }
    ], async (v) => {
      try {
        await api('/log', 'POST', { content: v.content });
        await loadAll();
        toast('日志已保存', 'success');
        return true;
      } catch (e) { toast(e.message, 'error'); return false; }
    });
  }

  function addWelcome() {
    const box = document.createElement('div');
    box.className = 'msg';
    box.innerHTML = '<div class="msg-avatar">山</div><div><div class="msg-bubble">您好，我是山海旅居智能助手。您可以咨询入住条件、押金、退房、房型或报销等问题。</div></div>';
    $('#chatMessages').appendChild(box);
  }

  function appendMessage(role, content, sources, meta, needReview) {
    const box = document.createElement('div');
    box.className = 'msg ' + (role === 'user' ? 'user' : 'assistant');
    const src = (sources || []).length ? '<div class="msg-sources">参考：' + sources.map(s => '《' + esc(s) + '》').join('、') + '</div>' : '';
    const review = needReview ? '<span class="msg-flag">需人工复核</span>' : '';
    let evidence = '';
    if (meta && meta.request_id) {
      evidence = '<div class="msg-evidence">' + esc(meta.provider || '-') +
        ' · ' + esc(meta.model || '-') +
        ' · 耗时 ' + (Number(meta.elapsed_ms || 0) / 1000).toFixed(2) + 's' +
        ' · ' + esc(meta.time || '') +
        ' · 编号 ' + esc(meta.request_id) + '</div>';
    }
    box.innerHTML = '<div class="msg-avatar">' + (role === 'user' ? '住' : '山') + '</div><div><div class="msg-bubble">' + esc(content) + '</div>' + review + src + evidence + '</div>';
    $('#chatMessages').appendChild(box);
    $('#chatMessages').scrollTop = $('#chatMessages').scrollHeight;
  }

  async function askQuestion(text) {
    const question = String(text || $('#questionInput').value || '').replace(/\s+/g, ' ').trim();
    if (!question || state.busy) return;
    if (question.length > MAX_QUESTION_LENGTH) {
      toast('问题过长，请精简到 ' + MAX_QUESTION_LENGTH + ' 字以内', 'error');
      return;
    }
    state.busy = true;
    $('#sendBtn').disabled = true;
    $('#sendBtn').textContent = '回答中…';
    $('#questionInput').value = '';
    const started = performance.now();
    appendMessage('user', question);
    try {
      const res = await api('/ask', 'POST', { question });
      const meta = Object.assign({}, res.meta || {});
      if (!meta.elapsed_ms) meta.elapsed_ms = Math.round(performance.now() - started);
      appendMessage('assistant', res.answer, res.sources, meta, res.need_review);
    } catch (e) {
      appendMessage('assistant', e.message, [], null, true);
    } finally {
      state.busy = false;
      $('#sendBtn').disabled = false;
      $('#sendBtn').textContent = '发送';
      $('#questionInput').focus();
    }
  }

  async function showCallEvidence() {
    try {
      const res = await api('/admin/llm-calls');
      const calls = (res.calls || []).slice(0, 20);
      const html = calls.length
        ? '<div class="evidence-list">' + calls.map(c =>
            '<div class="evidence-item"><b>' + esc(c.time) + '</b> · ' + esc(c.request_id) +
            ' · ' + esc(c.provider) + ' / ' + esc(c.model) + ' · ' + (Number(c.elapsed_ms) / 1000).toFixed(2) + 's' +
            ' · ' + esc(c.status) + '<div class="evidence-q">问：' + esc(c.question) + '</div>' +
            '<div class="evidence-q">答：' + esc(c.answer) + '</div></div>'
          ).join('') + '</div>'
        : '<p>暂无调用记录。请先提问一次，再打开本页查看证据。</p>';
      openModal('模型调用证据（最近 20 条）', [
        { key: 'list', type: 'html', full: true, html: html }
      ], null, true);
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  function openModal(title, fields, onSave, readOnly) {
    $('#modalTitle').textContent = title;
    state.modalAction = onSave;
    $('#modalBody').innerHTML = '<div class="form-grid">' + fields.map(f => {
      if (f.type === 'html') return '<div class="form-item full">' + f.html + '</div>';
      const id = 'fld_' + f.key;
      let control;
      if (f.type === 'select') {
        control = '<select id="' + id + '">' + (f.options || []).map(o => '<option value="' + esc(o.value) + '"' + (String(o.value) === String(f.value) ? ' selected' : '') + '>' + esc(o.label) + '</option>').join('') + '</select>';
      } else if (f.type === 'checkbox') {
        control = '<label class="checkbox-line"><input id="' + id + '" type="checkbox"' + (f.value ? ' checked' : '') + '> ' + esc(f.checkLabel || '') + '</label>';
      } else if (f.type === 'textarea') {
        control = '<textarea id="' + id + '" placeholder="' + esc(f.placeholder || '') + '">' + esc(f.value || '') + '</textarea>';
      } else {
        control = '<input id="' + id + '" type="' + f.type + '" value="' + esc(f.value || '') + '" placeholder="' + esc(f.placeholder || '') + '">';
      }
      return '<div class="form-item' + (f.full ? ' full' : '') + '"><label for="' + id + '">' + esc(f.label) + (f.required ? ' *' : '') + '</label>' + control + '</div>';
    }).join('') + '</div>';
    $('#modalSave').classList.toggle('hidden', !!readOnly);
    $('#modalCancel').textContent = readOnly ? '关闭' : '取消';
    $('#modalOverlay').classList.remove('hidden');
  }

  function closeModal() { $('#modalOverlay').classList.add('hidden'); state.modalAction = null; }

  async function loadDocuments() {
    const res = await api('/admin/documents');
    state.documents = res.documents || [];
    renderDocuments();
  }

  function renderDocuments() {
    const list = state.documents;
    $('#docCountText').textContent = list.length + ' 份';
    $('#docEmpty').classList.toggle('hidden', list.length > 0);
    $('#docTableBody').innerHTML = list.map(d => `<tr>
      <td>${esc(d.title)}</td><td>${esc(d.category)}</td><td>${esc(d.version)}</td>
      <td>${d.status === 'approved' ? '已收录' : '已停用'}</td><td>${fmtDate(d.updated_at, true)}</td>
      <td class="align-right"><button class="link-btn" data-doc="${d.id}" type="button">编辑</button></td>
    </tr>`).join('');
    $$('#docTableBody [data-doc]').forEach(b => b.addEventListener('click', async () => {
      const doc = state.documents.find(d => d.id === Number(b.dataset.doc));
      if (!doc) return;
      try {
        const full = await api('/admin/documents/' + doc.id);
        openModal('编辑文档 · ' + full.title, [
          { key: 'title', label: '标题', type: 'text', value: full.title },
          { key: 'category', label: '业务分类', type: 'select', value: full.category, options: CATEGORIES.map(v => ({ value: v, label: v })) },
          { key: 'version', label: '版本', type: 'text', value: full.version },
          { key: 'content', label: '正文', type: 'textarea', full: true, value: full.content },
          { key: 'status', label: '状态', type: 'select', value: full.status, options: [{ value: 'approved', label: '已收录' }, { value: 'disabled', label: '已停用' }] }
        ], async (v) => {
          try {
            await api('/admin/documents/' + doc.id, 'PUT', v);
            await loadDocuments();
            toast('文档已保存', 'success');
            return true;
          } catch (e) { toast(e.message, 'error'); return false; }
        });
      } catch (e) { toast(e.message, 'error'); }
    }));
  }

  async function loadHistory() {
    const status = $('#historyFilter').value;
    const res = await api('/admin/history' + (status ? '?review_status=' + encodeURIComponent(status) : ''));
    state.history = res.history || [];
    renderHistory();
  }

  function renderHistory() {
    const list = state.history;
    $('#historyEmpty').classList.toggle('hidden', list.length > 0);
    const statusText = { pending: '待审核', approved: '已通过', rejected: '已退回', none: '正常' };
    $('#historyTableBody').innerHTML = list.map(h => `<tr>
      <td>${esc(h.username)}</td><td style="max-width:260px">${esc(h.question)}</td>
      <td style="max-width:360px;white-space:normal">${esc(h.answer)}</td>
      <td>${(h.sources || []).map(s => esc(s)).join('、') || '—'}</td>
      <td>${statusText[h.review_status] || esc(h.review_status)}</td><td>${fmtDate(h.created_at, true)}</td>
    </tr>`).join('');
  }

  async function loadReview() {
    const res = await api('/admin/history?review_status=pending');
    state.reviews = res.history || [];
    renderReview();
  }

  function renderReview() {
    const list = state.reviews;
    $('#reviewEmpty').classList.toggle('hidden', list.length > 0);
    $('#reviewList').innerHTML = list.map(h => `<div class="review-card" data-review="${h.id}">
      <div class="review-q">${esc(h.question)}</div>
      <div class="review-a">${esc(h.answer)}</div>
      <div class="review-meta">咨询人：${esc(h.username)} · 参考资料：${(h.sources || []).map(s => esc(s)).join('、') || '无'} · ${fmtDate(h.created_at, true)}</div>
      <div class="form-grid">
        <div class="form-item"><label>审核结论</label><select data-field="decision"><option value="approve">通过</option><option value="correct">修正后通过</option><option value="reject">退回</option></select></div>
        <div class="form-item"><label>归入正式 FAQ 的标题</label><input data-field="faq_title" type="text" placeholder="留空则不沉淀"></div>
        <div class="form-item full"><label>修正回答 / 审核说明</label><textarea data-field="answer" placeholder="可填写修正后的回答或审核说明">${esc(h.answer)}</textarea></div>
        <div class="form-item full"><button class="btn btn-primary" data-review-save="${h.id}" type="button">提交审核</button></div>
      </div>
    </div>`).join('');
    $$('#reviewList [data-review-save]').forEach(b => b.addEventListener('click', async () => {
      const card = b.closest('[data-review]');
      const val = (k) => card.querySelector('[data-field="' + k + '"]').value.trim();
      const faqTitle = val('faq_title');
      try {
        await api('/admin/review/' + b.dataset.reviewSave, 'POST', {
          decision: val('decision'),
          answer: val('answer'),
          note: faqTitle,
          create_faq: !!faqTitle
        });
        await loadReview();
        toast('审核已提交', 'success');
      } catch (e) { toast(e.message, 'error'); }
    }));
  }

  function initEvents() {
    $('#togglePwd').addEventListener('click', () => {
      const input = $('#passwordInput');
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      $('#togglePwd').textContent = show ? '隐藏' : '显示';
    });

    $$('.demo-account').forEach(btn => btn.addEventListener('click', () => {
      $('#usernameInput').value = btn.dataset.user;
      $('#passwordInput').value = btn.dataset.pass;
      $('#loginError').textContent = '';
    }));

    $('#authSwitchBtn').addEventListener('click', () => setAuthMode(state.authMode === 'login' ? 'register' : 'login'));

    $('#loginForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      $('#loginError').textContent = '';
      const username = $('#usernameInput').value.trim();
      const password = $('#passwordInput').value;
      try {
        if (state.authMode === 'register') {
          if (password !== $('#confirmInput').value) {
            $('#loginError').textContent = '两次输入的密码不一致';
            return;
          }
          await api('/register', 'POST', { username, password });
          setAuthMode('login');
          $('#passwordInput').value = '';
          $('#confirmInput').value = '';
          $('#usernameInput').value = username;
          $('#loginError').textContent = '注册成功，请用自己的账号密码登录';
          $('#loginError').style.color = 'var(--green)';
          return;
        }
        $('#loginError').style.color = '';
        await api('/login', 'POST', {
          username,
          password
        });
        state.user = await api('/me');
        $('#loginView').classList.add('hidden');
        $('#appView').classList.remove('hidden');
        applyRoleUI();
        $('#chatMessages').innerHTML = '';
        await loadAll();
        if (isAdmin()) await loadDocuments();
        switchPage('rooms');
      } catch (err) {
        $('#loginError').textContent = err.message;
      }
    });

    $('#logoutBtn').addEventListener('click', async () => {
      try { await api('/logout', 'POST'); } catch (e) { /* ignore */ }
      showLogin();
    });

    $$('.nav-item[data-page]').forEach(n => n.addEventListener('click', () => switchPage(n.dataset.page)));
    $('#mobileMenuBtn').addEventListener('click', () => $('.sidebar').classList.toggle('open'));
    $$('[data-refresh]').forEach(b => b.addEventListener('click', loadAll));
    $('#addRoomBtn').addEventListener('click', () => openModal('新增客房', [
      { key: 'room_no', label: '房号', type: 'text', required: true, value: '', placeholder: '如：305' },
      { key: 'status', label: '初始房态', type: 'select', value: ROOM_STATUSES[0], options: ROOM_STATUSES.map(v => ({ value: v, label: v })) },
      { key: 'remark', label: '备注', type: 'text', full: true, value: '' }
    ], async (v) => {
      try {
        await api('/room', 'POST', v);
        await loadAll();
        toast('客房已新增', 'success');
        return true;
      } catch (e) { toast(e.message, 'error'); return false; }
    }));
    $('#addCheckinBtn').addEventListener('click', openCheckinRequest);
    $('#addOrderBtn').addEventListener('click', openNewOrder);
    $('#addLogBtn').addEventListener('click', openNewLog);

    $('#modalClose').addEventListener('click', closeModal);
    $('#modalCancel').addEventListener('click', closeModal);
    $('#modalOverlay').addEventListener('click', (e) => { if (e.target === $('#modalOverlay')) closeModal(); });
    $('#modalSave').addEventListener('click', async () => {
      const fn = state.modalAction;
      if (!fn) return;
      const values = {};
      $$('#modalBody [id^="fld_"]').forEach(el => {
        values[el.id.slice(4)] = el.type === 'checkbox' ? el.checked : el.value.trim();
      });
      $('#modalSave').disabled = true;
      try { const ok = await fn(values); if (ok !== false) closeModal(); }
      finally { $('#modalSave').disabled = false; }
    });

    $$('#statusFilter button').forEach(b => b.addEventListener('click', () => {
      $$('#statusFilter button').forEach(x => x.classList.toggle('active', x === b));
      state.roomFilter = b.dataset.status;
      renderRooms();
    }));
    $('#roomSearch').addEventListener('input', (e) => { state.roomSearch = e.target.value; renderRooms(); });
    $$('#orderTypeFilter button').forEach(b => b.addEventListener('click', () => {
      $$('#orderTypeFilter button').forEach(x => x.classList.toggle('active', x === b));
      state.orderType = b.dataset.type;
      renderOrders();
    }));
    $('#orderSearch').addEventListener('input', (e) => { state.orderSearch = e.target.value; renderOrders(); });
    $('#logSearch').addEventListener('input', (e) => { state.logSearch = e.target.value; renderLogs(); });

    $('#chatForm').addEventListener('submit', (e) => { e.preventDefault(); askQuestion(); });
    $$('.quick-q').forEach(b => b.addEventListener('click', () => askQuestion(b.textContent.trim())));
    const evidenceBtn = $('#evidenceBtn');
    if (evidenceBtn) evidenceBtn.addEventListener('click', showCallEvidence);

    $('#uploadCategory').innerHTML = CATEGORIES.map(c => '<option value="' + esc(c) + '">' + esc(c) + '</option>').join('');
    $('#uploadForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const file = $('#uploadFile').files[0];
      if (!file) { toast('请选择文档', 'error'); return; }
      const form = new FormData();
      form.append('file', file);
      form.append('category', $('#uploadCategory').value);
      form.append('title', $('#uploadTitle').value.trim());
      form.append('version', $('#uploadVersion').value.trim() || '1.0');
      showLoading(true);
      try {
        await api('/admin/documents', 'POST', form, true);
        $('#uploadForm').reset();
        $('#uploadVersion').value = '1.0';
        await loadDocuments();
        toast('文档已加入检索', 'success');
      } catch (err) { toast(err.message, 'error'); }
      finally { showLoading(false); }
    });

    $$('.admin-tabs button').forEach(b => b.addEventListener('click', async () => {
      $$('.admin-tabs button').forEach(x => x.classList.toggle('active', x === b));
      $$('.admin-panel').forEach(p => p.classList.toggle('active', p.id === 'admin' + b.dataset.tab.charAt(0).toUpperCase() + b.dataset.tab.slice(1)));
      if (b.dataset.tab === 'docs') await loadDocuments();
      if (b.dataset.tab === 'history') await loadHistory();
      if (b.dataset.tab === 'review') await loadReview();
    }));
    $('#historyFilter').addEventListener('change', loadHistory);

    const tick = () => {
      const d = new Date();
      const w = ['日', '一', '二', '三', '四', '五', '六'][d.getDay()];
      $('#clock').textContent = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') + ' 周' + w + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
    };
    tick();
    setInterval(tick, 30000);
  }

  async function applyMode() {
    try {
      const cfg = await api('/config');
      state.config = cfg;
      if (cfg.mode === 'demo') {
        const el = $('.side-footer .side-status');
        if (el) el.innerHTML = '<i></i> 课堂演示 · 数据为模拟内容';
      }
    } catch (e) { /* ignore */ }
  }

  async function boot() {
    initEvents();
    await applyMode();
    try {
      state.user = await api('/me');
      $('#loginView').classList.add('hidden');
      $('#appView').classList.remove('hidden');
      applyRoleUI();
      await loadAll();
      if (isAdmin()) await loadDocuments();
      switchPage('rooms');
    } catch (e) {
      showLogin();
    }
  }

  boot();
})();

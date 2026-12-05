let csrfToken = '';
let accounts = [];
let currentRole = null;
let currentUsername = '';
const isAdminPage = window.location.pathname === '/admin';
const hasSigninUi = () => Boolean($('signinView'));
const hasAdminUi = () => Boolean($('adminView'));

const $ = (id) => document.getElementById(id);

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>'"]/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;'
  }[ch]));
}

function toast(message, type = '') {
  const el = $('toast');
  el.textContent = message;
  el.className = `toast ${type}`;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.add('hidden'), 4500);
}

async function api(path, options = {}) {
  const headers = {'Content-Type': 'application/json', ...(options.headers || {})};
  if (!['GET', 'HEAD', 'OPTIONS'].includes((options.method || 'GET').toUpperCase())) {
    headers['X-CSRF-Token'] = csrfToken;
  }
  const response = await fetch(path, {...options, headers});
  if (response.status === 204) return null;
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!response.ok) {
    if (response.status === 401) showLogin();
    const detail = data && data.detail ? data.detail : `HTTP ${response.status}`;
    throw new Error(detail);
  }
  return data;
}

function showLogin() {
  $('loginPanel').classList.remove('hidden');
  $('appPanel').classList.add('hidden');
  $('logoutBtn').classList.add('hidden');
  $('mainNav').classList.add('hidden');
  $('sessionBadge').classList.add('hidden');
}

function showApp() {
  $('loginPanel').classList.add('hidden');
  $('appPanel').classList.remove('hidden');
  $('logoutBtn').classList.remove('hidden');
  $('mainNav').classList.remove('hidden');
}

function applyRole(role) {
  currentRole = role;
  const isAdmin = role === 'admin';
  if (isAdminPage && !isAdmin) {
    toast('管理员设置仅管理员可见', 'error');
    window.location.replace('/');
    return;
  }
  $('navAdmin').classList.toggle('hidden', !isAdmin);
  $('navSignin').classList.toggle('active', !isAdminPage);
  $('navAdmin').classList.toggle('active', isAdminPage);
  $('sessionBadge').textContent = isAdmin ? '管理员' : '用户';
  $('sessionBadge').className = `badge ${isAdmin ? 'warn' : 'off'}`;
  if (hasAdminUi()) $('adminView').classList.toggle('hidden', !(isAdminPage && isAdmin));
  if (hasSigninUi()) $('signinView').classList.remove('hidden');
}

async function loadCurrentView() {
  const tasks = [];
  if (hasSigninUi()) tasks.push(loadAccounts());
  if (hasAdminUi() && isAdminPage && currentRole === 'admin') {
    tasks.push(loadNotificationSettings(), loadUsers(), loadNotificationEvents(), loadAuditLogs());
  }
  await Promise.all(tasks);
}

async function checkSession() {
  const data = await api('/api/auth/session');
  if (data.ok) {
    csrfToken = data.csrf_token;
    currentUsername = data.username || '';
    showApp();
    applyRole(data.role);
    await loadCurrentView();
  } else {
    showLogin();
  }
}

function credentialBadges(account) {
  const items = [
    ['国服', account.has_cn_cookie],
    ['SToken', account.has_stoken],
    ['国际服', account.has_os_cookie],
    ['云原神', account.cloud_token_status.cn_genshin],
    ['云绝区零', account.cloud_token_status.cn_zzz],
    ['国际云原神', account.cloud_token_status.os_genshin],
  ];
  return `<div class="badges">${items.map(([name, ok]) =>
    `<span class="badge ${ok ? 'ok' : 'off'}">${name}${ok ? '✓' : '—'}</span>`).join('')}</div>`;
}

function statusBadge(account) {
  const status = account.last_status || '未运行';
  const cls = status === 'success' ? 'ok' : status === 'captcha' ? 'warn' : status === 'failed' ? 'err' : 'off';
  const time = account.last_run_at ? `<br><small>${escapeHtml(account.last_run_at)}</small>` : '';
  return `<span class="badge ${cls}">${escapeHtml(status)}</span>${time}`;
}

function renderAccounts() {
  const tbody = $('accountRows');
  if (!accounts.length) {
    tbody.innerHTML = '<tr><td colspan="4">还没有账号，请在右侧添加。</td></tr>';
    return;
  }
  tbody.innerHTML = accounts.map((account) => `
    <tr>
      <td><strong>${escapeHtml(account.display_name)}</strong><br>
        <small>${account.enabled ? '已启用' : '已停用'} · ${escapeHtml(account.stuid_masked || account.uid_masked || '未绑定UID')} · 创建者：${escapeHtml(account.created_by || '未知')}</small>
      </td>
      <td>${credentialBadges(account)}</td>
      <td>${statusBadge(account)}</td>
      <td>
        <button class="small secondary" onclick="editAccount(${account.id})">编辑</button>
        <button class="small secondary" onclick="validateAccount(${account.id})">校验</button>
        <button class="small" onclick="runAccount(${account.id})">运行</button>
        <button class="small danger" onclick="removeAccount(${account.id})">删除</button>
      </td>
    </tr>`).join('');
}

async function loadAccounts() {
  accounts = await api('/api/accounts');
  renderAccounts();
}

function checked(id) { return $(id).checked; }
function setChecked(id, value) { $(id).checked = Boolean(value); }
function valueOrUndefined(id) {
  const value = $(id).value.trim();
  return value === '' ? undefined : value;
}

const TASK_GROUPS = {
  taskCn: ['cnGenshin','cnHonkai2','cnHonkai3rd','cnTears','cnHonkaiSr','cnZzz','cnPlanet'],
  taskOs: ['osGenshin','osHonkai3rd','osTears','osHonkaiSr','osZzz','osPlanet'],
  cloudCn: ['cloudCnGenshin','cloudCnZzz'],
  cloudOs: ['cloudOsGenshin'],
};

function syncTaskGroupState() {
  Object.entries(TASK_GROUPS).forEach(([parent, children]) => {
    children.forEach((id) => { $(id).disabled = !checked(parent); });
  });
}

function buildTaskConfig() {
  return {
    mihoyobbs: {enable: checked('taskBbs'), checkin: checked('taskBbs'), checkin_list: [5, 2]},
    games: {
      cn: {
        enable: checked('taskCn'),
        genshin: {checkin: checked('cnGenshin')},
        honkai2: {checkin: checked('cnHonkai2')},
        honkai3rd: {checkin: checked('cnHonkai3rd')},
        tears_of_themis: {checkin: checked('cnTears')},
        honkai_sr: {checkin: checked('cnHonkaiSr')},
        zzz: {checkin: checked('cnZzz')},
        planet: {checkin: checked('cnPlanet')},
      },
      os: {
        enable: checked('taskOs'),
        genshin: {checkin: checked('osGenshin')},
        honkai3rd: {checkin: checked('osHonkai3rd')},
        tears_of_themis: {checkin: checked('osTears')},
        honkai_sr: {checkin: checked('osHonkaiSr')},
        zzz: {checkin: checked('osZzz')},
        planet: {checkin: checked('osPlanet')},
      },
    },
    cloud_games: {
      cn: {
        enable: checked('cloudCn'),
        genshin: {enable: checked('cloudCnGenshin')},
        zzz: {enable: checked('cloudCnZzz')},
      },
      os: {enable: checked('cloudOs'), genshin: {enable: checked('cloudOsGenshin')}},
    },
    web_activity: {enable: checked('webActivity'), activities: []},
  };
}

const CREDENTIAL_FIELD_IDS = [
  'uid', 'stuid', 'mid', 'stoken', 'cnCookie',
  'osCookie', 'cloudGenshinCn', 'cloudZzzCn', 'cloudGenshinOs',
];

function setCredentialInputsEnabled(enabled) {
  CREDENTIAL_FIELD_IDS.forEach((id) => { $(id).disabled = !enabled; });
}

function setCredentialEditMode(editing) {
  if (!$('credentialLockPanel')) return;
  $('credentialLockPanel').classList.toggle('hidden', !editing);
  if ($('scanAddPanel')) $('scanAddPanel').classList.toggle('hidden', editing);
  $('confirmCredentialChange').checked = false;
  setCredentialInputsEnabled(!editing);
}

function buildCredentials() {
  const editingExistingAccount = Boolean($('accountId').value);
  if (editingExistingAccount && !checked('confirmCredentialChange')) return undefined;
  const credentials = {
    uid: valueOrUndefined('uid'),
    stuid: valueOrUndefined('stuid'),
    mid: valueOrUndefined('mid'),
    cn_cookie: valueOrUndefined('cnCookie'),
    stoken: valueOrUndefined('stoken'),
    os_cookie: valueOrUndefined('osCookie'),
    cloud_genshin_cn_token: valueOrUndefined('cloudGenshinCn'),
    cloud_zzz_cn_token: valueOrUndefined('cloudZzzCn'),
    cloud_genshin_os_token: valueOrUndefined('cloudGenshinOs'),
  };
  Object.keys(credentials).forEach((key) => credentials[key] === undefined && delete credentials[key]);
  return Object.keys(credentials).length ? credentials : undefined;
}

function resetAccountForm() {
  $('accountForm').reset();
  $('accountId').value = '';
  if ($('qrPanel')) $('qrPanel').classList.add('hidden');
  setCredentialEditMode(false);
  $('accountFormTitle').textContent = '添加账号';
  $('accountEnabled').checked = true;
  $('taskBbs').checked = true;
  $('taskCn').checked = true;
  $('cnGenshin').checked = true;
  $('notifyFailure').checked = true;
  $('notifyCaptcha').checked = true;
  $('notifyCredential').checked = true;
  syncTaskGroupState();
}

function fillAccountForm(account) {
  resetAccountForm();
  setCredentialEditMode(true);
  $('accountFormTitle').textContent = `编辑账号：${account.display_name}`;
  $('accountId').value = account.id;
  $('displayName').value = account.display_name;
  $('accountEnabled').checked = account.enabled;
  $('notifyEnabled').checked = account.notify_email_enabled;
  $('notifyEmail').value = account.notify_email || '';
  $('notifyFailure').checked = account.notify_on_failure;
  $('notifyCaptcha').checked = account.notify_on_captcha;
  $('notifyCredential').checked = account.notify_on_credential_expired;
  $('notifySuccess').checked = account.notify_on_success;

  const task = account.task_config || {};
  setChecked('taskBbs', task.mihoyobbs?.enable);
  setChecked('taskCn', task.games?.cn?.enable);
  setChecked('cnGenshin', task.games?.cn?.genshin?.checkin);
  setChecked('cnHonkai2', task.games?.cn?.honkai2?.checkin);
  setChecked('cnHonkai3rd', task.games?.cn?.honkai3rd?.checkin);
  setChecked('cnTears', task.games?.cn?.tears_of_themis?.checkin);
  setChecked('cnHonkaiSr', task.games?.cn?.honkai_sr?.checkin);
  setChecked('cnZzz', task.games?.cn?.zzz?.checkin);
  setChecked('cnPlanet', task.games?.cn?.planet?.checkin);
  setChecked('taskOs', task.games?.os?.enable);
  setChecked('osGenshin', task.games?.os?.genshin?.checkin);
  setChecked('osHonkai3rd', task.games?.os?.honkai3rd?.checkin);
  setChecked('osTears', task.games?.os?.tears_of_themis?.checkin);
  setChecked('osHonkaiSr', task.games?.os?.honkai_sr?.checkin);
  setChecked('osZzz', task.games?.os?.zzz?.checkin);
  setChecked('osPlanet', task.games?.os?.planet?.checkin);
  setChecked('cloudCn', task.cloud_games?.cn?.enable);
  setChecked('cloudCnGenshin', task.cloud_games?.cn?.genshin?.enable);
  setChecked('cloudCnZzz', task.cloud_games?.cn?.zzz?.enable);
  setChecked('cloudOs', task.cloud_games?.os?.enable);
  setChecked('cloudOsGenshin', task.cloud_games?.os?.genshin?.enable);
  setChecked('webActivity', task.web_activity?.enable);
  syncTaskGroupState();
}

window.editAccount = function editAccount(id) {
  const account = accounts.find((item) => item.id === id);
  if (!account) return;
  if (!confirm(`确定要编辑这个账号吗？
账号：${account.display_name}`)) return;
  if (account.created_by !== currentUsername && !confirm('这个配置并不是由你创建，确定要修改吗？确认后允许修改。')) return;
  fillAccountForm(account);
};

window.validateAccount = async function validateAccount(id) {
  try {
    const result = await api(`/api/accounts/${id}/validate-credentials`, {method: 'POST', body: '{}'});
    toast(JSON.stringify(result.checks, null, 2), result.ok ? 'success' : 'error');
  } catch (error) { toast(error.message, 'error'); }
};

window.runAccount = async function runAccount(id) {
  try {
    await api(`/api/accounts/${id}/run`, {method: 'POST', body: '{}'});
    toast('已加入串行执行队列；由于签到需要访问米哈游接口，请稍后刷新查看状态。', 'success');
    setTimeout(loadAccounts, 6000);
  } catch (error) { toast(error.message, 'error'); }
};

window.removeAccount = async function removeAccount(id) {
  const account = accounts.find((item) => item.id === id);
  if (!confirm(`确定删除 ${account ? account.display_name : id} 吗？加密凭据也会一并删除。`)) return;
  try {
    await api(`/api/accounts/${id}`, {method: 'DELETE'});
    toast('账号已删除', 'success');
    await loadAccounts();
  } catch (error) { toast(error.message, 'error'); }
};

async function loadNotificationSettings() {
  const data = await api('/api/settings/notifications');
  $('smtpHost').value = data.smtp_host || '';
  $('smtpPort').value = data.smtp_port || 465;
  $('smtpUsername').value = data.smtp_username || '';
  $('smtpFrom').value = data.smtp_from || '';
  $('smtpUseTls').checked = data.smtp_use_tls;
  $('adminNotifyEnabled').checked = data.admin_notify_enabled;
  $('adminNotifyEmail').value = data.admin_notify_email || '';
  $('adminNotifyFailure').checked = data.admin_notify_on_failure;
  $('adminNotifyCaptcha').checked = data.admin_notify_on_captcha;
  $('adminNotifyCredential').checked = data.admin_notify_on_credential_expired;
  $('adminNotifyDigest').checked = data.admin_notify_digest;
  $('rateLimitMinutes').value = data.rate_limit_minutes || 360;
}


async function loadAuditLogs() {
  const rows = await api('/api/admin/audit-logs');
  const showRead = $('showReadAudit') && $('showReadAudit').checked;
  const visible = rows.filter((row) => showRead || !['auth.login','auth.login_failed','account.list','account.view'].includes(row.action));
  const tbody = $('auditRows');
  if (!visible.length) { tbody.innerHTML = '<tr><td colspan="6">暂无重点审计记录。</td></tr>'; return; }
  tbody.innerHTML = visible.map((row) => `<tr>
    <td><small>${escapeHtml(row.created_at)}</small></td><td>${escapeHtml(row.actor)}</td><td>${escapeHtml(row.action)}</td>
    <td>${escapeHtml(row.target_label || row.target_type)}</td><td>${escapeHtml(row.ip)}</td><td><small>${escapeHtml(JSON.stringify(row.detail || {}))}</small></td>
  </tr>`).join('');
}

async function loadNotificationEvents() {
  const rows = await api('/api/admin/notification-events');
  const tbody = $('notificationEventRows');
  if (!rows.length) { tbody.innerHTML = '<tr><td colspan="6">暂无通知记录。</td></tr>'; return; }
  tbody.innerHTML = rows.map((row) => `<tr>
    <td><small>${escapeHtml(row.created_at)}</small></td>
    <td>${escapeHtml(row.account_display_name)}</td>
    <td>${escapeHtml(row.event_type)}</td>
    <td>${escapeHtml(row.recipient)}</td>
    <td><span class="badge ${row.status === 'sent' ? 'ok' : row.status === 'failed' ? 'err' : 'off'}">${escapeHtml(row.status)}</span></td>
    <td><small>${escapeHtml(row.error_message_safe || '')}</small></td>
  </tr>`).join('');
}

function renderUsers(users) {
  const tbody = $('userRows');
  if (!users.length) {
    tbody.innerHTML = '<tr><td colspan="5">还没有登录用户。</td></tr>';
    return;
  }
  tbody.innerHTML = users.map((user) => `
    <tr>
      <td><strong>${escapeHtml(user.username)}</strong></td>
      <td><span class="badge ${user.role === 'admin' ? 'warn' : 'off'}">${user.role === 'admin' ? '管理员' : '用户'}</span></td>
      <td><span class="badge ${user.enabled ? 'ok' : 'err'}">${user.enabled ? '启用' : '停用'}</span></td>
      <td><small>${escapeHtml(user.last_login_at || '从未登录')}</small></td>
      <td>
        <button class="small secondary" onclick="toggleUser(${user.id}, ${user.enabled ? 'false' : 'true'})">${user.enabled ? '停用' : '启用'}</button>
        <button class="small secondary" onclick="setUserRole(${user.id}, '${user.role === 'admin' ? 'user' : 'admin'}')">${user.role === 'admin' ? '降为用户' : '设为管理员'}</button>
        <button class="small secondary" onclick="resetUserPassword(${user.id})">重置密码</button>
      </td>
    </tr>`).join('');
}

async function loadUsers() {
  const users = await api('/api/admin/users');
  renderUsers(users);
}

window.toggleUser = async function toggleUser(id, enabled) {
  try {
    await api(`/api/admin/users/${id}`, {method: 'PATCH', body: JSON.stringify({enabled})});
    toast(enabled ? '用户已启用' : '用户已停用', 'success');
    await loadUsers();
  } catch (error) { toast(error.message, 'error'); }
};

window.setUserRole = async function setUserRole(id, role) {
  try {
    await api(`/api/admin/users/${id}`, {method: 'PATCH', body: JSON.stringify({role})});
    toast('用户角色已更新', 'success');
    await loadUsers();
  } catch (error) { toast(error.message, 'error'); }
};

window.resetUserPassword = async function resetUserPassword(id) {
  const password = prompt('输入新密码（至少 8 位）。输入内容只会提交到服务端，不会回显。');
  if (!password) return;
  try {
    await api(`/api/admin/users/${id}`, {method: 'PATCH', body: JSON.stringify({password})});
    toast('密码已重置', 'success');
    await loadUsers();
  } catch (error) { toast(error.message, 'error'); }
};


let qrTimer = null;
async function pollQr(id) {
  try {
    const data = await api(`/api/auth/mihoyo/qr/${id}/status`);
    $('qrStatus').textContent = `状态：${data.status}${data.uid ? '，UID：' + data.uid : ''}`;
    if (data.status === 'confirmed') {
      clearInterval(qrTimer); qrTimer = null;
      toast('扫码已确认，账号已按当前展示名自动绑定。', 'success');
      resetAccountForm();
      loadAccounts();
    } else if (['expired','error'].includes(data.status)) {
      clearInterval(qrTimer); qrTimer = null;
    }
  } catch (error) { clearInterval(qrTimer); qrTimer = null; toast(error.message, 'error'); }
}

document.addEventListener('DOMContentLoaded', async () => {
  $('loginForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      const data = await api('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({username: $('loginUsername').value, password: $('loginPassword').value}),
      });
      csrfToken = data.csrf_token;
      currentUsername = data.username || '';
      showApp();
      applyRole(data.role);
      await loadCurrentView();
    } catch (error) { toast(error.message, 'error'); }
  });

  $('logoutBtn').addEventListener('click', async () => {
    try { await api('/api/auth/logout', {method: 'POST', body: '{}'}); } catch { /* ignore */ }
    csrfToken = '';
    showLogin();
  });

  if ($('createQrBtn')) $('createQrBtn').addEventListener('click', async () => {
    try {
      const displayName = $('displayName').value.trim();
      if (!displayName) { toast('请先填写展示名，再生成扫码授权二维码。', 'error'); return; }
      const data = await api('/api/auth/mihoyo/qr', {method: 'POST', body: JSON.stringify({flow: $('qrFlow').value, display_name: displayName})});
      $('qrImage').src = `/api/auth/mihoyo/qr/${data.session_id}/image`;
      $('qrPanel').classList.remove('hidden');
      $('qrStatus').textContent = '状态：created，请使用米游社 App 扫码';
      clearInterval(qrTimer); qrTimer = setInterval(() => pollQr(data.session_id), 2500);
    } catch (error) { toast(error.message, 'error'); }
  });

  if ($('refreshBtn')) $('refreshBtn').addEventListener('click', loadAccounts);
  if ($('resetAccountForm')) $('resetAccountForm').addEventListener('click', resetAccountForm);
  if ($('confirmCredentialChange')) $('confirmCredentialChange').addEventListener('change', () => {
    setCredentialInputsEnabled(checked('confirmCredentialChange'));
  });
  Object.keys(TASK_GROUPS).forEach((id) => { if ($(id)) $(id).addEventListener('change', syncTaskGroupState); });

  if ($('accountForm')) $('accountForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const id = $('accountId').value;
    const payload = {
      display_name: $('displayName').value.trim(),
      enabled: checked('accountEnabled'),
      credentials: buildCredentials(),
      task_config: buildTaskConfig(),
      notify_email_enabled: checked('notifyEnabled'),
      notify_email: valueOrUndefined('notifyEmail'),
      notify_on_failure: checked('notifyFailure'),
      notify_on_captcha: checked('notifyCaptcha'),
      notify_on_credential_expired: checked('notifyCredential'),
      notify_on_success: checked('notifySuccess'),
    };
    if (!payload.credentials) delete payload.credentials;
    else if (id) payload.credentials_confirmed = true;
    if (!payload.notify_email) delete payload.notify_email;
    try {
      if (id) {
        await api(`/api/accounts/${id}`, {method: 'PATCH', body: JSON.stringify(payload)});
        toast('账号已更新；未勾选确认时凭据保持原设置，留空字段也不会被修改。', 'success');
      } else {
        await api('/api/accounts/manual', {method: 'POST', body: JSON.stringify(payload)});
        toast('账号已创建，敏感凭据已加密保存。', 'success');
      }
      resetAccountForm();
      await loadAccounts();
    } catch (error) { toast(error.message, 'error'); }
  });

  if ($('userForm')) $('userForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      await api('/api/admin/users', {
        method: 'POST',
        body: JSON.stringify({
          username: $('newUsername').value.trim(),
          password: $('newUserPassword').value,
          role: $('newUserRole').value,
        }),
      });
      $('userForm').reset();
      toast('登录用户已创建', 'success');
      await loadUsers();
    } catch (error) { toast(error.message, 'error'); }
  });

  if ($('notificationForm')) $('notificationForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const payload = {
      smtp_host: valueOrUndefined('smtpHost'),
      smtp_port: Number($('smtpPort').value || 465),
      smtp_username: valueOrUndefined('smtpUsername'),
      smtp_password: valueOrUndefined('smtpPassword'),
      smtp_use_tls: checked('smtpUseTls'),
      smtp_from: valueOrUndefined('smtpFrom'),
      admin_notify_enabled: checked('adminNotifyEnabled'),
      admin_notify_email: valueOrUndefined('adminNotifyEmail'),
      admin_notify_on_failure: checked('adminNotifyFailure'),
      admin_notify_on_captcha: checked('adminNotifyCaptcha'),
      admin_notify_on_credential_expired: checked('adminNotifyCredential'),
      admin_notify_digest: checked('adminNotifyDigest'),
      rate_limit_minutes: Number($('rateLimitMinutes').value || 360),
    };
    Object.keys(payload).forEach((key) => payload[key] === undefined && delete payload[key]);
    try {
      await api('/api/settings/notifications', {method: 'PATCH', body: JSON.stringify(payload)});
      $('smtpPassword').value = '';
      await loadNotificationSettings();
      toast('通知设置已保存。SMTP 密码已加密存储。', 'success');
    } catch (error) { toast(error.message, 'error'); }
  });

  if ($('refreshNotificationEvents')) $('refreshNotificationEvents').addEventListener('click', loadNotificationEvents);
  if ($('refreshAuditLogs')) $('refreshAuditLogs').addEventListener('click', loadAuditLogs);
  if ($('showReadAudit')) $('showReadAudit').addEventListener('change', loadAuditLogs);

  if ($('sendDigestEmail')) $('sendDigestEmail').addEventListener('click', async () => {
    try {
      const result = await api('/api/settings/notifications/digest', {method: 'POST', body: '{}'});
      toast(`每日摘要状态：${result.status}`, result.status === 'sent' ? 'success' : 'error');
      await loadNotificationEvents();
    } catch (error) { toast(error.message, 'error'); }
  });

  if ($('sendTestEmail')) $('sendTestEmail').addEventListener('click', async () => {
    const recipient = $('testRecipient').value.trim();
    if (!recipient) { toast('请先填写测试收件人', 'error'); return; }
    try {
      await api('/api/settings/notifications/test', {method: 'POST', body: JSON.stringify({recipient})});
      toast('测试邮件已发送', 'success');
      await loadNotificationEvents();
    } catch (error) { toast(error.message, 'error'); }
  });

  if ($('accountForm')) resetAccountForm();
  await checkSession();
});

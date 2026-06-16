/* ════════════════════════════════════════════════════════════════
 *  Log Analyzer — frontend JS
 *  Все запросы через Fetch API (AJAX). Токен хранится в памяти.
 *  ════════════════════════════════════════════════════════════════ */

const API = '';          // пустая строка → запросы на тот же origin
let TOKEN    = null;
let USERNAME = null;

/* ── Утилиты ─────────────────────────────────────────────────── */
async function apiFetch(path, opts = {}) {
    const headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
    if (TOKEN) headers['Authorization'] = `Bearer ${TOKEN}`;
    const res = await fetch(API + path, { ...opts, headers });
    if (res.status === 401) { doLogout(); throw new Error('Сессия истекла'); }
    if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `HTTP ${res.status}`);
    }
    return res.json();
}

function showNotice(id, msg, type = 'info') {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = msg;
    el.className = `notice ${type} visible`;
}
function hideNotice(id) {
    const el = document.getElementById(id);
    if (el) el.className = 'notice';
}

function showProgress(prefix, label = 'Загрузка…') {
    const w = document.getElementById(prefix + 'Progress');
    const l = document.getElementById(prefix + 'ProgressLbl');
    if (w) w.classList.add('visible');
    if (l) l.textContent = label;
    animateProgress(prefix);
}
function hideProgress(prefix) {
    const w = document.getElementById(prefix + 'Progress');
    const b = document.getElementById(prefix + 'Bar');
    if (w) w.classList.remove('visible');
    if (b) { b.style.width = '0%'; b.style.animation = ''; }
}
function animateProgress(prefix) {
    const bar = document.getElementById(prefix + 'Bar');
    if (!bar) return;
    bar.style.animation = '';
    let v = 0;
    const iv = setInterval(() => {
        v = Math.min(v + Math.random() * 12, 90);
        bar.style.width = v + '%';
        if (!document.getElementById(prefix + 'Progress')?.classList.contains('visible'))
            clearInterval(iv);
    }, 200);
}
function doneProgress(prefix) {
    const bar = document.getElementById(prefix + 'Bar');
    if (bar) bar.style.width = '100%';
    setTimeout(() => hideProgress(prefix), 500);
}

function fmtBytes(b) {
    if (!b) return '0 B';
    const u = ['B','KB','MB','GB'];
    let i = 0; let v = +b;
    while (v >= 1024 && i < 3) { v /= 1024; i++; }
    return v.toFixed(1) + ' ' + u[i];
}
function fmtDate(iso) {
    if (!iso) return '—';
    return iso.replace('T', ' ').slice(0, 19);
}
function statusBadge(code) {
    const cls = code >= 500 ? 'b5xx' : code >= 400 ? 'b4xx' : code >= 300 ? 'b3xx' : 'b2xx';
    return `<span class="badge ${cls}">${code}</span>`;
}

/* ── Login ───────────────────────────────────────────────────── */
document.getElementById('loginPass').addEventListener('keydown', e => {
    if (e.key === 'Enter') doLogin();
});

async function doLogin() {
    const user = document.getElementById('loginUser').value.trim();
    const pass = document.getElementById('loginPass').value;
    const btn  = document.getElementById('loginBtn');
    const err  = document.getElementById('loginErr');

    if (!user || !pass) { showErr('Заполните все поля'); return; }

    btn.disabled = true;
    btn.textContent = 'Вход…';
    err.style.display = 'none';

    try {
        const body = new URLSearchParams({ username: user, password: pass });
        const res  = await fetch(API + '/token', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body,
        });
        if (!res.ok) {
            const d = await res.json().catch(() => ({}));
            throw new Error(d.detail || 'Ошибка авторизации');
        }
        const data = await res.json();
        TOKEN    = data.access_token;
        USERNAME = data.username || user;

        document.getElementById('loginScreen').style.display = 'none';
        document.getElementById('appScreen').style.display   = 'block';
        document.getElementById('userBadge').textContent = USERNAME;

        loadStatus();
        loadLogs(1);
    } catch (e) {
        showErr(e.message);
    } finally {
        btn.disabled = false;
        btn.textContent = 'Войти';
    }

    function showErr(msg) {
        err.textContent = '⚠ ' + msg;
        err.style.display = 'block';
    }
}

function doLogout() {
    TOKEN = null;
    document.getElementById('appScreen').style.display   = 'none';
    document.getElementById('loginScreen').style.display = 'flex';
    document.getElementById('loginPass').value = '';
}

/* ── Tabs ─────────────────────────────────────────────────────── */
function switchTab(name) {
    document.querySelectorAll('.tab').forEach(t => t.classList.toggle('active', t.dataset.tab === name));
    document.querySelectorAll('.page').forEach(p => p.classList.toggle('active', p.id === 'tab-' + name));
}

/* ── Дебаунс ─────────────────────────────────────────────────── */
let _debTimer = null;
function debounceLoadLogs() {
    clearTimeout(_debTimer);
    _debTimer = setTimeout(() => loadLogs(1), 500);
}
let _debUrlTimer = null;
function debounceLoadUrls() {
    clearTimeout(_debUrlTimer);
    _debUrlTimer = setTimeout(() => loadUrls(), 500);
}

/* ── Сброс фильтров ──────────────────────────────────────────── */
function resetFilters() {
    ['fKeyword','fIp','fStatus','fFrom','fTo'].forEach(id => {
        document.getElementById(id).value = '';
    });
    loadLogs(1);
}

/* ════════════════════════════════════════════════════════════════
 *  LOGS TAB
 *  ════════════════════════════════════════════════════════════════ */
let _currentPage  = 1;
let _currentTotal = 0;

async function loadLogs(page = 1) {
    hideNotice('logsNotice');
    showProgress('logs');

    const params = new URLSearchParams({ page, page_size: 50 });
    const kw     = document.getElementById('fKeyword').value.trim();
    const ip     = document.getElementById('fIp').value.trim();
    const st     = document.getElementById('fStatus').value.trim();
    const fr     = document.getElementById('fFrom').value;
    const to     = document.getElementById('fTo').value;

    if (kw) params.set('keyword', kw);
    if (ip) params.set('ip', ip);
    if (st) params.set('status_code', st);
    if (fr) params.set('date_from', fr);
    if (to) params.set('date_to', to);

    try {
        const data = await apiFetch('/api/logs?' + params);
        _currentPage  = data.page;
        _currentTotal = data.total;

        // Stats
        document.getElementById('logsStats').innerHTML = `
        <div class="statCard"><div class="val">${data.total.toLocaleString()}</div><div class="lbl">Всего записей</div></div>
        <div class="statCard"><div class="val">${data.pages}</div><div class="lbl">Страниц</div></div>
        <div class="statCard"><div class="val">${data.items.length}</div><div class="lbl">На этой странице</div></div>
        `;

        // Table
        const tbody = document.getElementById('logsBody');
        if (!data.items.length) {
            tbody.innerHTML = '<tr><td colspan="8" class="empty">Записей не найдено</td></tr>';
        } else {
            tbody.innerHTML = data.items.map(e => `
            <tr onclick="showDetail(${e.id})">
            <td>${e.id}</td>
            <td>${e.ip_address}</td>
            <td>${fmtDate(e.timestamp)}</td>
            <td>${e.method || '—'}</td>
            <td title="${e.url}">${(e.url || '').slice(0, 60)}${e.url && e.url.length > 60 ? '…' : ''}</td>
            <td>${statusBadge(e.status_code)}</td>
            <td>${fmtBytes(e.response_size)}</td>
            <td title="${e.user_agent || ''}">${(e.user_agent || '').slice(0, 50)}${(e.user_agent||'').length > 50 ? '…' : ''}</td>
            </tr>
            `).join('');
        }

        renderPagination(data.page, data.pages);
        doneProgress('logs');
    } catch (e) {
        doneProgress('logs');
        showNotice('logsNotice', '⚠ ' + e.message, 'error');
    }
}

function renderPagination(page, pages) {
    const pag = document.getElementById('logsPag');
    if (pages <= 1) { pag.innerHTML = ''; return; }

    let btns = '';
    btns += `<button class="pgBtn" onclick="loadLogs(${page-1})" ${page===1?'disabled':''}>‹ Назад</button>`;

    const range = [];
    for (let i = 1; i <= pages; i++) {
        if (i === 1 || i === pages || (i >= page - 2 && i <= page + 2)) range.push(i);
        else if (range[range.length-1] !== '…') range.push('…');
    }
    range.forEach(r => {
        if (r === '…') btns += `<span class="pgBtn" style="cursor:default">…</span>`;
        else btns += `<button class="pgBtn ${r===page?'active':''}" onclick="loadLogs(${r})">${r}</button>`;
    });

    btns += `<button class="pgBtn" onclick="loadLogs(${page+1})" ${page===pages?'disabled':''}>Вперёд ›</button>`;
    pag.innerHTML = btns;
}

/* ── Detail modal ─────────────────────────────────────────────── */
async function showDetail(id) {
    try {
        const e = await apiFetch('/api/logs/' + id);
        document.getElementById('detailKv').innerHTML = [
            ['ID',          e.id],
            ['IP-адрес',    e.ip_address],
            ['Время',       fmtDate(e.timestamp)],
            ['Метод',       e.method],
            ['URL',         e.url],
            ['Протокол',    e.protocol],
            ['Статус',      e.status_code],
            ['Размер',      fmtBytes(e.response_size)],
            ['Referer',     e.referer || '—'],
            ['User-Agent',  e.user_agent || '—'],
            ['Файл',        e.source_file || '—'],
        ].map(([k,v]) => `<div class="k">${k}</div><div class="v">${v ?? '—'}</div>`).join('');
        document.getElementById('detailRaw').textContent = e.raw_line || '(нет данных)';
        document.getElementById('detailOverlay').classList.add('visible');
    } catch(err) {
        alert('Ошибка загрузки: ' + err.message);
    }
}
function closeDetail() { document.getElementById('detailOverlay').classList.remove('visible'); }
function closeModal(e)  { if (e.target === document.getElementById('detailOverlay')) closeDetail(); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDetail(); });

/* ════════════════════════════════════════════════════════════════
 *  BY IP TAB
 *  ════════════════════════════════════════════════════════════════ */
async function loadByIp() {
    hideNotice('ipNotice');
    showProgress('ip');
    const params = new URLSearchParams();
    const fr = document.getElementById('ipFrom').value;
    const to = document.getElementById('ipTo').value;
    const st = document.getElementById('ipStatus').value;
    if (fr) params.set('date_from', fr);
    if (to) params.set('date_to', to);
    if (st) params.set('status_code', st);

    try {
        const data = await apiFetch('/api/logs/group-by-ip?' + params);
        const tbody = document.getElementById('ipBody');
        if (!data.length) {
            tbody.innerHTML = '<tr><td colspan="5" class="empty">Нет данных</td></tr>';
        } else {
            tbody.innerHTML = data.map(r => `
            <tr>
            <td><a href="#" onclick="filterByIp('${r.ip_address}')">${r.ip_address}</a></td>
            <td>${r.requests.toLocaleString()}</td>
            <td>${fmtBytes(r.bytes_total)}</td>
            <td>${fmtDate(r.first_seen)}</td>
            <td>${fmtDate(r.last_seen)}</td>
            </tr>
            `).join('');
        }
        doneProgress('ip');
    } catch (e) {
        doneProgress('ip');
        showNotice('ipNotice', '⚠ ' + e.message, 'error');
    }
}

function filterByIp(ip) {
    switchTab('logs');
    document.getElementById('fIp').value = ip;
    loadLogs(1);
}

/* ════════════════════════════════════════════════════════════════
 *  BY DATE TAB
 *  ════════════════════════════════════════════════════════════════ */
async function loadByDate() {
    hideNotice('dtNotice');
    showProgress('dt');
    const params = new URLSearchParams();
    const ip = document.getElementById('dtIp').value.trim();
    const fr = document.getElementById('dtFrom').value;
    const to = document.getElementById('dtTo').value;
    if (ip) params.set('ip', ip);
    if (fr) params.set('date_from', fr);
    if (to) params.set('date_to', to);

    try {
        const data = await apiFetch('/api/logs/group-by-date?' + params);
        const tbody = document.getElementById('dtBody');
        if (!data.length) {
            tbody.innerHTML = '<tr><td colspan="3" class="empty">Нет данных</td></tr>';
        } else {
            tbody.innerHTML = data.map(r => `
            <tr>
            <td>${r.date}</td>
            <td>${r.requests.toLocaleString()}</td>
            <td>${fmtBytes(r.bytes_total)}</td>
            </tr>
            `).join('');
        }
        doneProgress('dt');
    } catch (e) {
        doneProgress('dt');
        showNotice('dtNotice', '⚠ ' + e.message, 'error');
    }
}

/* ════════════════════════════════════════════════════════════════
 *  URLS TAB
 *  ════════════════════════════════════════════════════════════════ */
let _selectedUrl = null;

async function loadUrls() {
    hideNotice('urlNotice');
    showProgress('url');
    _selectedUrl = null;
    document.getElementById('urlLogsSection').style.display = 'none';

    const params = new URLSearchParams({ limit: 200 });
    const kw = document.getElementById('urlKeyword').value.trim();
    const fr = document.getElementById('urlFrom').value;
    const to = document.getElementById('urlTo').value;
    if (kw) params.set('keyword', kw);
    if (fr) params.set('date_from', fr);
    if (to) params.set('date_to', to);

    try {
        const data = await apiFetch('/api/logs/urls?' + params);
        const list = document.getElementById('urlList');
        if (!data.length) {
            list.innerHTML = '<div class="empty">URL не найдены</div>';
        } else {
            list.innerHTML = data.map((r, i) => `
            <div class="urlItem" id="url-item-${i}" onclick="selectUrl('${encodeURIComponent(r.url)}', ${i})">
            <span title="${r.url}">${r.url.slice(0, 80)}${r.url.length > 80 ? '…' : ''}</span>
            <span class="urlHits">${r.hits} запр.</span>
            </div>
            `).join('');
        }
        doneProgress('url');
    } catch (e) {
        doneProgress('url');
        showNotice('urlNotice', '⚠ ' + e.message, 'error');
    }
}

async function selectUrl(encodedUrl, idx) {
    const url = decodeURIComponent(encodedUrl);
    _selectedUrl = url;

    // Выделение выбранного
    document.querySelectorAll('.urlItem').forEach((el, i) => {
        el.classList.toggle('selected', i === idx);
    });

    const sec = document.getElementById('urlLogsSection');
    sec.style.display = 'block';
    document.getElementById('urlLogsTitle').textContent = `Записи для: ${url}`;

    try {
        const data = await apiFetch('/api/logs?' + new URLSearchParams({ url, page_size: 100 }));
        const tbody = document.getElementById('urlLogsBody');
        tbody.innerHTML = data.items.map(e => `
        <tr onclick="showDetail(${e.id})">
        <td>${e.id}</td>
        <td>${e.ip_address}</td>
        <td>${fmtDate(e.timestamp)}</td>
        <td>${statusBadge(e.status_code)}</td>
        <td>${fmtBytes(e.response_size)}</td>
        </tr>
        `).join('') || '<tr><td colspan="5" class="empty">Нет записей</td></tr>';
    } catch (e) {
        showNotice('urlNotice', '⚠ ' + e.message, 'error');
    }
}

/* ════════════════════════════════════════════════════════════════
 *  PARSE TAB
 *  ════════════════════════════════════════════════════════════════ */
async function loadStatus() {
    try {
        const s = await apiFetch('/api/status');
        const cards = document.getElementById('parseStats');
        cards.innerHTML = `
        <div class="statCard">
        <div class="val" style="font-size:18px">${s.cron_enabled ? '✅ Вкл' : '⛔ Выкл'}</div>
        <div class="lbl">Cron-планировщик</div>
        </div>
        <div class="statCard">
        <div class="val">${s.cron_interval_min}</div>
        <div class="lbl">Интервал (мин)</div>
        </div>
        <div class="statCard">
        <div class="val" style="font-size:14px;padding-top:6px">${s.last_parse ? fmtDate(s.last_parse) : '—'}</div>
        <div class="lbl">Последний парсинг</div>
        </div>
        `;

        if (s.last_results && s.last_results.length) {
            renderParseResults(s.last_results);
        }
    } catch (e) {
        showNotice('parseNotice', '⚠ ' + e.message, 'error');
    }
}

async function forceParse() {
    hideNotice('parseNotice');
    showProgress('parse', 'Парсинг логов…');

    try {
        const res = await apiFetch('/api/parse', { method: 'POST' });
        doneProgress('parse');
        showNotice('parseNotice', `✓ Парсинг завершён в ${fmtDate(res.parsed_at)}`, 'success');
        renderParseResults(res.results || []);
        loadStatus();
    } catch (e) {
        doneProgress('parse');
        showNotice('parseNotice', '⚠ ' + e.message, 'error');
    }
}

function renderParseResults(results) {
    const wrap = document.getElementById('parseResultsWrap');
    const tbody = document.getElementById('parseResultsBody');
    wrap.style.display = 'block';

    if (!results.length) {
        tbody.innerHTML = '<tr><td colspan="5" class="empty">Нет результатов (файлы не найдены?)</td></tr>';
        return;
    }

    tbody.innerHTML = results.map(r => {
        if (r.error) {
            return `<tr>
            <td title="${r.file}">${(r.file||'').split('/').pop()}</td>
            <td colspan="4" style="color:var(--red)">Ошибка: ${r.error}</td>
            </tr>`;
        }
        return `<tr>
        <td title="${r.file}">${(r.file||'').split('/').pop()}</td>
        <td>${(r.parsed||0).toLocaleString()}</td>
        <td style="color:var(--green)">${(r.inserted||0).toLocaleString()}</td>
        <td style="color:var(--text-dim)">${(r.skipped||0).toLocaleString()}</td>
        <td style="color:${r.errors?'var(--red)':'var(--text-dim)'}">${(r.errors||0).toLocaleString()}</td>
        </tr>`;
    }).join('');
}

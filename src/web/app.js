/* ============================================================
   食鉴 · 烹饪知识图谱工作台 —— 前端应用逻辑
   模块：主题 / 导航 / 全局搜索 / 概览 / 知识图谱(D3) / 问答 /
         食材替代 / 禁忌校验 / 菜谱管理 / 设置
   ============================================================ */
'use strict';

/* ------------------------------ 常量与状态 ------------------------------ */
const TYPE_META = {
  '菜谱': { color: 'var(--c-recipe)' },
  '食材': { color: 'var(--c-ingredient)' },
  '调料': { color: 'var(--c-seasoning)' },
  '工序': { color: 'var(--c-process)' },
  '口味': { color: 'var(--c-flavor)' },
  '功效': { color: 'var(--c-effect)' },
  '人群': { color: 'var(--c-people)' },
  '禁忌': { color: 'var(--c-taboo)' },
};

const PAGE_META = {
  overview: ['系统概览', '图谱规模、数据分布与评测结果一览'],
  graph: ['知识图谱', '搜索实体、展开邻居、查看属性与关系'],
  qa: ['图谱问答', '混合检索 + 意图路由 + 可追溯作答'],
  sub: ['食材替代', '基于显式替代与属性相似度的可解释推荐'],
  taboo: ['禁忌校验', '过敏源、忌口、人群体质与相克四类规则校验'],
  admin: ['菜谱管理', '菜谱数据增删改查，写操作自动重建图谱与索引'],
  settings: ['设置与关于', '应用信息、外观、数据与索引维护'],
};

const INTENT_META = {
  general: { label: '菜谱问答', color: 'var(--blue)' },
  substitute: { label: '替代推理', color: 'var(--sage)' },
  taboo: { label: '禁忌校验', color: 'var(--danger)' },
  'general(text-only)': { label: '纯文本检索', color: 'var(--muted)' },
};

const state = {
  tab: 'overview',
  meta: null,
  stats: null,
  experiments: null,
  admin: { page: 1, pageSize: 15, total: 0, q: '' },
  qa: { busy: false, count: 0 },
};

/* ------------------------------ 通用工具 ------------------------------ */
const $ = (sel, root) => (root || document).querySelector(sel);
const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

function esc(value) {
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
function fmt(n) {
  const num = Number(n);
  return Number.isFinite(num) ? num.toLocaleString('zh-CN') : '–';
}
function splitTokens(str) {
  return String(str || '').split(/[,，、;；\n]+/).map(s => s.trim()).filter(Boolean);
}
function debounce(fn, ms) {
  let timer = null;
  return function () { clearTimeout(timer); const args = arguments; timer = setTimeout(() => fn.apply(this, args), ms); };
}
function icon(name, cls) {
  return `<svg class="ic${cls ? ' ' + cls : ''}"><use href="#${name}"/></svg>`;
}
function timeNow() {
  const d = new Date();
  return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
}
function typeColor(type) {
  const v = (TYPE_META[type] || {}).color || 'var(--muted)';
  const m = v.match(/^var\((--[^)]+)\)$/);
  return m ? getComputedStyle(document.documentElement).getPropertyValue(m[1]).trim() || '#888' : v;
}
function rawTypeColorVar(type) {
  return (TYPE_META[type] || {}).color || 'var(--muted)';
}

/* ------------------------------ API 封装 ------------------------------ */
async function api(url, opts) {
  let res;
  try {
    res = await fetch(url, opts);
  } catch (err) {
    setService(false);
    throw new Error('无法连接本地服务，请确认服务仍在运行');
  }
  setService(true);
  let data = null;
  const text = await res.text();
  if (text) { try { data = JSON.parse(text); } catch (e) { data = text; } }
  if (!res.ok) {
    const msg = (data && data.error) ? data.error : ('请求失败（HTTP ' + res.status + '）');
    throw new Error(msg);
  }
  return data;
}
function post(url, body) {
  return api(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
}
function put(url, body) {
  return api(url, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
}
function del(url) {
  return api(url, { method: 'DELETE' });
}

function setService(ok) {
  const pill = $('#svcPill');
  if (!pill) return;
  pill.classList.toggle('off', !ok);
  const text = $('#svcText');
  if (text) text.textContent = ok ? '本地服务运行中' : '本地服务未连接';
}

/* ------------------------------ 提示与弹窗 ------------------------------ */
function toast(message, type) {
  const wrap = $('#toasts');
  if (!wrap) return;
  const el = document.createElement('div');
  el.className = 'toast ' + (type || 'ok');
  const ic = type === 'err' ? 'i-alert' : type === 'warn' ? 'i-info' : 'i-check';
  el.innerHTML = icon(ic) + '<span></span>';
  el.querySelector('span').textContent = message;
  wrap.appendChild(el);
  setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 220); }, 2800);
}

let confirmResolver = null;
function confirmDialog(title, text, okLabel) {
  const dlg = $('#confirmDialog');
  $('#confirmTitle').textContent = title;
  $('#confirmText').textContent = text;
  $('#confirmOk').textContent = okLabel || '确认';
  return new Promise(resolve => {
    confirmResolver = resolve;
    if (!dlg.open) dlg.showModal();
  });
}
function closeConfirm(result) {
  const dlg = $('#confirmDialog');
  if (dlg.open) dlg.close();
  if (confirmResolver) { const r = confirmResolver; confirmResolver = null; r(result); }
}

/* ------------------------------ 主题 ------------------------------ */
function applyTheme(theme, persist) {
  document.documentElement.dataset.theme = theme;
  const use = $('#themeToggle use');
  if (use) use.setAttribute('href', theme === 'dark' ? '#i-sun' : '#i-moon');
  $$('#themeSeg button').forEach(b => b.classList.toggle('active', b.dataset.theme === theme));
  if (persist) { try { localStorage.setItem('shijian-theme', theme); } catch (e) { /* ignore */ } }
  if (graphState.data && state.tab === 'graph') renderGraph(graphState.data, { silent: true });
}
function initTheme() {
  let saved = null;
  try { saved = localStorage.getItem('shijian-theme'); } catch (e) { /* ignore */ }
  const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  applyTheme(saved || (prefersDark ? 'dark' : 'light'), false);
}

/* ------------------------------ 导航 ------------------------------ */
function activateTab(name) {
  if (!PAGE_META[name]) return;
  state.tab = name;
  $$('.nav-item').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  $$('.page').forEach(p => p.classList.toggle('active', p.id === 'tab-' + name));
  const title = $('#pageTitle'), desc = $('#pageDesc');
  if (title) title.textContent = PAGE_META[name][0];
  if (desc) desc.textContent = PAGE_META[name][1];
  const content = $('#content');
  if (content) content.scrollTop = 0;
  if (name === 'overview') loadStats().catch(() => {});
  if (name === 'graph') {
    if (!graphState.data) loadSample();
    else setTimeout(() => { if (graphState.sim) graphState.sim.alpha(0.05).restart(); }, 40);
  }
  if (name === 'admin') loadRecipes();
  if (name === 'settings') renderSettings();
  if (name === 'qa') setTimeout(() => { const q = $('#qaQuestion'); if (q) q.focus(); }, 80);
}

function bindNav() {
  $$('.nav-item').forEach(btn => btn.addEventListener('click', () => activateTab(btn.dataset.tab)));
  $$('[data-goto]').forEach(btn => btn.addEventListener('click', async () => {
    const target = btn.dataset.goto, example = btn.dataset.example;
    activateTab(target);
    if (target === 'qa' && example) { fillAndAskQA(example); }
    if (target === 'sub' && example) { $('#subIng').value = example; askSub(); }
    if (target === 'taboo' && example) { fillTabooExample(example); }
    if (target === 'graph' && example) { openGraphEntity(example); }
  }));
}

/* ------------------------------ 全局搜索 ------------------------------ */
function bindSuggest(opts) {
  const { wrap, input, menu, onPick, onEnterEmpty } = opts;
  let items = [], active = -1, seq = 0, timer = null;

  function close() { menu.classList.remove('open'); active = -1; }
  function render() {
    if (!items.length) { menu.innerHTML = '<div class="suggest-empty">没有匹配的实体</div>'; menu.classList.add('open'); return; }
    menu.innerHTML = items.map((it, i) =>
      `<button class="suggest-item${i === active ? ' active' : ''}" data-idx="${i}">
        <span class="s-name"><span class="s-dot" style="--dot:${rawTypeColorVar(it.type)}"></span>${esc(it.id)}</span>
        <span class="s-type">${esc(it.type || '')}</span></button>`).join('');
    menu.classList.add('open');
  }
  function pick(it) { seq++; close(); input.blur(); if (it) onPick(it); }
  async function query(q) {
    const my = ++seq;
    try {
      const res = await api('/api/suggest?q=' + encodeURIComponent(q) + '&limit=8');
      if (my !== seq) return;
      if (document.activeElement !== input || input.value.trim() !== q) return;
      items = Array.isArray(res) ? res : [];
      active = -1;
      render();
    } catch (e) { close(); }
  }
  input.addEventListener('input', () => { clearTimeout(timer); const q = input.value.trim(); if (!q) { seq++; close(); return; } timer = setTimeout(() => query(q), 130); });
  input.addEventListener('focus', () => { if (input.value.trim()) query(input.value.trim()); });
  input.addEventListener('blur', () => { setTimeout(close, 140); });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' && items.length) { e.preventDefault(); active = (active + 1) % items.length; render(); }
    else if (e.key === 'ArrowUp' && items.length) { e.preventDefault(); active = (active - 1 + items.length) % items.length; render(); }
    else if (e.key === 'Enter') {
      if (active >= 0 && items[active]) { e.preventDefault(); pick(items[active]); }
      else if (onEnterEmpty) { const v = input.value.trim(); if (v) { seq++; close(); input.blur(); onEnterEmpty(v); } }
    } else if (e.key === 'Escape') { close(); }
  });
  menu.addEventListener('mousedown', (e) => {
    const btn = e.target.closest('.suggest-item');
    if (btn) { e.preventDefault(); pick(items[+btn.dataset.idx]); }
  });
  document.addEventListener('click', (e) => { if (!wrap.contains(e.target)) close(); });
}

function bindGlobalSearch() {
  bindSuggest({
    wrap: $('#globalSearchWrap'), input: $('#globalSearch'), menu: $('#globalSuggest'),
    onPick: (it) => { $('#globalSearch').value = ''; $('#globalSearch').blur(); openGraphEntity(it.id); },
    onEnterEmpty: (v) => { $('#globalSearch').value = ''; $('#globalSearch').blur(); openGraphEntity(v); },
  });
}

async function openGraphEntity(name) {
  activateTab('graph');
  const gs = $('#graphSearch');
  if (gs) gs.value = name;
  try {
    const d = await api('/api/subgraph?name=' + encodeURIComponent(name) + '&radius=' + graphState.radius);
    if (!d || !d.nodes || !d.nodes.length) { toast('图谱中没有实体「' + name + '」', 'warn'); return; }
    renderGraph(d);
    selectGraphNode(name, { alreadyShown: false });
  } catch (e) { toast('加载子图失败：' + e.message, 'err'); }
}

/* ------------------------------ 概览 ------------------------------ */
async function loadMeta() {
  state.meta = await api('/api/meta');
  return state.meta;
}
async function loadStats() {
  const s = await api('/api/stats');
  state.stats = s;
  renderStats();
  return s;
}
async function loadExperiments() {
  try { state.experiments = await api('/api/experiments'); } catch (e) { state.experiments = null; }
  renderEval();
}

function renderStats() {
  const s = state.stats;
  if (!s) return;
  const recipes = state.meta ? state.meta.recipes : (s.type_counter['菜谱'] || 0);
  const ingredients = state.meta ? state.meta.ingredients.length : 0;
  const cards = [
    { label: '图谱节点', value: s.nodes, sub: Object.keys(s.type_counter).length + ' 类实体', ic: 'i-layers', c: 'var(--accent)', cs: 'var(--accent-soft)' },
    { label: '图谱关系', value: s.edges, sub: Object.keys(s.rel_counter).length + ' 类语义关系', ic: 'i-link', c: 'var(--sage)', cs: 'var(--sage-soft)' },
    { label: '菜谱数据', value: recipes, sub: '支持增删改查与重建', ic: 'i-book', c: 'var(--blue)', cs: 'var(--blue-soft)' },
    { label: '食材词条', value: ingredients, sub: '含属性主表与别名映射', ic: 'i-leaf', c: 'var(--amber)', cs: 'var(--amber-soft)' },
  ];
  const grid = $('#statGrid');
  if (grid) grid.innerHTML = cards.map(c =>
    `<div class="stat"><div class="stat-ic" style="--c:${c.c};--cs:${c.cs}">${icon(c.ic)}</div>
      <div><div class="num">${fmt(c.value)}</div><div class="lbl">${c.label}</div><div class="sub">${c.sub}</div></div></div>`).join('');

  const renderBars = (container, counter, colorMap) => {
    if (!container) return;
    const entries = Object.entries(counter || {}).sort((a, b) => b[1] - a[1]);
    const max = Math.max(1, ...entries.map(e => e[1]));
    container.innerHTML = entries.map(([name, value]) => {
      const color = colorMap === true ? rawTypeColorVar(name) : (colorMap[name] || 'var(--accent)');
      return `<div class="bar-row"><span class="bar-name"><i class="bar-dot" style="background:${color}"></i>${esc(name)}</span>
        <div class="bar-track"><div class="bar-fill" data-w="${(value / max * 100).toFixed(1)}" style="--bar-c:${color}"></div></div>
        <span class="bar-val">${fmt(value)}</span></div>`;
    }).join('');
    requestAnimationFrame(() => requestAnimationFrame(() => {
      container.querySelectorAll('.bar-fill').forEach(el => { el.style.width = el.dataset.w + '%'; });
    }));
  };
  renderBars($('#entityBars'), s.type_counter, true);
  renderBars($('#relBars'), s.rel_counter, {
    '包含': '#4F6D9A', '属于': '#5E8C61', '搭配': '#D08A3E', '相克': '#C0604E',
    '适用': '#4E9A94', '具有功效': '#8B6BA8', '采用工序': '#BE9B2E', '替代': '#B96A3B',
  });
  const et = $('#entTotal'), rt = $('#relTotal');
  if (et) et.textContent = fmt(s.nodes);
  if (rt) rt.textContent = fmt(s.edges);

  renderGraphLegend();
  renderGraphFilters();
  renderSettingsInfo();
}

function renderEval() {
  const box = $('#evalCard'), mini = $('#evalMini');
  const ex = state.experiments || {};
  const s = ex.summary;
  if (box) {
    if (!s || !s.pure || !s.graph) {
      box.innerHTML = '<div class="eval-note">未找到评测产物 experiments/summary.json。运行 <code>python src/rag/evaluate.py</code> 与 <code>ablation.py</code> 后可在此展示结果。</div>';
    } else {
      const pct = v => (v * 100).toFixed(1);
      const p = s.pure, g = s.graph;
      const dAcc = ((g.accuracy - p.accuracy) * 100).toFixed(1);
      const dComp = ((g.completeness - p.completeness) * 100).toFixed(1);
      let html = `<div class="eval-compare">
        <div class="eval-box"><div class="eb-label">纯文本 RAG <span class="tag">基线</span></div><div class="eb-val">${pct(p.accuracy)}%</div><div class="eb-sub">准确率 · 完整度 ${pct(p.completeness)}% · 幻觉率 ${pct(p.hallucination)}%</div><div class="meter"><i data-w="${pct(p.accuracy)}"></i></div></div>
        <div class="eval-box hl"><div class="eb-label">图谱增强 RAG <span class="tag accent">本系统</span></div><div class="eb-val">${pct(g.accuracy)}%</div><div class="eb-sub">准确率 · 完整度 ${pct(g.completeness)}% · 幻觉率 ${pct(g.hallucination)}%</div><div class="meter"><i data-w="${pct(g.accuracy)}"></i></div></div>
      </div>
      <div class="eval-note">在 ${esc(g.n)} 道评测题上，引入图谱与规则推理后准确率提升 <b>+${dAcc} 个百分点</b>、完整度提升 <b>+${dComp} 个百分点</b>；抽取式生成让幻觉率保持在 ${pct(g.hallucination)}%。</div>`;
      const ab = ex.ablation;
      if (ab && ab.configs && ab.configs.length) {
        html += `<div class="eval-ablation"><div class="ab-row ab-head"><span></span><span>消融配置（A–H）</span><span>准确率</span><span>证据召回</span></div>` +
          ab.configs.map(c => {
            const hl = c.key === 'F' ? ' hl' : '';
            return `<div class="ab-row${hl}"><span class="ab-key">${esc(c.key)}</span><span class="ab-name" title="${esc(c.name)}">${esc(c.name)}</span>
              <div class="ab-cell"><div class="ab-track"><i style="width:${(c.accuracy * 100).toFixed(1)}%"></i></div><span class="ab-num">${(c.accuracy * 100).toFixed(1)}</span></div>
              <div class="ab-cell"><div class="ab-track hit"><i style="width:${(c.context_hit * 100).toFixed(1)}%"></i></div><span class="ab-num">${(c.context_hit * 100).toFixed(1)}</span></div></div>`;
          }).join('') + '</div>';
      }
      box.innerHTML = html;
      requestAnimationFrame(() => requestAnimationFrame(() => {
        box.querySelectorAll('.meter > i').forEach(el => { el.style.width = el.dataset.w + '%'; });
      }));
    }
  }
  if (mini) {
    if (!s || !s.pure || !s.graph) { mini.textContent = '暂无评测数据'; }
    else {
      const pct = v => (v * 100).toFixed(1) + '%';
      mini.innerHTML = `
        <div class="em-row"><span>回答准确率（纯文本 → 图谱增强）</span><b>${pct(s.pure.accuracy)} → ${pct(s.graph.accuracy)}</b></div>
        <div class="em-row"><span>知识点完整度</span><b>${pct(s.pure.completeness)} → ${pct(s.graph.completeness)}</b></div>
        <div class="em-row"><span>幻觉率</span><b>${pct(s.pure.hallucination)} → ${pct(s.graph.hallucination)}</b></div>
        <div class="em-row"><span>评测题数</span><b>${esc(s.graph.n)} 题</b></div>`;
    }
  }
}

function fillExample(inputId, value) {
  const el = document.getElementById(inputId);
  if (!el) return;
  el.value = value;
  el.dispatchEvent(new Event('input', { bubbles: true }));
}

function renderMetaDependent() {
  const m = state.meta;
  if (!m) return;
  if ($('#verText')) $('#verText').textContent = 'v' + m.version + ' · 本地离线运行';
  if ($('#aboutVer')) $('#aboutVer').textContent = 'v' + m.version + ' · ' + (m.tagline || '以图为谱，以问为鉴');
  document.title = m.name || '食鉴 · 烹饪知识图谱工作台';

  const chipHtml = (items, kind) => items.map(v => `<button class="chip" data-add="${esc(v)}" data-target="${kind}">${esc(v)}</button>`).join('');
  const alChips = $('#qaAllergyChips');
  if (alChips) alChips.innerHTML = chipHtml(m.allergens || [], 'qaAllergies');
  const pChips = $('#qaPeopleChips');
  if (pChips) pChips.innerHTML = chipHtml((m.people || []).slice(0, 8), 'qaPeople');

  const qaExamples = m.examples && m.examples.qa ? m.examples.qa : [];
  const exList = $('#qaExamples');
  if (exList) exList.innerHTML = qaExamples.map(q =>
    `<button class="example-item" data-ask="${esc(q)}">${icon('i-arrow-right')}<span>${esc(q)}</span></button>`).join('');
  const welcomeChips = $('#qaWelcomeChips');
  if (welcomeChips) welcomeChips.innerHTML = qaExamples.slice(0, 4).map(q =>
    `<button class="chip strong" data-ask="${esc(q)}">${esc(q)}</button>`).join('');

  const subEx = $('#subExamples');
  if (subEx) subEx.innerHTML = (m.examples && m.examples.substitute || []).map(v =>
    `<button class="chip" data-sub-example="${esc(v)}">${esc(v)}</button>`).join('');
  const dl = $('#ingredientList');
  if (dl) dl.innerHTML = (m.ingredients || []).map(i => `<option value="${esc(i.name)}">${esc(i.cat)}${i.group ? ' · ' + esc(i.group) : ''}</option>`).join('');

  const quick = $('#tabooQuick');
  if (quick) quick.innerHTML = '<span class="form-hint" style="margin:0 2px 0 0">快捷添加人群：</span>' + (m.people || []).slice(0, 7).map(v =>
    `<button class="chip" data-taboo-people="${esc(v)}">${esc(v)}</button>`).join('');
  const tEx = $('#tabooExamples');
  if (tEx) tEx.innerHTML = (m.examples && m.examples.taboo || []).map((ex, i) =>
    `<button class="chip" data-taboo-example="${i}">${esc(ex.label)}</button>`).join('');

  renderSettingsInfo();
}

function renderSettingsInfo() {
  const m = state.meta, s = state.stats;
  if ($('#siGraph') && s) $('#siGraph').textContent = fmt(s.nodes) + ' 节点 / ' + fmt(s.edges) + ' 关系';
  if ($('#siRecipes')) $('#siRecipes').textContent = m ? fmt(m.recipes) + ' 道' : '–';
  if ($('#siIngredients')) $('#siIngredients').textContent = m ? fmt(m.ingredients.length) + ' 种' : '–';
  if ($('#siAliases')) $('#siAliases').textContent = m ? fmt(m.aliases) + ' 组' : '–';
}

function renderSettings() {
  renderSettingsInfo();
  renderEval();
  refreshDesktopInfo();
}

/* ------------------------------ 知识图谱 ------------------------------ */
const graphState = {
  data: null, raw: null, selected: null, radius: 1,
  filters: new Set(Object.keys(TYPE_META)),
  reqId: 0, sim: null, zoom: null, svgSel: null, gRoot: null,
};

function radiusOf(d) {
  if (d.type === '菜谱') return 9;
  if (d.type === '食材') return 7;
  if (d.type === '调料') return 6;
  return 5.2;
}
const edgeId = (x) => (x && typeof x === 'object' ? x.id : x);

function bindGraphControls() {
  bindSuggest({
    wrap: $('.graph-search-wrap'), input: $('#graphSearch'), menu: $('#graphSuggest'),
    onPick: (it) => openGraphEntity(it.id),
    onEnterEmpty: (v) => openGraphEntity(v),
  });
  $('#radiusSeg').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-radius]');
    if (!b) return;
    graphState.radius = +b.dataset.radius;
    $$('#radiusSeg button').forEach(x => x.classList.toggle('active', x === b));
    const q = $('#graphSearch').value.trim();
    if (q) openGraphEntity(q);
  });
  $('#zoomIn').addEventListener('click', () => zoomBy(1.3));
  $('#zoomOut').addEventListener('click', () => zoomBy(1 / 1.3));
  $('#zoomFit').addEventListener('click', fitGraph);
  $('#graphExport').addEventListener('click', exportGraphPNG);
  window.addEventListener('resize', debounce(() => {
    if (state.tab === 'graph' && graphState.data && graphState.sim) graphState.sim.alpha(0.08).restart();
  }, 200));
}
function zoomBy(k) {
  if (graphState.svgSel && graphState.zoom) graphState.svgSel.transition().duration(200).call(graphState.zoom.scaleBy, k);
}
function fitGraph() {
  const { svgSel, zoom, sim } = graphState;
  if (!svgSel || !zoom || !sim) return;
  const nodes = sim.nodes();
  if (!nodes.length) return;
  const xs = nodes.map(n => n.x), ys = nodes.map(n => n.y);
  const minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs);
  const minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
  const stage = $('#graphStage');
  const W = stage.clientWidth || 800, H = stage.clientHeight || 520, pad = 56;
  const k = Math.min(2, Math.max(0.25, Math.min((W - pad * 2) / Math.max(maxX - minX, 1), (H - pad * 2) / Math.max(maxY - minY, 1))));
  const tx = W / 2 - k * (minX + maxX) / 2, ty = H / 2 - k * (minY + maxY) / 2;
  svgSel.transition().duration(380).call(zoom.transform, d3.zoomIdentity.translate(tx, ty).scale(k));
}

async function loadSample() {
  const token = ++graphState.reqId;
  try {
    const d = await api('/api/graph/sample?n=12');
    if (token !== graphState.reqId) return;
    renderGraph(d);
  } catch (e) { toast('示例图谱加载失败：' + e.message, 'err'); }
}

function renderGraph(data, opts) {
  opts = opts || {};
  const svgEl = document.getElementById('graph');
  if (!svgEl || typeof d3 === 'undefined') return;
  const stage = $('#graphStage');
  const sourceNodes = (data && Array.isArray(data.nodes)) ? data.nodes : [];
  const sourceEdges = (data && Array.isArray(data.edges)) ? data.edges : [];
  const ids = new Set(sourceNodes.map(n => n.id));
  const nodes = sourceNodes.map(n => Object.assign({}, n));
  const edges = sourceEdges.filter(e => ids.has(edgeId(e.source)) && ids.has(edgeId(e.target))).map(e => Object.assign({}, e));
  graphState.reqId++;
  graphState.data = { nodes: sourceNodes, edges: sourceEdges, stats: (data && data.stats) || { nodes: sourceNodes.length, edges: sourceEdges.length } };
  graphState.raw = { nodes: sourceNodes.map(n => Object.assign({}, n)), edges: sourceEdges.map(e => Object.assign({}, e)) };
  if (graphState.selected && !ids.has(graphState.selected)) { graphState.selected = null; }
  else if (graphState.selected && ids.has(graphState.selected)) { /* keep selection */ } else { /* null */ }
  if (!opts.keepDetail && !graphState.selected) resetNodeDetail();

  const empty = $('#graphEmpty');
  if (empty) empty.classList.toggle('show', nodes.length === 0);
  const meta = $('#graphMeta');
  if (meta) meta.textContent = '节点 ' + fmt(nodes.length) + ' · 关系 ' + fmt(edges.length) + (graphState.data.stats.truncated ? ' · 已截断' : '');

  const svg = d3.select(svgEl);
  svg.selectAll('*').remove();
  if (!nodes.length) { graphState.sim = null; return; }

  const W = stage.clientWidth || 800, H = stage.clientHeight || 520;
  const defs = svg.append('defs');
  const f = defs.append('filter').attr('id', 'node-shadow').attr('x', '-50%').attr('y', '-50%').attr('width', '200%').attr('height', '200%');
  f.append('feDropShadow').attr('dx', 0).attr('dy', 1.4).attr('stdDeviation', 1.4).attr('flood-color', 'rgba(20, 12, 6, .28)');

  const gRoot = svg.append('g');
  const zoom = d3.zoom().scaleExtent([0.25, 4]).on('zoom', (ev) => { gRoot.attr('transform', ev.transform); });
  svg.call(zoom).on('dblclick.zoom', null);
  svg.call(zoom.transform, d3.zoomIdentity);
  graphState.svgSel = svg; graphState.zoom = zoom; graphState.gRoot = gRoot;

  const link = gRoot.append('g').attr('class', 'links').selectAll('line').data(edges).join('line')
    .attr('class', 'link');
  const linkLabel = gRoot.append('g').attr('class', 'link-labels').selectAll('text').data(edges).join('text')
    .attr('class', 'link-label').text(d => d.relation || '');

  const node = gRoot.append('g').attr('class', 'nodes').selectAll('g').data(nodes, d => d.id).join('g')
    .attr('class', d => 'node' + (graphState.filters.has(d.type) ? '' : ' type-off') + (d.id === graphState.selected ? ' selected' : '')
      + ((nodes.length > 72 && d.type !== '菜谱' && d.type !== '食材') ? ' minor' : ''));
  node.append('circle')
    .attr('r', radiusOf)
    .attr('fill', d => typeColor(d.type))
    .attr('filter', 'url(#node-shadow)');
  node.append('text')
    .attr('x', d => radiusOf(d) + 5).attr('y', 4)
    .text(d => d.id);

  const sim = d3.forceSimulation(nodes)
    .force('link', d3.forceLink(edges).id(d => d.id)
      .distance(l => l.relation === '包含' ? 56 : (l.relation === '替代' || l.relation === '相克') ? 112 : 78)
      .strength(l => l.relation === '包含' ? 0.32 : 0.6))
    .force('charge', d3.forceManyBody().strength(d => d.type === '菜谱' ? -320 : -180).distanceMax(720))
    .force('center', d3.forceCenter(W / 2, H / 2))
    .force('collide', d3.forceCollide(d => radiusOf(d) + 11))
    .force('x', d3.forceX(W / 2).strength(0.045))
    .force('y', d3.forceY(H / 2).strength(0.045));
  graphState.sim = sim;

  const neighborsOf = (d) => {
    const set = new Set([d.id]);
    edges.forEach(e => {
      const s = edgeId(e.source), t = edgeId(e.target);
      if (s === d.id) set.add(t);
      if (t === d.id) set.add(s);
    });
    return set;
  };
  const isIncident = (l, id) => edgeId(l.source) === id || edgeId(l.target) === id;

  function highlight(d) {
    const nb = neighborsOf(d);
    node.classed('hl', n => nb.has(n.id) && n.id !== d.id)
        .classed('dim', n => !nb.has(n.id));
    link.classed('hl', l => isIncident(l, d.id)).classed('dim', l => !isIncident(l, d.id));
    linkLabel.classed('show', l => isIncident(l, d.id));
  }
  function clearHighlight() {
    node.classed('hl', false).classed('dim', false);
    link.classed('hl', false).classed('dim', false);
    linkLabel.classed('show', false);
  }

  node.call(d3.drag()
    .on('start', (e, d) => { if (!e.active) sim.alphaTarget(0.25).restart(); d.fx = d.x; d.fy = d.y; })
    .on('drag', (e, d) => { d.fx = e.x; d.fy = e.y; })
    .on('end', (e, d) => { if (!e.active) sim.alphaTarget(0); d.fx = null; d.fy = null; }))
    .on('mouseenter', (e, d) => highlight(d))
    .on('mouseleave', () => clearHighlight())
    .on('click', (e, d) => { if (e.defaultPrevented) return; e.stopPropagation(); selectGraphNode(d.id); })
    .on('dblclick', (e, d) => { e.preventDefault(); e.stopPropagation(); expandNode(d.id); });

  svg.on('click', () => { clearHighlight(); });

  sim.on('tick', () => {
    link.attr('x1', d => d.source.x).attr('y1', d => d.source.y).attr('x2', d => d.target.x).attr('y2', d => d.target.y);
    linkLabel.attr('x', d => (d.source.x + d.target.x) / 2).attr('y', d => (d.source.y + d.target.y) / 2 - 4);
    node.attr('transform', d => 'translate(' + d.x + ',' + d.y + ')');
  });
  applyGraphFilters();
}

function applyGraphFilters() {
  const svg = d3.select('#graph');
  if (!svg || !graphState.data) return;
  svg.selectAll('.node')
    .classed('type-off', d => !graphState.filters.has(d.type));
  svg.selectAll('.link')
    .classed('type-off', d => {
      const byId = {};
      (graphState.raw.nodes || []).forEach(n => { byId[n.id] = n.type; });
      return !graphState.filters.has(byId[edgeId(d.source)]) || !graphState.filters.has(byId[edgeId(d.target)]);
    });
}

function renderGraphFilters() {
  const box = $('#graphFilters');
  if (!box || !state.stats) return;
  const tc = state.stats.type_counter || {};
  const types = Object.keys(TYPE_META).filter(t => tc[t]);
  types.forEach(t => graphState.filters.add(t));
  box.innerHTML = types.map(t =>
    `<button class="filter-chip${graphState.filters.has(t) ? '' : ' off'}" data-type="${esc(t)}" style="--fc:${rawTypeColorVar(t)}">
      <span class="f-dot"></span>${esc(t)}<span class="f-n">${fmt(tc[t])}</span></button>`).join('');
  if (!box.dataset.bound) {
    box.dataset.bound = '1';
    box.addEventListener('click', (e) => {
      const b = e.target.closest('.filter-chip');
      if (!b) return;
      const t = b.dataset.type;
      if (graphState.filters.has(t)) graphState.filters.delete(t); else graphState.filters.add(t);
      b.classList.toggle('off', !graphState.filters.has(t));
      applyGraphFilters();
    });
  }
}

function renderGraphLegend() {
  const box = $('#graphLegend');
  if (!box || !state.stats) return;
  const tc = state.stats.type_counter || {};
  box.innerHTML = Object.keys(TYPE_META).filter(t => tc[t]).map(t =>
    `<div class="legend-item"><span class="legend-dot" style="--lc:${typeColor(t)}"></span><b>${esc(t)}</b><span class="n">${fmt(tc[t])}</span></div>`).join('');
}

async function selectGraphNode(id, opts) {
  opts = opts || {};
  graphState.selected = id;
  d3.select('#graph').selectAll('.node').classed('selected', d => d.id === id);
  if (!opts.alreadyShown) await showNode(id);
}

async function expandNode(name) {
  try {
    const d = await api('/api/subgraph?name=' + encodeURIComponent(name) + '&radius=1');
    if (!graphState.raw) { renderGraph(d); return; }
    const nodeMap = new Map(graphState.raw.nodes.map(n => [n.id, n]));
    (d.nodes || []).forEach(n => { if (!nodeMap.has(n.id)) nodeMap.set(n.id, n); });
    if (nodeMap.size > 280) { toast('节点数量较多，请先用搜索聚焦到具体实体', 'warn'); return; }
    const edgeMap = new Map();
    graphState.raw.edges.forEach(e => edgeMap.set(edgeId(e.source) + '|' + e.relation + '|' + edgeId(e.target), e));
    (d.edges || []).forEach(e => { const k = edgeId(e.source) + '|' + e.relation + '|' + edgeId(e.target); if (!edgeMap.has(k)) edgeMap.set(k, e); });
    graphState.selected = name;
    renderGraph({ nodes: Array.from(nodeMap.values()), edges: Array.from(edgeMap.values()), stats: { nodes: nodeMap.size, edges: edgeMap.size, expanded: true } }, { keepDetail: true });
    await showNode(name);
  } catch (e) { toast('展开邻居失败：' + e.message, 'err'); }
}

function resetNodeDetail() {
  const box = $('#nodeDetail'), def = $('#graphSideDefault');
  if (box) { box.style.display = 'none'; box.innerHTML = ''; }
  if (def) def.style.display = '';
}

function relGroupHtml(title, rows) {
  if (!rows || !rows.length) return '';
  const groups = {};
  rows.forEach(r => { (groups[r.rel] = groups[r.rel] || []).push(r); });
  let html = `<div class="rel-group"><h4>${esc(title)}<span>${rows.length}</span></h4><div class="rel-list">`;
  const LIMIT = 10;
  Object.keys(groups).forEach(rel => {
    const list = groups[rel];
    list.forEach((r, i) => {
      const hide = i >= LIMIT ? ' style="display:none"' : '';
      html += `<button class="rel-item clickable${i >= LIMIT ? ' rel-more' : ''}" data-rel-target="${esc(r.other)}"${hide}>
        <span class="rel-name">${esc(rel)}</span><span class="rel-target">${esc(r.other)}</span>
        <span class="rel-type">${esc(r.type || '')}</span></button>`;
    });
    if (list.length > LIMIT) html += `<button class="mini-btn rel-toggle" style="align-self:flex-start;margin-top:2px">展开全部 ${list.length} 条</button>`;
  });
  html += '</div></div>';
  return html;
}

/* 演示脚本与节点点击共用：展示节点详情（保持 #nodeDetail display:block 契约） */
async function showNode(name) {
  let d;
  try {
    d = await api('/api/node?name=' + encodeURIComponent(name));
  } catch (e) {
    toast('未找到实体「' + name + '」', 'warn');
    return;
  }
  const box = document.getElementById('nodeDetail');
  const def = document.getElementById('graphSideDefault');
  if (!box) return;
  if (def) def.style.display = 'none';
  const type = (d.attrs && d.attrs.type) || '实体';
  const c = rawTypeColorVar(type);
  const attrs = [];
  if (d.attrs.cat) attrs.push(`<span class="chip static">类别 ${esc(d.attrs.cat)}</span>`);
  if (d.attrs.nature) attrs.push(`<span class="chip static sage">性味 ${esc(d.attrs.nature)}</span>`);
  if (d.attrs.allergen && d.attrs.allergen !== '无') attrs.push(`<span class="chip static amber">过敏源 ${esc(d.attrs.allergen)}</span>`);
  attrs.push(`<span class="chip static blue">出边 ${d.out.length}</span><span class="chip static">入边 ${d.in.length}</span>`);
  let html = `<div class="node-head"><span class="badge" style="--bc:${c}">${esc(type)}</span><h3>${esc(d.id)}</h3></div>
    <div class="attr-chips">${attrs.join('')}</div>`;
  html += relGroupHtml('出边关系', d.out.map(r => ({ rel: r.relation, other: r.target, type: r.target_type })));
  html += relGroupHtml('入边关系', d.in.map(r => ({ rel: r.relation, other: r.source, type: r.source_type })));
  html += `<div class="node-actions">
      <button class="btn primary sm" id="ndCenter">${icon('i-graph')}以此为中心展开</button>
      <button class="btn ghost sm" id="ndAsk">${icon('i-chat')}问一句</button>
    </div>`;
  box.innerHTML = html;
  box.style.display = 'block';
  if (def) def.style.display = 'none';

  box.querySelectorAll('.rel-toggle').forEach(btn => btn.addEventListener('click', () => {
    const list = btn.parentElement;
    list.querySelectorAll('.rel-more').forEach(el => { el.style.display = el.style.display === 'none' ? '' : 'none'; });
    const expanded = btn.textContent.indexOf('收起') === 0;
    if (expanded) btn.textContent = '展开全部 ' + list.querySelectorAll('.rel-item').length + ' 条';
    else btn.textContent = '收起';
  }));
  box.querySelectorAll('[data-rel-target]').forEach(btn => btn.addEventListener('click', () => {
    const nm = btn.dataset.relTarget;
    if (graphState.raw && graphState.raw.nodes.some(n => n.id === nm)) {
      selectGraphNode(nm);
    } else {
      openGraphEntity(nm);
    }
  }));
  const ndCenter = box.querySelector('#ndCenter');
  if (ndCenter) ndCenter.addEventListener('click', () => { $('#graphSearch').value = d.id; openGraphEntity(d.id); });
  const ndAsk = box.querySelector('#ndAsk');
  if (ndAsk) ndAsk.addEventListener('click', () => {
    let q;
    if (type === '菜谱') q = d.id + '怎么做？';
    else if (type === '食材' || type === '调料') q = '用' + d.id + '能做什么菜？';
    else q = '含有' + d.id + '的菜有哪些？';
    activateTab('qa');
    fillAndAskQA(q);
  });
}

function exportGraphPNG() {
  const svgEl = document.getElementById('graph');
  if (!svgEl || !graphState.data || !graphState.data.nodes.length) { toast('当前没有可导出的图谱', 'warn'); return; }
  const stage = $('#graphStage');
  const W = stage.clientWidth || 800, H = stage.clientHeight || 520;
  const clone = svgEl.cloneNode(true);
  const origEls = svgEl.querySelectorAll('*'), cloneEls = clone.querySelectorAll('*');
  const props = ['fill', 'stroke', 'stroke-width', 'stroke-opacity', 'opacity', 'font-size', 'font-family', 'font-weight', 'font-style', 'stroke-dasharray'];
  origEls.forEach((el, i) => {
    const c = cloneEls[i];
    if (!c) return;
    const cs = getComputedStyle(el);
    props.forEach(p => { const v = cs.getPropertyValue(p); if (v) c.style.setProperty(p, v); });
  });
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  clone.setAttribute('width', W); clone.setAttribute('height', H);
  const bg = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  bg.setAttribute('width', '100%'); bg.setAttribute('height', '100%');
  bg.setAttribute('fill', getComputedStyle(document.documentElement).getPropertyValue('--surface-2').trim() || '#F7F2E8');
  clone.insertBefore(bg, clone.firstChild);
  const xml = new XMLSerializer().serializeToString(clone);
  const img = new Image();
  img.onload = () => {
    const canvas = document.createElement('canvas');
    canvas.width = W * 2; canvas.height = H * 2;
    const ctx = canvas.getContext('2d');
    ctx.scale(2, 2);
    ctx.drawImage(img, 0, 0, W, H);
    canvas.toBlob(blob => {
      if (!blob) { toast('导出失败', 'err'); return; }
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = '食鉴知识图谱.png';
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
      toast('图谱已导出为 PNG', 'ok');
    });
  };
  img.onerror = () => toast('导出失败', 'err');
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(xml);
}

/* ------------------------------ RAG 问答 ------------------------------ */
function renderAnswer(text) {
  const lines = String(text == null ? '' : text).split(/\r?\n/);
  const out = [];
  lines.forEach(raw => {
    const t = raw.trim();
    if (!t) return;
    if (/^【.*】$/.test(t)) { out.push('<div class="ans-h">' + esc(t) + '</div>'); return; }
    if (t.indexOf('■') === 0) {
      out.push('<div class="ans-dish">' + esc(t.replace(/^■\s*/, '■ ')) + '</div>');
      return;
    }
    if (/^(食材|简介)：/.test(t)) { out.push('<div class="ans-kv">' + esc(t) + '</div>'); return; }
    const m = t.match(/^风险等级：(.+)$/);
    if (m) {
      const lv = m[1].trim().charAt(0);
      const cls = lv === '高' ? 'risk-high' : lv === '中' ? 'risk-mid' : 'risk-low';
      out.push('<div class="ans-risk">风险等级：<span class="' + cls + '">' + esc(m[1].trim()) + '</span></div>');
      return;
    }
    if (/^-\s+/.test(t)) {
      out.push('<div class="ans-li">' + esc(t.replace(/^-\s+/, '')).replace(/^\[(高|中|低)\]/, '<b>[$1]</b>') + '</div>');
      return;
    }
    out.push('<div class="ans-p">' + esc(t) + '</div>');
  });
  return out.join('') || '<div class="ans-p">（空回答）</div>';
}

function hideQaWelcome() {
  const w = document.getElementById('qaWelcome');
  if (w) w.remove();
}
function scrollChat() {
  const s = document.getElementById('qaMessages');
  if (s) s.scrollTop = s.scrollHeight;
}
function appendUserMsg(question, profile) {
  hideQaWelcome();
  const box = document.getElementById('qaMessages');
  const wrap = document.createElement('div');
  wrap.className = 'msg user';
  const chips = [];
  (profile.allergies || []).forEach(a => chips.push('<span class="chip static">过敏 · ' + esc(a) + '</span>'));
  (profile.people || []).forEach(p => chips.push('<span class="chip static">人群 · ' + esc(p) + '</span>'));
  wrap.innerHTML = '<div><div class="msg-bubble"></div>' + (chips.length ? '<div class="msg-profile">' + chips.join('') + '</div>' : '') + '</div>';
  wrap.querySelector('.msg-bubble').textContent = question;
  box.appendChild(wrap);
  scrollChat();
}
function appendPending() {
  hideQaWelcome();
  const box = document.getElementById('qaMessages');
  const wrap = document.createElement('div');
  wrap.className = 'msg assistant msg-pending';
  wrap.innerHTML = '<div class="msg-avatar">鉴</div><div class="msg-main"><div class="msg-meta"><b>食鉴助手</b></div>' +
    '<div class="msg-body"><span class="dots"><i></i><i></i><i></i></span><span>正在识别意图、检索图谱与菜谱…</span></div></div>';
  box.appendChild(wrap);
  scrollChat();
  return wrap;
}
function appendAssistantMsg(r, question) {
  hideQaWelcome();
  const box = document.getElementById('qaMessages');
  const intent = INTENT_META[r.intent] || { label: r.intent || '问答', color: 'var(--accent)' };
  const prev = document.getElementById('qaAnswer');
  if (prev) prev.removeAttribute('id');

  const wrap = document.createElement('div');
  wrap.className = 'msg assistant';
  let evidence = '';
  if (Array.isArray(r.evidence) && r.evidence.length) {
    evidence = '<div class="evidence"><span class="ev-label">依据</span>' +
      r.evidence.slice(0, 8).map(n => '<button class="chip strong" data-evidence="' + esc(n) + '">' + esc(n) + '</button>').join('') + '</div>';
  }
  const cites = Array.isArray(r.citations) ? r.citations : [];
  const facts = Array.isArray(r.graph_facts) ? r.graph_facts : [];
  let trace = '';
  if (cites.length || facts.length) {
    let body = '';
    if (cites.length) {
      body += '<div class="trace-sec"><h5>BM25 文本召回 · TOP ' + Math.min(cites.length, 5) + '</h5>' +
        cites.slice(0, 5).map(c => {
          const tags = []
            .concat((c.flavors || []).slice(0, 2).map(f => '口味 ' + f))
            .concat((c.effects || []).slice(0, 2).map(f => '功效 ' + f)).join(' · ');
          return '<div class="cite-row"><b>' + esc(c.name) + '</b><small>' + esc(tags || ((c.ingredients || []).slice(0, 4).join('、'))) + '</small><span class="cite-score">' + esc(c.score) + '</span></div>';
        }).join('') + '</div>';
    }
    if (facts.length) {
      body += '<div class="trace-sec"><h5>图谱结构化事实 · ' + facts.length + ' 条</h5>' +
        facts.slice(0, 8).map(f => '<div class="fact-line">' + esc(f) + '</div>').join('') + '</div>';
    }
    trace = '<details class="trace"><summary>查看检索线索<span> · ' + cites.length + ' 条引用 · ' + facts.length + ' 条图谱事实</span></summary><div class="trace-body">' + body + '</div></details>';
  }

  wrap.innerHTML = `
    <div class="msg-avatar">鉴</div>
    <div class="msg-main">
      <div class="msg-meta"><b>食鉴助手</b>
        <span class="badge" style="--bc:${intent.color}">${esc(intent.label)}</span>
        ${r.grounded === false ? '<span class="tag warn">生成式</span>' : ''}
        <span class="time">${timeNow()}${r.elapsed_ms != null ? ' · ' + esc(r.elapsed_ms) + ' ms' : ''}</span>
      </div>
      <div class="msg-body"><div class="answer" id="qaAnswer"></div></div>
      ${evidence}
      ${trace}
      <div class="msg-actions"><button class="mini-btn copy-btn">${icon('i-copy')}复制回答</button></div>
    </div>`;
  wrap.querySelector('#qaAnswer').innerHTML = renderAnswer(r.answer);
  wrap.querySelectorAll('[data-evidence]').forEach(btn => btn.addEventListener('click', () => openEvidence(btn.dataset.evidence)));
  const copyBtn = wrap.querySelector('.copy-btn');
  if (copyBtn) copyBtn.addEventListener('click', () => copyText(r.answer || '', copyBtn));
  box.appendChild(wrap);
  scrollChat();
}

function appendQaError(message) {
  const box = document.getElementById('qaMessages');
  const wrap = document.createElement('div');
  wrap.className = 'msg assistant';
  wrap.innerHTML = `<div class="msg-avatar">鉴</div><div class="msg-main"><div class="msg-meta"><b>食鉴助手</b></div>
    <div class="msg-body" style="border-left:3px solid var(--danger)">请求没有成功：${esc(message)}。请稍后重试，或检查本地服务是否仍在运行。</div></div>`;
  box.appendChild(wrap);
  scrollChat();
}

function copyText(text, btn) {
  const done = () => {
    if (btn) { const old = btn.innerHTML; btn.innerHTML = icon('i-check') + '已复制'; setTimeout(() => { btn.innerHTML = old; }, 1500); }
    else toast('已复制到剪贴板', 'ok');
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
  } else fallbackCopy(text, done);
}
function fallbackCopy(text, done) {
  const ta = document.createElement('textarea');
  ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
  document.body.appendChild(ta); ta.select();
  try { document.execCommand('copy'); done(); } catch (e) { toast('复制失败，请手动选择文本', 'warn'); }
  ta.remove();
}

async function openEvidence(name) {
  try {
    const list = await api('/api/recipes?q=' + encodeURIComponent(name) + '&limit=20');
    const r = (Array.isArray(list) ? list : []).find(x => x.name === name);
    if (r) { openRecipeView(r.id); return; }
  } catch (e) { /* fall through */ }
  openGraphEntity(name);
}

async function openRecipeView(id) {
  try {
    const r = await api('/api/recipes/' + encodeURIComponent(id));
    renderRecipeView(r);
    const dlg = document.getElementById('recipeViewDialog');
    if (!dlg.open) dlg.showModal();
  } catch (e) { toast('读取菜谱失败：' + e.message, 'err'); }
}

function renderRecipeView(r) {
  document.getElementById('viewTitle').textContent = r.name;
  document.getElementById('viewSub').textContent = `${r.id} · ${r.cuisine || '—'} · ${r.difficulty || '—'} · ${r.cooking_time || '–'} 分钟 · ${r.servings || '–'} 人份`;
  const chips = [];
  (r.flavors || []).forEach(f => chips.push('<span class="chip static">口味 ' + esc(f) + '</span>'));
  (r.effects || []).forEach(f => chips.push('<span class="chip static blue">功效 ' + esc(f) + '</span>'));
  (r.suitable_for || []).forEach(f => chips.push('<span class="chip static sage">适宜 ' + esc(f) + '</span>'));
  (r.taboos || []).forEach(t => chips.push('<span class="chip static amber">' + esc(t.detail || t.type || t) + '</span>'));
  let html = '';
  if (r.description) html += '<p class="side-p" style="margin-bottom:10px">' + esc(r.description) + '</p>';
  if (chips.length) html += '<div class="view-meta">' + chips.join('') + '</div>';
  html += '<div class="view-sec"><h4>食材与调料（' + (r.ingredients || []).length + '）</h4><table class="ing-table"><thead><tr><th>名称</th><th>用量</th><th>分类</th></tr></thead><tbody>' +
    (r.ingredients || []).map(i => '<tr><td>' + esc(i.name) + '</td><td>' + esc(i.amount || '适量') + '</td><td>' + esc(i.category || '') + '</td></tr>').join('') + '</tbody></table></div>';
  html += '<div class="view-sec"><h4>做法步骤</h4><ol class="step-list">' +
    (r.steps || []).map((s, i) => '<li><i>' + (i + 1) + '</i><span>' + esc(s) + '</span></li>').join('') + '</ol></div>';
  document.getElementById('viewBody').innerHTML = html;
}

async function askQA(questionOverride) {
  if (state.qa.busy) { toast('正在作答中，请稍候', 'warn'); return; }
  const input = document.getElementById('qaQuestion');
  const question = String(questionOverride != null ? questionOverride : (input ? input.value : '')).trim();
  if (!question) { toast('先输入一个问题吧', 'warn'); if (input) input.focus(); return; }
  if (input && questionOverride == null) { input.value = ''; autoGrow(input); }
  const profile = {};
  const al = $('#qaAllergies'), pe = $('#qaPeople');
  if (al && al.value.trim()) profile.allergies = splitTokens(al.value);
  if (pe && pe.value.trim()) profile.people = splitTokens(pe.value);

  state.qa.busy = true;
  const sendBtn = $('#qaSend');
  if (sendBtn) sendBtn.disabled = true;
  appendUserMsg(question, profile);
  const pending = appendPending();
  try {
    const r = await post('/api/qa', { question: question, profile: profile });
    pending.remove();
    appendAssistantMsg(r, question);
  } catch (e) {
    pending.remove();
    appendQaError(e.message);
  } finally {
    state.qa.busy = false;
    if (sendBtn) sendBtn.disabled = false;
    if (input) input.focus();
  }
}

function fillAndAskQA(q) {
  const input = document.getElementById('qaQuestion');
  if (input) { input.value = q; autoGrow(input); }
  return askQA(q);
}

function autoGrow(el) {
  el.style.height = 'auto';
  el.style.height = Math.min(130, el.scrollHeight) + 'px';
}

function bindQA() {
  const input = $('#qaQuestion');
  const send = $('#qaSend');
  if (input) {
    input.addEventListener('input', () => autoGrow(input));
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); askQA(); }
    });
  }
  if (send) send.addEventListener('click', () => askQA());
  const clear = $('#qaClear');
  if (clear) clear.addEventListener('click', () => {
    const box = $('#qaMessages');
    if (!box) return;
    box.innerHTML = `<div class="chat-empty" id="qaWelcome">
        <div class="chat-empty-mark"><img src="/static/icon.png" alt=""></div>
        <h3>有什么想问的？</h3>
        <p>菜谱检索、食材替代、饮食禁忌……试试下面的问题，或者在下方直接输入。</p>
        <div class="chips center" id="qaWelcomeChips"></div></div>`;
    renderMetaDependent();
    toast('对话已清空', 'ok');
  });
  // 问题 / 示例 / 画像快捷芯片（事件委托）
  document.addEventListener('click', (e) => {
    const ask = e.target.closest('[data-ask]');
    if (ask) { fillAndAskQA(ask.dataset.ask); return; }
    const add = e.target.closest('[data-add]');
    if (add) { appendToken(document.getElementById(add.dataset.target), add.dataset.add); return; }
  });
  ['qaAllergies', 'qaPeople', 'qaQuestion'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('keydown', (e) => { if (e.key === 'Enter' && id === 'qaQuestion' && !e.shiftKey && !e.isComposing) { e.preventDefault(); askQA(); } });
  });
}

function appendToken(input, value) {
  if (!input) return;
  const tokens = splitTokens(input.value);
  if (!tokens.some(t => t === value)) tokens.push(value);
  input.value = tokens.join(',');
  input.dispatchEvent(new Event('input', { bubbles: true }));
  input.focus();
}

/* ------------------------------ 食材替代 ------------------------------ */
function bindSub() {
  const btn = $('#subBtn');
  if (btn) btn.addEventListener('click', askSub);
  const ing = $('#subIng');
  if (ing) ing.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); askSub(); } });
  const ex = $('#subExamples');
  if (ex) ex.addEventListener('click', (e) => {
    const b = e.target.closest('[data-sub-example]');
    if (!b) return;
    $('#subIng').value = b.dataset.subExample;
    askSub();
  });
}

async function askSub() {
  const ingEl = $('#subIng');
  if (!ingEl) return;
  const ing = ingEl.value.trim();
  if (!ing) { toast('请填写待替代食材', 'warn'); ingEl.focus(); return; }
  const body = { ingredient: ing };
  const al = $('#subAllergies') ? $('#subAllergies').value.trim() : '';
  const dish = $('#subDish') ? $('#subDish').value.trim() : '';
  if (al) body.allergies = splitTokens(al);
  if (dish) body.dish = splitTokens(dish);
  const box = $('#subResult');
  box.innerHTML = `<div class="empty-card"><span class="dots"><i></i><i></i><i></i></span><p style="margin-top:10px">正在按属性相似度与替代关系推理…</p></div>`;
  try {
    const r = await post('/api/substitute', body);
    renderSubResult(r);
  } catch (e) {
    box.innerHTML = `<div class="empty-card">${icon('i-alert')}<b>推荐失败</b>${esc(e.message)}</div>`;
  }
}

function renderSubResult(r) {
  const box = $('#subResult');
  const alts = Array.isArray(r.alternatives) ? r.alternatives : [];
  if (!alts.length) {
    box.innerHTML = `<div class="empty-card">${icon('i-swap')}<b>「${esc(r.ingredient || r.query || '')}」暂无可推荐替代</b>` +
      (r.recognized ? '主表中的同组候选均与过敏源或菜品食材冲突，或暂无合适候选。' : '食材主表尚未收录该食材。可以试试：五花肉、牛奶、鸡蛋、猪肉、牛肉。') + '</div>';
    return;
  }
  const s = r.source || {};
  const chips = [];
  if (s.group) chips.push('<span class="chip static strong">分组 ' + esc(s.group) + '</span>');
  if (s.nature) chips.push('<span class="chip static sage">性味 ' + esc(s.nature) + '</span>');
  (s.flavors || []).forEach(f => chips.push('<span class="chip static">口味 ' + esc(f) + '</span>'));
  (s.effects || []).forEach(f => chips.push('<span class="chip static blue">功效 ' + esc(f) + '</span>'));
  (s.nutrition || []).forEach(f => chips.push('<span class="chip static">营养 ' + esc(f) + '</span>'));
  if (s.allergen && s.allergen !== '无') chips.push('<span class="chip static amber">过敏源 ' + esc(s.allergen) + '</span>');
  if (r.allergies && r.allergies.length) chips.push('<span class="chip static danger">已排除过敏：' + esc(r.allergies.join('、')) + '</span>');
  if (r.dish && r.dish.length) chips.push('<span class="chip static">菜中食材：' + esc(r.dish.join('、')) + '</span>');

  let html = `<div class="card" style="margin-bottom:14px">
      <div class="card-head" style="margin-bottom:8px"><div><h3>「${esc(r.ingredient)}」的替代推荐</h3>
      <p>共 ${alts.length} 个候选 · 显式替代优先，其次按口味 / 功效 / 营养 / 性味相似度打分 · 用时 ${r.elapsed_ms != null ? esc(r.elapsed_ms) + ' ms' : '–'}</p></div></div>
      <div class="sub-source" style="margin-bottom:0">${chips.join('')}</div></div>`;
  html += '<div class="alt-grid">' + alts.map((a, i) => {
    const w = Math.max(6, Math.min(100, Number(a.score) || 0));
    const tags = (a.explicit ? '<span class="tag accent">主表显式推荐</span>' : '<span class="tag">属性相似度</span>') +
      ((Number(a.score) || 0) < 50 ? '<span class="tag warn">含不利因素</span>' : '');
    return `<div class="alt" style="animation-delay:${i * 45}ms">
        <div class="alt-top"><div class="alt-rank">${i + 1}</div><div class="alt-name">${esc(a.name)}</div><div class="alt-tags">${tags}</div></div>
        <div class="alt-reason">${esc(a.reason || '')}</div>
        <div class="alt-score"><div class="bar-track"><div class="bar-fill" style="width:${w}%"></div></div><span class="sc">${esc(a.score)}</span></div>
      </div>`;
  }).join('') + '</div>';
  box.innerHTML = html;
}

/* ------------------------------ 禁忌校验 ------------------------------ */
function bindTaboo() {
  const btn = $('#tabooBtn');
  if (btn) btn.addEventListener('click', askTaboo);
  ['tabooIng', 'tabooPeople', 'tabooAllergies'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); askTaboo(); } });
  });
  document.addEventListener('click', (e) => {
    const p = e.target.closest('[data-taboo-people]');
    if (p) { appendToken(document.getElementById('tabooPeople'), p.dataset.tabooPeople); return; }
    const ex = e.target.closest('[data-taboo-example]');
    if (ex) {
      const list = (state.meta && state.meta.examples && state.meta.examples.taboo) || [];
      const item = list[+ex.dataset.tabooExample];
      if (item) {
        fillExample('tabooIng', (item.ingredients || []).join(','));
        fillExample('tabooPeople', (item.people || []).join(','));
        fillExample('tabooAllergies', (item.allergies || []).join(','));
        askTaboo();
      }
    }
  });
}

function fillTabooExample(example) {
  const list = (state.meta && state.meta.examples && state.meta.examples.taboo) || [];
  const hit = list.find(x => (x.label || '').indexOf(example) >= 0 || (x.people || []).indexOf(example) >= 0);
  if (hit) {
    fillExample('tabooIng', (hit.ingredients || []).join(','));
    fillExample('tabooPeople', (hit.people || []).join(','));
    fillExample('tabooAllergies', (hit.allergies || []).join(','));
  } else {
    fillExample('tabooPeople', example);
  }
  askTaboo();
}

async function askTaboo() {
  const ingEl = $('#tabooIng');
  if (!ingEl) return;
  const ingredients = splitTokens(ingEl.value);
  if (!ingredients.length) { toast('请填写至少一种食材', 'warn'); ingEl.focus(); return; }
  const profile = {};
  const al = $('#tabooAllergies') ? $('#tabooAllergies').value.trim() : '';
  const pe = $('#tabooPeople') ? $('#tabooPeople').value.trim() : '';
  if (al) profile.allergies = splitTokens(al);
  if (pe) profile.people = splitTokens(pe);
  const box = $('#tabooResult');
  box.innerHTML = `<div class="empty-card"><span class="dots"><i></i><i></i><i></i></span><p style="margin-top:10px">正在按过敏源、忌口、人群体质与相克规则校验…</p></div>`;
  try {
    const r = await post('/api/taboo', { ingredients: ingredients, profile: profile });
    renderTabooResult(r, ingredients);
  } catch (e) {
    box.innerHTML = `<div class="empty-card">${icon('i-alert')}<b>校验失败</b>${esc(e.message)}</div>`;
  }
}

function renderTabooResult(r, inputIngredients) {
  const box = $('#tabooResult');
  const risk = r.risk_level || '无';
  const cls = { '高': 'risk-high', '中': 'risk-mid', '低': 'risk-low', '无': 'risk-none' }[risk] || 'risk-none';
  const desc = { '高': '存在高风险项，建议调整食材或避免食用。', '中': '存在需慎食项，建议减量或替换。', '低': '存在轻微提示，留意即可。', '无': '未发现明显禁忌，可放心食用。' }[risk] || '';
  const warnings = r.warnings || [], suggestions = r.suggestions || [], checked = r.checked_ingredients || [];
  let html = `<div class="result-banner ${cls}">
      <div class="risk-badge">${esc(risk)}<small>风险</small></div>
      <div><h3>风险等级：${esc(risk)}</h3><p>${esc(desc)} 已校验 ${checked.length} 种已收录食材${checked.length < (inputIngredients || []).length ? '（另有 ' + ((inputIngredients || []).length - checked.length) + ' 种未收录）' : ''}，用时 ${r.elapsed_ms != null ? esc(r.elapsed_ms) + ' ms' : '–'}。</p></div>
      <div class="rb-meta">${warnings.length ? '<span class="tag danger">' + warnings.length + ' 条警告</span>' : '<span class="tag ok">无警告</span>'}${suggestions.length ? '<span class="tag accent">' + suggestions.length + ' 条建议</span>' : ''}</div>
    </div>`;

  const inChips = (inputIngredients || []).map(n => checked.indexOf(n) >= 0
    ? '<span class="chip static sage">' + esc(n) + '</span>'
    : '<span class="chip static">' + esc(n) + ' <small style="opacity:.6">未收录</small></span>').join('');
  if (inChips) html += `<div class="card" style="margin-bottom:14px;padding:13px 16px"><div class="sub-source" style="margin-bottom:0"><span class="form-hint" style="margin:0 4px 0 0">本次校验：</span>${inChips}</div></div>`;

  if (warnings.length) {
    html += '<div class="section-title">' + icon('i-alert') + '风险提示</div><div class="warn-list">' + warnings.map(w => {
      const lv = w.level || '中';
      const tagCls = lv === '高' ? 'danger' : lv === '中' ? 'warn' : 'ok';
      return `<div class="warn-item lv-${esc(lv)}"><div class="warn-ic">${icon('i-alert')}</div><div class="warn-main">
          <div class="warn-title"><span>${esc(w.type || '提示')}</span><span class="tag ${tagCls}">${esc(lv)}风险</span></div>
          <div class="warn-detail">${esc(w.detail || '')}</div></div></div>`;
    }).join('') + '</div>';
  }
  if (suggestions.length) {
    html += '<div class="section-title">' + icon('i-check') + '调整建议</div><div class="sug-list">' +
      suggestions.map(s => '<div class="sug-item">' + icon('i-check') + '<span>' + esc(s) + '</span></div>').join('') + '</div>';
  }
  if (!warnings.length) {
    html += `<div class="card" style="margin-top:14px"><p class="side-p">当前食材组合在过敏源、忌口、人群 / 体质与相克四类规则下均未触发提示。${checked.length ? '' : '（输入中的食材未被主表收录，未参与规则匹配。）'}</p></div>`;
  }
  box.innerHTML = html;
}

/* ------------------------------ 菜谱管理 ------------------------------ */
let adminSearchTimer = null;

function bindAdmin() {
  const search = $('#adminSearch');
  if (search) search.addEventListener('input', () => {
    clearTimeout(adminSearchTimer);
    adminSearchTimer = setTimeout(() => {
      state.admin.q = search.value.trim();
      state.admin.page = 1;
      loadRecipes();
    }, 220);
  });
  const add = $('#adminAdd');
  if (add) add.addEventListener('click', () => openForm());
  const table = $('#adminTable');
  if (table) table.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-act]');
    if (btn) {
      const id = btn.dataset.id;
      const act = btn.dataset.act;
      if (act === 'view') openRecipeView(id);
      else if (act === 'edit') openForm(id);
      else if (act === 'del') delRecipe(id, btn.dataset.name || id);
      return;
    }
    const nameEl = e.target.closest('.name-cell');
    if (nameEl) openRecipeView(nameEl.dataset.id);
  });
  const pager = $('#adminPager');
  if (pager) pager.addEventListener('click', (e) => {
    const b = e.target.closest('[data-page]');
    if (!b || b.disabled) return;
    state.admin.page = +b.dataset.page;
    loadRecipes();
  });
  const saveBtn = $('#saveRecipeBtn');
  if (saveBtn) saveBtn.addEventListener('click', saveRecipe);
  const fname = $('#f_name');
  if (fname) fname.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); saveRecipe(); } });
}

async function loadRecipes() {
  const table = $('#adminTable');
  if (!table) return;
  const a = state.admin;
  try {
    const offset = (a.page - 1) * a.pageSize;
    const data = await api('/api/recipes?q=' + encodeURIComponent(a.q) + '&limit=' + a.pageSize + '&offset=' + offset + '&total=1');
    const items = (data && data.items) || [];
    a.total = (data && data.total) || 0;
    a.items = items;
    const pages = Math.max(1, Math.ceil(a.total / a.pageSize));
    if (a.page > pages) { a.page = pages; return loadRecipes(); }
    const count = $('#adminCount');
    if (count) count.textContent = '共 ' + fmt(a.total) + ' 道菜谱' + (a.q ? ' · 搜索「' + a.q + '」' : '');
    if (!items.length) {
      table.innerHTML = '<div class="table-empty">没有找到匹配「' + esc(a.q) + '」的菜谱，换个关键词试试。</div>';
      const pager0 = $('#adminPager'); if (pager0) pager0.innerHTML = '';
      return;
    }
    table.innerHTML = `<table class="data-table"><thead><tr>
        <th>ID</th><th>菜名</th><th>菜系</th><th>难度</th><th>耗时</th><th>食材</th><th style="text-align:right">操作</th>
      </tr></thead><tbody>` + items.map(r => {
      const dc = r.difficulty === '简单' ? 'var(--ok)' : r.difficulty === '中等' ? 'var(--amber)' : 'var(--danger)';
      return `<tr>
          <td class="id-cell">${esc(r.id)}</td>
          <td class="name-cell" data-id="${esc(r.id)}">${esc(r.name)}</td>
          <td><span class="tag">${esc(r.cuisine || '—')}</span></td>
          <td class="muted-cell"><span class="diff-dot" style="--dc:${dc}"></span>${esc(r.difficulty || '—')}</td>
          <td class="muted-cell">${esc(String(r.cooking_time == null ? '–' : r.cooking_time))} 分钟</td>
          <td class="muted-cell">${(r.ingredients || []).length} 种</td>
          <td><div class="row-actions">
            <button class="row-btn" data-act="view" data-id="${esc(r.id)}" title="查看">${icon('i-eye')}</button>
            <button class="row-btn" data-act="edit" data-id="${esc(r.id)}" title="编辑">${icon('i-edit')}</button>
            <button class="row-btn del" data-act="del" data-id="${esc(r.id)}" data-name="${esc(r.name)}" title="删除">${icon('i-trash')}</button>
          </div></td></tr>`;
    }).join('') + '</tbody></table>';
    const pagerEl = $('#adminPager');
    if (pagerEl) pagerEl.innerHTML = `<span>显示第 ${offset + 1}–${Math.min(offset + a.pageSize, a.total)} 条，共 ${fmt(a.total)} 条</span>
      <div class="pager-btns">
        <button class="btn ghost sm" data-page="${a.page - 1}" ${a.page <= 1 ? 'disabled' : ''}>${icon('i-chev-left')}上一页</button>
        <span class="page-info">${a.page} / ${pages}</span>
        <button class="btn ghost sm" data-page="${a.page + 1}" ${a.page >= pages ? 'disabled' : ''}>下一页${icon('i-chev-right')}</button>
      </div>`;
  } catch (e) {
    table.innerHTML = '<div class="table-empty">加载菜谱失败：' + esc(e.message) + '</div>';
  }
}

/* 演示脚本与界面共用：打开新增/编辑菜谱弹窗 */
async function openForm(id) {
  const dlg = document.getElementById('recipeDialog');
  const setVal = (k, v) => { const el = document.getElementById(k); if (el) el.value = v == null ? '' : v; };
  if (id) {
    let r;
    try { r = await api('/api/recipes/' + encodeURIComponent(id)); }
    catch (e) { toast('读取菜谱失败：' + e.message, 'err'); return; }
    setVal('formTitle', null);
    document.getElementById('formTitle').textContent = '编辑菜谱';
    document.getElementById('formSub').textContent = r.id + ' · 保存后将自动重建图谱与 BM25 索引';
    setVal('f_id', r.id); setVal('f_name', r.name); setVal('f_cuisine', r.cuisine);
    setVal('f_difficulty', r.difficulty || '简单'); setVal('f_time', r.cooking_time); setVal('f_servings', r.servings);
    setVal('f_ingredients', (r.ingredients || []).map(i => i.name).join(','));
    setVal('f_flavors', (r.flavors || []).join(','));
    setVal('f_effects', (r.effects || []).join(','));
    setVal('f_steps', (r.steps || []).join('\n'));
    setVal('f_desc', r.description || '');
  } else {
    document.getElementById('formTitle').textContent = '新增菜谱';
    document.getElementById('formSub').textContent = '保存后将自动重建图谱与 BM25 索引';
    setVal('f_id', ''); setVal('f_name', ''); setVal('f_cuisine', '家常菜'); setVal('f_difficulty', '简单');
    setVal('f_time', 15); setVal('f_servings', 2); setVal('f_ingredients', ''); setVal('f_flavors', '');
    setVal('f_effects', ''); setVal('f_steps', ''); setVal('f_desc', '');
  }
  if (dlg && !dlg.open) dlg.showModal();
  setTimeout(() => { const n = document.getElementById('f_name'); if (n) n.focus(); }, 60);
}

async function saveRecipe() {
  const btn = $('#saveRecipeBtn');
  const name = $('#f_name').value.trim();
  if (!name) { toast('请填写菜名', 'warn'); $('#f_name').focus(); return; }
  const payload = {
    name: name,
    cuisine: $('#f_cuisine').value.trim() || '家常菜',
    difficulty: $('#f_difficulty').value,
    cooking_time: +$('#f_time').value || 15,
    servings: +$('#f_servings').value || 2,
    ingredients: splitTokens($('#f_ingredients').value),
    steps: $('#f_steps').value.split(/\r?\n/).map(s => s.trim()).filter(Boolean),
    flavors: splitTokens($('#f_flavors').value),
    effects: splitTokens($('#f_effects').value),
    description: $('#f_desc').value.trim(),
  };
  const id = $('#f_id').value;
  const old = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = '<span class="dots"><i></i><i></i><i></i></span> 正在保存并重建索引…';
  try {
    if (id) await put('/api/recipes/' + encodeURIComponent(id), payload);
    else await post('/api/recipes', payload);
    const dlg = document.getElementById('recipeDialog');
    if (dlg && dlg.open) dlg.close();
    toast(id ? '菜谱已更新，图谱与索引已重建' : '菜谱已新增，图谱与索引已重建', 'ok');
    await Promise.allSettled([loadRecipes(), loadStats()]);
  } catch (e) {
    toast('保存失败：' + e.message, 'err');
  } finally {
    btn.disabled = false;
    btn.innerHTML = old;
  }
}

function delRecipe(id, name) {
  confirmDialog('删除菜谱「' + name + '」？', '将同时从图谱与 BM25 索引中移除该菜谱（' + id + '），此操作不可撤销。', '删除')
    .then(async (ok) => {
      if (!ok) return;
      try {
        await del('/api/recipes/' + encodeURIComponent(id));
        toast('已删除「' + name + '」并重建索引', 'ok');
        await Promise.allSettled([loadRecipes(), loadStats()]);
      } catch (e) { toast('删除失败：' + e.message, 'err'); }
    });
}

/* ------------------------------ 设置与桌面桥接 ------------------------------ */
function bindSettings() {
  const rebuild = $('#rebuildBtn');
  if (rebuild) rebuild.addEventListener('click', async () => {
    const old = rebuild.innerHTML;
    rebuild.disabled = true;
    rebuild.innerHTML = '<span class="dots"><i></i><i></i><i></i></span> 正在重建…';
    try {
      const r = await post('/api/rebuild', {});
      toast('图谱与索引已重建：' + fmt(r.stats.nodes) + ' 节点 / ' + fmt(r.stats.edges) + ' 关系', 'ok');
      await Promise.allSettled([loadStats(), loadMeta().then(renderMetaDependent)]);
      loadRecipes();
    } catch (e) { toast('重建失败：' + e.message, 'err'); }
    finally { rebuild.disabled = false; rebuild.innerHTML = old; }
  });
  const openData = $('#openDataBtn');
  if (openData) openData.addEventListener('click', async () => {
    try {
      if (window.pywebview && window.pywebview.api && window.pywebview.api.open_data_dir) {
        const res = await window.pywebview.api.open_data_dir();
        if (res && res.ok === false) toast(res.message || '无法打开数据目录', 'warn');
      } else {
        toast('浏览器模式无法直接打开目录，数据位于项目根的 data/ 文件夹', 'warn');
      }
    } catch (e) { toast('打开失败：' + e.message, 'err'); }
  });
  $$('#themeSeg button').forEach(b => b.addEventListener('click', () => applyTheme(b.dataset.theme, true)));
  const themeToggle = $('#themeToggle');
  if (themeToggle) themeToggle.addEventListener('click', () => {
    applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark', true);
  });
  // 外链：桌面端交给系统浏览器打开，避免 WebView 内跳走
  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[target="_blank"]');
    if (!a) return;
    e.preventDefault();
    const url = a.href;
    if (window.pywebview && window.pywebview.api && window.pywebview.api.open_external) {
      window.pywebview.api.open_external(url);
    } else {
      window.open(url, '_blank', 'noopener');
    }
  });
}

async function refreshDesktopInfo() {
  try {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.get_app_info) {
      const info = await window.pywebview.api.get_app_info();
      if (info && info.data_dir) {
        const el = $('#dataPath');
        if (el) el.textContent = info.data_dir + '  ·  raw_recipes.json / graph.pkl / bm25.pkl';
      }
    }
  } catch (e) { /* ignore */ }
}

/* ------------------------------ 弹窗与快捷键 ------------------------------ */
function bindDialogs() {
  $$('[data-close]').forEach(btn => btn.addEventListener('click', () => {
    const dlg = document.getElementById(btn.dataset.close);
    if (dlg && dlg.open) dlg.close();
  }));
  ['recipeDialog', 'recipeViewDialog', 'confirmDialog'].forEach(id => {
    const dlg = document.getElementById(id);
    if (!dlg) return;
    dlg.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });
  });
  const cd = $('#confirmDialog');
  if (cd) cd.addEventListener('close', () => { if (confirmResolver) { const r = confirmResolver; confirmResolver = null; r(false); } });
  const ok = $('#confirmOk');
  if (ok) ok.addEventListener('click', () => closeConfirm(true));
  const cancel = $('#confirmCancel');
  if (cancel) cancel.addEventListener('click', () => closeConfirm(false));
  // 原生 dialog 对 Esc 的处理
  cd && cd.addEventListener('cancel', (e) => { e.preventDefault(); closeConfirm(false); });

  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      const gs = $('#globalSearch');
      if (gs) { gs.focus(); gs.select(); }
    }
  });
}

/* ------------------------------ 启动 ------------------------------ */
async function init() {
  initTheme();
  bindNav();
  bindDialogs();
  bindGlobalSearch();
  bindGraphControls();
  bindQA();
  bindSub();
  bindTaboo();
  bindAdmin();
  bindSettings();
  setService(true);
  try {
    await loadMeta();
  } catch (e) { setService(false); }
  renderMetaDependent();
  await Promise.allSettled([loadStats(), loadExperiments()]);
}

/* app.js 位于 body 末尾，此时 DOM 已就绪：同步完成事件绑定后再进入异步数据加载，
   这样页面底部的 ?demo=N 演示脚本可以立即触发交互。 */
init();

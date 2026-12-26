(() => {
  'use strict';

  const state = {
    data: null,
    seriesMap: new Map(),
    allWeeks: [],
    selectedWeek: '',
    sw1: '',
    sw2: '',
    sw3: '',
    search: '',
    showPending: false,
  };

  const els = {
    through: document.getElementById('meta-through'),
    published: document.getElementById('meta-published'),
    kpiReady: document.getElementById('kpi-ready'),
    kpiUp: document.getElementById('kpi-up'),
    kpiDown: document.getElementById('kpi-down'),
    kpiSw3: document.getElementById('kpi-sw3'),
    sw1: document.getElementById('filter-sw1'),
    sw2: document.getElementById('filter-sw2'),
    sw3: document.getElementById('filter-sw3'),
    search: document.getElementById('filter-search'),
    week: document.getElementById('filter-week'),
    btnLatest: document.getElementById('btn-latest'),
    btnReset: document.getElementById('btn-reset'),
    togglePendingWrap: document.getElementById('toggle-pending-wrap'),
    togglePending: document.getElementById('toggle-pending'),
    rangeInfo: document.getElementById('range-info'),
    countInfo: document.getElementById('count-info'),
    grid: document.getElementById('charts-grid'),
    tooltip: document.getElementById('tooltip'),
  };

  function fmtNum(v) {
    if (v === null || v === undefined || Number.isNaN(v)) return '--';
    const abs = Math.abs(v);
    if (abs >= 10000) return v.toLocaleString('zh-CN', { maximumFractionDigits: 1 });
    if (abs >= 100) return v.toLocaleString('zh-CN', { maximumFractionDigits: 2 });
    return v.toLocaleString('zh-CN', { maximumFractionDigits: 3 });
  }

  function fmtPct(v) {
    if (v === null || v === undefined || Number.isNaN(v)) return '--';
    return (v > 0 ? '+' : '') + v.toFixed(2) + '%';
  }

  function populateSw1() {
    const h = state.data.hierarchy;
    const sw1List = Object.keys(h);
    els.sw1.innerHTML = `<option value="">全部一级行业 (${sw1List.length})</option>` +
      sw1List.map(k => `<option value="${k}">${k}</option>`).join('');
  }

  function populateSw2() {
    const h = state.data.hierarchy;
    const sw2Set = new Set();
    if (state.sw1 && h[state.sw1]) {
      Object.keys(h[state.sw1]).forEach(k => sw2Set.add(k));
    } else {
      Object.values(h).forEach(m => Object.keys(m).forEach(k => sw2Set.add(k)));
    }
    const list = Array.from(sw2Set).sort();
    els.sw2.innerHTML = `<option value="">全部二级行业 (${list.length})</option>` +
      list.map(k => `<option value="${k}">${k}</option>`).join('');
    if (!sw2Set.has(state.sw2)) state.sw2 = '';
    els.sw2.value = state.sw2;
  }

  function populateSw3() {
    const h = state.data.hierarchy;
    const sw3Set = new Set();
    Object.entries(h).forEach(([s1, s2Map]) => {
      if (state.sw1 && s1 !== state.sw1) return;
      Object.entries(s2Map).forEach(([s2, s3Arr]) => {
        if (state.sw2 && s2 !== state.sw2) return;
        s3Arr.forEach(s3 => sw3Set.add(s3));
      });
    });
    const list = Array.from(sw3Set).sort();
    els.sw3.innerHTML = `<option value="">全部三级行业 (${list.length})</option>` +
      list.map(k => `<option value="${k}">${k}</option>`).join('');
    if (!sw3Set.has(state.sw3)) state.sw3 = '';
    els.sw3.value = state.sw3;
  }

  function populateWeeks() {
    const wkMap = new Map();
    state.data.series.forEach(s => {
      (s.weekly || []).forEach(w => {
        const prev = wkMap.get(w.week_key);
        if (!prev || w.date > prev) wkMap.set(w.week_key, w.date);
      });
    });
    state.allWeeks = Array.from(wkMap.entries())
      .sort((a, b) => a[0].localeCompare(b[0]))
      .map(([wk, dt]) => ({ week_key: wk, date: dt }));

    const latest = state.allWeeks[state.allWeeks.length - 1];
    state.selectedWeek = latest ? latest.week_key : '';

    els.week.innerHTML = state.allWeeks.slice().reverse().map(w =>
      `<option value="${w.week_key}">${w.date} (${w.week_key})</option>`
    ).join('');
    els.week.value = state.selectedWeek;
  }

  function getFilteredSeries() {
    // Filter mappings by SW1/SW2/SW3
    const allowedWindCodes = new Set();
    const indToTags = new Map();
    state.data.mappings.forEach(mp => {
      if (state.sw1 && mp.sw1 !== state.sw1) return;
      if (state.sw2 && mp.sw2 !== state.sw2) return;
      if (state.sw3 && mp.sw3 !== state.sw3) return;
      allowedWindCodes.add(mp.wind_code);
      if (!indToTags.has(mp.wind_code)) indToTags.set(mp.wind_code, new Set());
      indToTags.get(mp.wind_code).add(`${mp.sw1}·${mp.sw3}`);
    });

    const q = state.search.trim().toLowerCase();
    return state.data.series.filter(s => {
      if (!allowedWindCodes.has(s.wind_code)) return false;
      if (!state.showPending && s.status !== 'ok') return false;
      if (q) {
        const tags = Array.from(indToTags.get(s.wind_code) || []).join(' ');
        const hay = `${s.name} ${s.wind_code} ${s.source_code} ${tags}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    }).map(s => ({
      series: s,
      tags: Array.from(indToTags.get(s.wind_code) || []),
    }));
  }

  function findPointForWeek(weekly, weekKey) {
    if (!weekly || !weekly.length) return { idx: -1, snapped: false };
    let exact = weekly.findIndex(w => w.week_key === weekKey);
    if (exact >= 0) return { idx: exact, snapped: false };
    // Snap to nearest prior week
    let best = -1;
    for (let i = 0; i < weekly.length; i++) {
      if (weekly[i].week_key <= weekKey) best = i;
    }
    if (best === -1) best = weekly.length - 1;
    return { idx: best, snapped: true };
  }

  function drawChart(canvas, series, selectedWeek) {
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    const W = Math.max(260, Math.floor(rect.width));
    const H = Math.max(220, Math.floor(rect.height));
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    const ctx = canvas.getContext('2d');
    ctx.scale(dpr, dpr);

    const pts = series.weekly;
    if (!pts || !pts.length) return;

    const pad = { top: 14, right: 54, bottom: 56, left: 48 };
    const pw = W - pad.left - pad.right;
    const ph = H - pad.top - pad.bottom;

    ctx.clearRect(0, 0, W, H);

    // Value range (Right axis - blue line)
    const vals = pts.map(p => p.value);
    let vMin = Math.min(...vals);
    let vMax = Math.max(...vals);
    if (vMin === vMax) { vMin -= 1; vMax += 1; }
    const vPad = (vMax - vMin) * 0.1;
    vMin -= vPad;
    vMax += vPad;

    // WoW diff range (Left axis - red/green bars)
    const diffs = pts.map(p => p.wow_diff || 0);
    let dMax = Math.max(...diffs.map(Math.abs), 1e-6) * 1.15;
    let dMin = -dMax;

    const xOf = i => pad.left + (pts.length === 1 ? pw / 2 : (i / (pts.length - 1)) * pw);
    const yVal = v => pad.top + ph - ((v - vMin) / (vMax - vMin)) * ph;
    const yDiff = d => pad.top + ph - ((d - dMin) / (dMax - dMin)) * ph;

    // Horizontal gridlines
    ctx.strokeStyle = '#e8eef5';
    ctx.lineWidth = 1;
    for (let g = 0; g <= 4; g++) {
      const y = pad.top + (g / 4) * ph;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(W - pad.right, y);
      ctx.stroke();
    }

    // Zero baseline for bars
    const yZero = yDiff(0);
    ctx.strokeStyle = '#c5d3e2';
    ctx.beginPath();
    ctx.moveTo(pad.left, yZero);
    ctx.lineTo(W - pad.right, yZero);
    ctx.stroke();

    // Draw WoW bars (left axis)
    const barW = Math.max(2, Math.min(8, (pw / Math.max(pts.length, 1)) * 0.52));
    pts.forEach((p, i) => {
      if (p.wow_diff === null || p.wow_diff === undefined) return;
      const x = xOf(i);
      const y = yDiff(p.wow_diff);
      ctx.fillStyle = p.wow_diff >= 0 ? 'rgba(219, 41, 44, 0.72)' : 'rgba(22, 131, 75, 0.58)';
      const topY = Math.min(y, yZero);
      const h = Math.max(1, Math.abs(yZero - y));
      ctx.fillRect(x - barW / 2, topY, barW, h);
    });

    // Draw Level line (right axis)
    ctx.strokeStyle = '#0861aa';
    ctx.lineWidth = 2;
    ctx.beginPath();
    pts.forEach((p, i) => {
      const x = xOf(i), y = yVal(p.value);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Axes lines
    ctx.strokeStyle = '#8fa3b8';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pad.left, pad.top);
    ctx.lineTo(pad.left, pad.top + ph);
    ctx.lineTo(W - pad.right, pad.top + ph);
    ctx.moveTo(W - pad.right, pad.top);
    ctx.lineTo(W - pad.right, pad.top + ph);
    ctx.stroke();

    // Y-axis ticks (left: diff, right: level)
    ctx.fillStyle = '#586a7d';
    ctx.font = '10px system-ui, "Microsoft YaHei", sans-serif';
    for (let g = 0; g <= 4; g++) {
      const y = pad.top + (g / 4) * ph;
      const lv = dMax - (g / 4) * (dMax - dMin);
      const rv = vMax - (g / 4) * (vMax - vMin);
      ctx.textAlign = 'right';
      ctx.fillText(fmtNum(lv), pad.left - 5, y + 3);
      ctx.textAlign = 'left';
      ctx.fillText(fmtNum(rv), W - pad.right + 5, y + 3);
    }

    // Selected week highlight
    const { idx: selIdx } = findPointForWeek(pts, selectedWeek);
    const step = Math.max(1, Math.ceil(pts.length / 8));
    for (let i = 0; i < pts.length; i++) {
      const isSel = i === selIdx;
      const isTick = (i === 0 || i === pts.length - 1 || i % step === 0);
      if (!isTick && !isSel) continue;
      const x = xOf(i);
      ctx.save();
      ctx.translate(x, pad.top + ph + 6);
      ctx.rotate(-Math.PI / 4);
      ctx.font = isSel ? 'bold 10px system-ui, "Microsoft YaHei", sans-serif' : '10px system-ui, "Microsoft YaHei", sans-serif';
      const label = pts[i].date.slice(5);
      if (isSel) {
        const tw = ctx.measureText(label).width;
        ctx.fillStyle = '#efe6f7';
        ctx.fillRect(-tw - 3, -9, tw + 6, 13);
        ctx.fillStyle = '#6b339e';
      } else {
        ctx.fillStyle = '#586a7d';
      }
      ctx.textAlign = 'right';
      ctx.fillText(label, 0, 1);
      ctx.restore();
    }

    if (selIdx >= 0) {
      const sx = xOf(selIdx);
      const sy = yVal(pts[selIdx].value);
      ctx.beginPath();
      ctx.arc(sx, sy, 4.5, 0, Math.PI * 2);
      ctx.fillStyle = '#ffffff';
      ctx.fill();
      ctx.lineWidth = 2.2;
      ctx.strokeStyle = '#6b339e';
      ctx.stroke();
    }

    // Store geometry for hover tooltip
    canvas._chartMeta = { pts, xOf, yVal, pad, pw, ph, series };
  }

  function attachHover(canvas) {
    canvas.addEventListener('mousemove', e => {
      const meta = canvas._chartMeta;
      if (!meta || !meta.pts.length) return;
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const { pts, xOf, series } = meta;
      let best = 0, bestDist = Infinity;
      for (let i = 0; i < pts.length; i++) {
        const dist = Math.abs(xOf(i) - mx);
        if (dist < bestDist) { bestDist = dist; best = i; }
      }
      const p = pts[best];
      els.tooltip.innerHTML =
        `<div><strong>${series.name}</strong></div>` +
        `<div>观察日：${p.date} (${p.week_key})</div>` +
        `<div>当周水平：<strong>${fmtNum(p.value)}</strong> ${series.unit || ''}</div>` +
        `<div>周环比变动：${fmtNum(p.wow_diff)} (${fmtPct(p.wow_pct)})</div>` +
        `<div>年初至今：${fmtPct(p.ytd_pct)}</div>` +
        `<div style="color:#9fbbd4;font-size:0.76rem">口径：${series.weekly_rule} · ${series.source_label}</div>`;
      els.tooltip.hidden = false;
      const tx = Math.min(window.innerWidth - 275, e.clientX + 14);
      const ty = Math.min(window.innerHeight - 150, e.clientY + 14);
      els.tooltip.style.left = Math.max(8, tx) + 'px';
      els.tooltip.style.top = Math.max(8, ty) + 'px';
    });
    canvas.addEventListener('mouseleave', () => { els.tooltip.hidden = true; });
  }

  function render() {
    const items = getFilteredSeries();
    const latestWk = state.allWeeks[state.allWeeks.length - 1];
    els.btnLatest.disabled = !latestWk || state.selectedWeek === latestWk.week_key;
    els.countInfo.textContent = `当前展示 ${items.length} 个指标`;

    const selObj = state.allWeeks.find(w => w.week_key === state.selectedWeek);
    if (selObj && state.allWeeks.length) {
      els.rangeInfo.textContent = `${state.allWeeks[0].date} 至 ${selObj.date} · 共 ${state.allWeeks.length} 周`;
    }

    if (!items.length) {
      els.grid.innerHTML = '<div class="empty-state">当前筛选条件下暂无匹配指标，请调整关键词或点击“重置筛选”。</div>';
      return;
    }

    els.grid.innerHTML = '';
    const canvasesToDraw = [];

    items.forEach(({ series, tags }) => {
      const card = document.createElement('article');
      card.className = 'chart-card' + (series.status !== 'ok' ? ' pending-card' : '');

      const head = document.createElement('div');
      head.className = 'card-head';

      const title = document.createElement('h2');
      title.className = 'card-title';
      title.textContent = series.name;
      head.appendChild(title);

      const metricsBox = document.createElement('div');
      metricsBox.className = 'card-metrics tabular';
      if (series.status === 'ok') {
        const { idx } = findPointForWeek(series.weekly, state.selectedWeek);
        const pt = series.weekly[idx];
        const chgCls = pt.wow_pct > 0 ? 'chg-up' : (pt.wow_pct < 0 ? 'chg-down' : 'chg-flat');
        metricsBox.innerHTML =
          `<div class="card-val">${fmtNum(pt.value)}<span class="card-unit">${series.unit || ''}</span></div>` +
          `<div class="card-chg ${chgCls}">周环比 ${fmtPct(pt.wow_pct)}</div>`;
      } else {
        metricsBox.innerHTML = `<div class="card-chg chg-flat">暂缺数据</div>`;
      }
      head.appendChild(metricsBox);
      card.appendChild(head);

      const tagRow = document.createElement('div');
      tagRow.className = 'card-tags';
      tags.slice(0, 3).forEach(t => {
        const sp = document.createElement('span');
        sp.className = 'tag';
        sp.textContent = t;
        tagRow.appendChild(sp);
      });
      if (tags.length > 3) {
        const more = document.createElement('span');
        more.className = 'tag';
        more.textContent = `+${tags.length - 3}个行业`;
        tagRow.appendChild(more);
      }
      const rTag = document.createElement('span');
      rTag.className = 'tag tag-rule';
      rTag.textContent = series.weekly_rule;
      tagRow.appendChild(rTag);

      const sTag = document.createElement('span');
      sTag.className = 'tag ' + (series.status === 'ok' ? 'tag-src' : 'tag-pending');
      sTag.textContent = series.status === 'ok' ? `${series.source_label} · ${series.source_code}` : `原Wind: ${series.wind_code}`;
      tagRow.appendChild(sTag);
      card.appendChild(tagRow);

      if (series.status === 'ok') {
        const wrap = document.createElement('div');
        wrap.className = 'canvas-wrap';
        const canvas = document.createElement('canvas');
        canvas.setAttribute('tabindex', '0');
        canvas.setAttribute('aria-label', `${series.name} 周度趋势图`);
        wrap.appendChild(canvas);
        card.appendChild(wrap);
        canvasesToDraw.push({ canvas, series });
      } else {
        const pbox = document.createElement('div');
        pbox.className = 'pending-box';
        pbox.innerHTML =
          `<div>该指标当前暂无可用观测值</div>` +
          `<div style="font-size:0.78rem">Wind 编码：<strong>${series.wind_code}</strong>（${series.name}），请检查 Wind 终端权限或指标停更状态。</div>`;
        card.appendChild(pbox);
      }

      els.grid.appendChild(card);
    });

    // Draw after layout
    requestAnimationFrame(() => {
      canvasesToDraw.forEach(({ canvas, series }) => {
        drawChart(canvas, series, state.selectedWeek);
        attachHover(canvas);
      });
    });
  }

  function bindEvents() {
    els.sw1.addEventListener('change', () => {
      state.sw1 = els.sw1.value;
      populateSw2();
      populateSw3();
      render();
    });
    els.sw2.addEventListener('change', () => {
      state.sw2 = els.sw2.value;
      populateSw3();
      render();
    });
    els.sw3.addEventListener('change', () => {
      state.sw3 = els.sw3.value;
      render();
    });
    els.search.addEventListener('input', () => {
      state.search = els.search.value;
      render();
    });
    els.week.addEventListener('change', () => {
      state.selectedWeek = els.week.value;
      render();
    });
    els.btnLatest.addEventListener('click', () => {
      const latest = state.allWeeks[state.allWeeks.length - 1];
      if (latest) {
        state.selectedWeek = latest.week_key;
        els.week.value = state.selectedWeek;
        render();
      }
    });
    els.btnReset.addEventListener('click', () => {
      state.sw1 = ''; state.sw2 = ''; state.sw3 = ''; state.search = '';
      els.sw1.value = ''; els.search.value = '';
      populateSw2(); populateSw3();
      render();
    });
    els.togglePending.addEventListener('change', () => {
      state.showPending = els.togglePending.checked;
      render();
    });
    let resizeTimer = null;
    window.addEventListener('resize', () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(render, 150);
    });
  }

  async function init() {
    try {
      const resp = await fetch('api/weekly.json', { cache: 'no-cache' });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      state.data = await resp.json();
      const m = state.data.meta;

      els.through.textContent = m.through || '--';
      els.published.textContent = `更新于 ${m.published_at || '--'}（北京时间）`;
      els.kpiReady.textContent = `${m.ready_indicators} / ${m.total_indicators}`;
      els.kpiUp.textContent = `${m.latest_week_up} 项`;
      els.kpiDown.textContent = `${m.latest_week_down} 项`;
      const sw3Set = new Set((state.data.mappings || []).map(x => x.sw3));
      els.kpiSw3.textContent = `${sw3Set.size} 个`;
      if (m.pending_edb_indicators > 0) {
        els.togglePendingWrap.hidden = false;
      }

      populateSw1();
      populateSw2();
      populateSw3();
      populateWeeks();

      [els.sw1, els.sw2, els.sw3, els.search, els.week, els.btnReset].forEach(el => { el.disabled = false; });
      bindEvents();
      render();
    } catch (err) {
      els.through.textContent = '加载失败';
      els.grid.innerHTML = `<div class="empty-state">无法加载周度数据快照（api/weekly.json）：${err.message}</div>`;
    }
  }

  init();
})();

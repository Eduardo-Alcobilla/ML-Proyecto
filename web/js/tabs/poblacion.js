// 3 · Población: configura, ejecuta en el worker (Population.step() real) y anima el resultado.
import { call } from '../py.js';
import { h, fmt, fmtInt, pyGate, errorBox, cssVar, originName, reducedMotion, loadDataText, segmented } from '../ui.js';
import { lineChart } from '../charts.js';
import { strategyGrid } from '../strategy.js';
import { configForm, runPopulation, conservationCheck, END_ES, REGIME_ES } from '../popform.js';

const W = 800, H = 460;
const LETTER = { aleatoria: 'A', heuristico: 'H', nash: 'N', uniforme: 'U', siempre_iguala: 'S' };

// ------------------------------------------------------------------ disposición de los círculos
// Posiciones deterministas: los hijos nacen junto al padre y los círculos se separan con unas
// pocas iteraciones de relajación. Se calcula una vez por ejecución para poder saltar de ronda.
function hash01(n) { let x = Math.imul(n ^ 0x9e3779b9, 0x85ebca6b); x ^= x >>> 13; x = Math.imul(x, 0xc2b2ae35); x ^= x >>> 16; return (x >>> 0) / 4294967296; }

function layout(frames, initialTotal) {
  const k = Math.sqrt((0.3 * W * H) / (Math.PI * Math.max(1, initialTotal)));
  const pos = new Map();
  const out = [];
  const cx = W / 2, cy = H / 2;
  frames.forEach((f, fi) => {
    if (fi === 0) {
      f.a.forEach(([id], i) => {
        const ang = i * 2.399963, rad = 18 * Math.sqrt(i + 0.5);
        pos.set(id, { x: cx + rad * Math.cos(ang) * 1.5, y: cy + rad * Math.sin(ang) });
      });
    } else {
      for (const [id, parent] of f.b) {
        const p = pos.get(parent) || { x: cx, y: cy };
        const ang = hash01(id) * 2 * Math.PI;
        pos.set(id, { x: p.x + 6 * Math.cos(ang), y: p.y + 6 * Math.sin(ang) });
      }
    }
    const alive = f.a.map(([id, m]) => ({ id, m, r: Math.max(1.5, k * Math.sqrt(Math.max(0, m))), p: pos.get(id) }));
    for (let it = 0; it < 6; it++) {
      for (let i = 0; i < alive.length; i++) {
        const A = alive[i];
        A.p.x += (cx - A.p.x) * 0.01; A.p.y += (cy - A.p.y) * 0.015;
        for (let j = i + 1; j < alive.length; j++) {
          const B = alive[j];
          let dx = B.p.x - A.p.x, dy = B.p.y - A.p.y;
          let d = Math.hypot(dx, dy);
          const min = A.r + B.r + 1.5;
          if (d < min) {
            if (d < 1e-6) { dx = hash01(A.id + B.id) - 0.5; dy = 0.5 - hash01(B.id); d = Math.hypot(dx, dy); }
            const push = (min - d) / 2;
            dx /= d; dy /= d;
            A.p.x -= dx * push; A.p.y -= dy * push; B.p.x += dx * push; B.p.y += dy * push;
          }
        }
      }
      for (const A of alive) {
        A.p.x = Math.min(W - A.r - 2, Math.max(A.r + 2, A.p.x));
        A.p.y = Math.min(H - A.r - 2, Math.max(A.r + 2, A.p.y));
      }
    }
    for (const id of [...pos.keys()]) if (!alive.some((a) => a.id === id)) pos.delete(id);
    out.push(alive.map((a) => [a.id, a.p.x, a.p.y, a.r, a.m]));
  });
  return out;
}

export async function init(panel) {
  panel.append(h('div', { class: 'section-head' },
    h('h1', {}, '3 · La población'),
    h('p', {}, 'Una población de agentes juega por parejas. Tras cada revisión, quien tiene dinero suficiente se divide en dos hijos con la estrategia mutada, y quien se queda sin dinero muere. El dinero no se crea ni se destruye: solo pasa de unos a otros.'),
    h('p', { class: 'small muted' }, 'Código: ', h('code', {}, 'population.Population.step()'), ' (y ', h('code', {}, 'control.PoblacionControl'), '), llamado ronda a ronda por ', h('code', {}, 'web/py/adapter.py'), ' sin cambiar su comportamiento.')));
  const live = h('div', { class: 'stack' });
  panel.append(live);

  // ---------------------------------------------------------------- configuración
  const form = configForm('pop');
  const runBtn = h('button', { class: 'btn primary', type: 'button', onclick: run }, 'Ejecutar');
  const cancelBtn = h('button', { class: 'btn', type: 'button', disabled: true, onclick: () => { cancelled = true; } }, 'Cancelar');
  const progBar = h('span');
  const prog = h('div', { class: 'progress', role: 'progressbar', 'aria-label': 'Progreso de la simulación', 'aria-valuemin': 0, 'aria-valuemax': 100, hidden: true }, progBar);
  const status = h('p', { class: 'small muted', 'aria-live': 'polite' });
  const configCard = h('section', { class: 'card', 'aria-labelledby': 'pop-cfg-title' },
    h('h2', { id: 'pop-cfg-title' }, 'Configuración'),
    form, h('div', { class: 'btn-row' }, runBtn, cancelBtn), prog, status);

  // ---------------------------------------------------------------- arena y reproductor
  const canvas = h('canvas', { width: W, height: H, tabindex: 0, role: 'img',
    'aria-label': 'Población: cada círculo es un agente, el área es su dinero y el color su origen. Haz clic en un círculo o usa el selector de agente para verlo en detalle.' });
  const legend = h('div', { class: 'legend' });
  const playBtn = h('button', { class: 'btn', type: 'button', 'aria-label': 'Reproducir', onclick: () => (playing ? pause() : play()) }, '▶');
  const scrub = h('input', { type: 'range', min: 0, max: 0, value: 0, step: 1, 'aria-label': 'Ronda' });
  const roundLbl = h('output', { class: 'mono' }, '—');
  let speed = 1;
  const speedSel = segmented('pop-speed', [[1, '1×'], [2, '2×'], [4, '4×'], [8, '8×']], 1, (v) => { speed = v; }, 'Velocidad');
  const kpis = h('div', { class: 'kpis', 'aria-live': 'off' });
  const conservation = h('p', { class: 'conservation', role: 'status' }, 'La comprobación de conservación del dinero aparecerá al ejecutar.');
  const summaryEl = h('div', { 'aria-live': 'polite' });
  const agentSel = h('select', { id: 'pop-agent', 'aria-label': 'Agente seleccionado' });
  const agentPanel = h('div', { 'aria-live': 'polite' }, h('p', { class: 'muted small' }, 'Haz clic en un círculo para ver el agente.'));
  const arenaCard = h('section', { class: 'card', 'aria-labelledby': 'pop-arena-title' },
    h('h2', { id: 'pop-arena-title' }, 'La población, ronda a ronda'),
    h('p', { class: 'small muted' }, 'Círculo = agente; área = dinero; color y letra = origen (estrategia inicial de su linaje). Los anillos discontinuos marcan los nacidos en esa ronda.'),
    kpis,
    h('div', { class: 'arena-wrap' }, canvas),
    legend,
    h('div', { class: 'player' }, playBtn, scrub, roundLbl),
    h('div', { class: 'row', style: 'margin-top:8px' }, h('span', { class: 'small muted' }, 'Velocidad'), speedSel),
    conservation, summaryEl);
  const agentCard = h('section', { class: 'card', 'aria-labelledby': 'pop-agent-title' },
    h('h2', { id: 'pop-agent-title' }, 'Agente seleccionado'),
    h('div', { class: 'field' }, h('label', { for: 'pop-agent' }, 'Agentes vivos en esta ronda (de más a menos dinero)'), agentSel),
    agentPanel);

  // ---------------------------------------------------------------- gráficas
  const cSize = h('div'), cDiv = h('div'), cExp = h('div');
  const chartsCard = h('section', { class: 'card', 'aria-labelledby': 'pop-charts-title' },
    h('h2', { id: 'pop-charts-title' }, 'Evolución'),
    h('div', { class: 'grid grid-3' },
      h('div', {}, h('h3', {}, 'Tamaño por origen'), cSize),
      h('div', {}, h('h3', {}, 'Diversidad'), h('p', { class: 'small muted' }, 'Distancia L1 media entre estrategias.'), cDiv),
      h('div', {}, h('h3', {}, 'Explotabilidad media'), h('p', { class: 'small muted' }, 'Media de la explotabilidad de cada agente, cada 10 rondas. 0 = Nash.'), cExp)));
  let charts = null;

  // ---------------------------------------------------------------- paridad
  const parityOut = h('div', { 'aria-live': 'polite' });
  const parityBtn = h('button', { class: 'btn', type: 'button', onclick: parityCheck }, 'Comprobar la paridad');
  const parityCard = h('section', { class: 'card', 'aria-labelledby': 'pop-par-title' },
    h('h2', { id: 'pop-par-title' }, '¿Calcula tu navegador lo mismo que Python en un ordenador?'),
    h('p', { class: 'small muted' }, 'Repite aquí una configuración fija (24 agentes, 60 rondas, semilla 7, con y sin selección) y la compara con el historial guardado en ', h('code', {}, 'web/data/paridad.json'), ', calculado con CPython. Nacimientos, muertes y dinero deben coincidir exactamente; los decimales, salvo redondeo (≤ 1e-9 relativo).'),
    h('div', { class: 'btn-row' }, parityBtn), parityOut);

  // ---------------------------------------------------------------- estado
  let cancelled = false;
  let res = null, lay = null, info = null; // resultado, disposición, info por agente
  let cur = 0, playing = false, selected = null, raf = 0, acc = 0, lastT = 0;

  function setProgress(r, total) {
    const pct = Math.round((100 * r) / total);
    progBar.style.width = `${pct}%`; prog.setAttribute('aria-valuenow', pct);
    status.textContent = `Ronda ${r} de ${total}…`;
  }

  async function run() {
    let params;
    try { params = form.read(); } catch (e) { status.replaceChildren(errorBox(e)); return; }
    pause();
    cancelled = false; runBtn.disabled = true; cancelBtn.disabled = false; prog.hidden = false;
    setProgress(0, params.config.n_rounds);
    try {
      const r = await runPopulation({ ...params, onProgress: setProgress, isCancelled: () => cancelled });
      if (!r) { status.textContent = 'Cancelado. Puedes cambiar la configuración y volver a ejecutar.'; return; }
      const t1 = performance.now();
      res = r;
      lay = layout(r.frames, r.meta.initial_total);
      buildInfo();
      const tl = performance.now() - t1;
      status.textContent = `Simulado en ${fmt(r.ms / 1000, 2)} s en tu navegador (${r.frames.length - 1} rondas; disposición ${fmt(tl / 1000, 2)} s).`;
      setupResult();
    } catch (e) {
      status.replaceChildren(errorBox(e));
    } finally {
      runBtn.disabled = false; cancelBtn.disabled = true; prog.hidden = true;
    }
  }

  function buildInfo() {
    info = new Map();
    res.frames.forEach((f, fi) => {
      for (const [id, parent, gen, li] of f.b) info.set(id, { id, parent, gen, label: res.meta.labels[li], born: fi });
      for (const id of f.d || []) { const a = info.get(id); if (a) a.died = fi; }
      for (const id of f.v || []) { const a = info.get(id); if (a) a.divided = fi; }
    });
  }

  function setupResult() {
    const { frames, meta, summary } = res;
    scrub.max = frames.length - 1;
    const labels = meta.labels;
    legend.replaceChildren(...labels.map((l) => h('span', {}, h('span', { class: 'dot', style: `background:var(--o-${l})`, 'aria-hidden': 'true' }), `${LETTER[l] || '?'} · ${originName(l)}`)));
    // conservación
    const cons = conservationCheck(frames, meta.initial_total);
    conservation.className = 'conservation ' + (cons.ok && summary.conserved ? 'ok' : 'ko');
    conservation.replaceChildren(h('span', { 'aria-hidden': 'true' }, cons.ok && summary.conserved ? '✓ ' : '✗ '),
      cons.ok && summary.conserved
        ? `Dinero conservado: ${fmtInt(meta.initial_total)} fichas (vivos + banco) en las ${cons.rounds} rondas, comprobado ronda a ronda.`
        : `¡El dinero no se conserva en ${cons.bad} rondas!`);
    // resumen
    const x0 = frames[0].x, x1 = summary.exploitability;
    summaryEl.replaceChildren(h('p', {},
      h('strong', {}, meta.control ? 'Control sin selección: ' : 'Con selección: '),
      `la población ${END_ES[summary.end_reason] || summary.end_reason} en ${summary.rounds} rondas (régimen: ${REGIME_ES[summary.regime] || summary.regime}), con ${summary.final_size} agentes al final, ${fmtInt(summary.total_births)} nacimientos y generación máxima ${summary.max_generation ?? '—'}. `,
      `Explotabilidad media: ${fmt(x0, 3)} → ${fmt(x1, 3)}.`,
      meta.control ? ' Sin selección no debería bajar de forma sistemática.' : ' Compárala con el control (casilla de arriba) o con varias semillas en el Laboratorio.'));
    // gráficas
    const xs = (fn) => frames.map((f) => [f.r, fn(f)]);
    const sizeSeries = labels.map((l, i) => ({ name: originName(l), color: `var(--o-${l})`, points: xs((f) => f.lab[i]) }))
      .concat([{ name: 'total', color: 'var(--text)', dash: '4 3', width: 1.4, points: xs((f) => f.n) }]);
    const expPts = frames.filter((f) => f.x !== null).map((f) => [f.r, f.x]);
    charts = {
      size: lineChart(cSize, { title: 'Agentes por origen y ronda', xLabel: 'ronda', yLabel: 'agentes', yMin: 0, height: 220, series: sizeSeries, digits: 0 }),
      div: lineChart(cDiv, { title: 'Diversidad por ronda', xLabel: 'ronda', yLabel: 'L1', yMin: 0, height: 220, series: [{ name: 'diversidad', color: 'var(--c1)', dash: '', points: xs((f) => f.div) }] }),
      exp: lineChart(cExp, { title: 'Explotabilidad media por ronda', xLabel: 'ronda', yLabel: 'fichas/mano', yMin: 0, height: 220,
        series: [{ name: 'explotabilidad media', color: 'var(--c2)', dash: '', points: expPts, markers: true }], refs: [{ y: 0, label: 'Nash' }] }),
    };
    selected = null;
    showAgent();
    seek(0);
    if (!reducedMotion()) play();
  }

  // ---------------------------------------------------------------- dibujo
  function draw() {
    if (!res) return;
    const dpr = window.devicePixelRatio || 1;
    const cw = Math.round(canvas.clientWidth * dpr) || W, ch = Math.round((cw * H) / W);
    if (canvas.width !== cw) { canvas.width = cw; canvas.height = ch; }
    const ctx = canvas.getContext('2d');
    const s = cw / W;
    ctx.setTransform(s, 0, 0, s, 0, 0);
    ctx.clearRect(0, 0, W, H);
    const f = res.frames[cur];
    const born = new Set(f.b.map((b) => b[0]));
    const colors = Object.fromEntries(res.meta.labels.map((l) => [l, cssVar(`--o-${l}`) || '#888']));
    const ink = cssVar('--text'), surface = cssVar('--surface');
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    for (const [id, x, y, r] of lay[cur]) {
      const a = info.get(id);
      ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI);
      ctx.fillStyle = colors[a.label]; ctx.globalAlpha = 0.88; ctx.fill(); ctx.globalAlpha = 1;
      ctx.lineWidth = 1; ctx.strokeStyle = surface; ctx.stroke();
      if (born.has(id) && cur > 0) { ctx.setLineDash([3, 2]); ctx.lineWidth = 1.5; ctx.strokeStyle = ink; ctx.beginPath(); ctx.arc(x, y, r + 2.5, 0, 2 * Math.PI); ctx.stroke(); ctx.setLineDash([]); }
      if (r >= 9) { ctx.fillStyle = surface; ctx.font = `600 ${Math.min(16, r * 0.9)}px system-ui, sans-serif`; ctx.fillText(LETTER[a.label] || '?', x, y + 0.5); }
      if (id === selected) { ctx.lineWidth = 3; ctx.strokeStyle = ink; ctx.beginPath(); ctx.arc(x, y, r + 4, 0, 2 * Math.PI); ctx.stroke(); }
    }
  }

  function seek(i) {
    if (!res) return;
    cur = Math.max(0, Math.min(res.frames.length - 1, i));
    scrub.value = cur;
    const f = res.frames[cur];
    roundLbl.textContent = `ronda ${f.r} / ${res.frames.length - 1}`;
    const living = f.tm - f.bank;
    kpis.replaceChildren(
      kpi(f.r, 'ronda'), kpi(fmtInt(f.n), 'agentes vivos'),
      kpi(`${fmtInt(living)} + ${fmtInt(f.bank)}`, `fichas de los vivos + banco = ${fmtInt(f.tm)}`),
      kpi(fmt(lastX(cur), 3), 'explotabilidad media (último muestreo)'));
    draw();
    for (const c of Object.values(charts || {})) c.setCursor(f.r);
    fillAgentSelect();
    if (selected !== null) showAgent();
  }
  const kpi = (v, l) => h('div', { class: 'kpi' }, h('div', { class: 'v' }, String(v)), h('div', { class: 'l' }, l));
  function lastX(i) { for (let k = i; k >= 0; k--) if (res.frames[k].x !== null) return res.frames[k].x; return null; }

  function fillAgentSelect() {
    const list = res.frames[cur].a.slice().sort((p, q) => q[1] - p[1] || p[0] - q[0]);
    agentSel.replaceChildren(h('option', { value: '' }, '— ninguno —'),
      ...list.map(([id, m]) => h('option', { value: id, selected: id === selected ? '' : null }, `#${id} · ${originName(info.get(id).label)} · ${fmtInt(m)} fichas`)));
    agentSel.value = selected !== null && list.some(([id]) => id === selected) ? String(selected) : '';
  }

  // ---------------------------------------------------------------- reproducción
  function play() {
    if (!res) return;
    if (cur >= res.frames.length - 1) seek(0);
    playing = true; playBtn.textContent = '❚❚'; playBtn.setAttribute('aria-label', 'Pausar');
    lastT = performance.now(); acc = 0;
    raf = requestAnimationFrame(tick);
  }
  function pause() {
    playing = false; cancelAnimationFrame(raf);
    playBtn.textContent = '▶'; playBtn.setAttribute('aria-label', 'Reproducir');
  }
  function tick(t) {
    if (!playing) return;
    acc += ((t - lastT) / 1000) * 12 * speed; lastT = t;
    if (acc >= 1) {
      const step = Math.floor(acc); acc -= step;
      seek(cur + step);
      if (cur >= res.frames.length - 1) { pause(); return; }
    }
    raf = requestAnimationFrame(tick);
  }
  scrub.addEventListener('input', () => { pause(); seek(Number(scrub.value)); });
  canvas.addEventListener('keydown', (e) => {
    if (!res) return;
    if (e.key === 'ArrowRight') { pause(); seek(cur + 1); e.preventDefault(); }
    else if (e.key === 'ArrowLeft') { pause(); seek(cur - 1); e.preventDefault(); }
    else if (e.key === ' ') { playing ? pause() : play(); e.preventDefault(); }
  });
  canvas.addEventListener('click', (e) => {
    if (!res) return;
    const rect = canvas.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * W, y = ((e.clientY - rect.top) / rect.height) * H;
    let best = null, bd = Infinity;
    for (const [id, ax, ay, r] of lay[cur]) { const d = Math.hypot(ax - x, ay - y); if (d <= r + 4 && d < bd) { bd = d; best = id; } }
    select(best);
  });
  agentSel.addEventListener('change', () => select(agentSel.value === '' ? null : Number(agentSel.value)));
  function select(id) { selected = id; draw(); fillAgentSelect(); showAgent(); }
  window.addEventListener('themechange', () => draw());
  new ResizeObserver(() => draw()).observe(canvas);

  // ---------------------------------------------------------------- agente seleccionado
  let agentReq = 0;
  async function showAgent() {
    if (!res || selected === null) { agentPanel.replaceChildren(h('p', { class: 'muted small' }, 'Haz clic en un círculo (o elige uno en la lista) para ver su linaje, su dinero y su estrategia.')); return; }
    const a = info.get(selected);
    const chain = [];
    for (let p = a; p; p = info.get(p.parent)) chain.unshift(p);
    const now = res.frames[cur].a.find(([id]) => id === selected);
    const money = res.frames.map((f) => { const e = f.a.find(([id]) => id === selected); return e ? [f.r, e[1]] : [f.r, null]; }).filter((p) => p[1] !== null);
    const fate = a.divided !== undefined ? `se dividió en la ronda ${res.frames[a.divided].r}` : a.died !== undefined ? `murió (o fue eliminado por el tope) en la ronda ${res.frames[a.died].r}` : 'sigue vivo al final';
    const chartEl = h('div');
    const strat = h('div');
    agentPanel.replaceChildren(
      h('div', { class: 'kpis' },
        kpi(`#${a.id}`, originName(a.label)), kpi(now ? fmtInt(now[1]) : '—', `fichas en la ronda ${res.frames[cur].r}`),
        kpi(a.gen, 'generación'), kpi(a.born === 0 ? 'inicial' : res.frames[a.born].r, 'ronda de nacimiento')),
      h('p', { class: 'small' }, `Este agente ${fate}.`),
      h('p', { class: 'small muted' }, 'Linaje (desde el antepasado inicial):'),
      h('div', { class: 'lineage' }, ...chain.flatMap((p, i) => [i ? h('span', { 'aria-hidden': 'true', class: 'muted' }, '→') : null,
        h('span', {}, `#${p.id} (gen ${p.gen})`)]).filter(Boolean)),
      chartEl, strat);
    lineChart(chartEl, { title: `Dinero del agente ${a.id}`, xLabel: 'ronda', yLabel: 'fichas', yMin: 0, height: 160,
      series: [{ name: 'dinero', color: `var(--o-${a.label})`, dash: '', points: money }] });
    const req = ++agentReq;
    if (a.divided === undefined && a.died === undefined) {
      try {
        const st = await call('run_agent', { run: res.run, id: a.id });
        if (req !== agentReq || !st) return;
        strat.replaceChildren(h('p', { class: 'small muted' }, `Estrategia al final (explotabilidad ${fmt(st.exploitability, 3)}, distancia a Nash ${fmt(st.nash_distance, 3)}):`), strategyGrid(st.vector));
      } catch (e) { strat.replaceChildren(errorBox(e)); }
    } else {
      strat.replaceChildren(h('p', { class: 'small muted' }, 'La estrategia solo se consulta para los agentes vivos al final de la ejecución.'));
    }
  }

  // ---------------------------------------------------------------- paridad
  async function parityCheck() {
    parityBtn.disabled = true; parityOut.replaceChildren(h('p', { class: 'muted' }, 'Ejecutando…'));
    const t0 = performance.now();
    try {
      const text = await loadDataText('paridad.json');
      const r = await call('parity_check', { stored_text: text });
      const ms = performance.now() - t0;
      const row = (name, x) => h('li', {}, h('strong', {}, name), `: parte discreta ${x.discrete_equal && x.discrete_digest_ok ? 'idéntica' : 'DISTINTA'}; diferencia relativa máxima en decimales ${x.max_rel_float_diff.toExponential(1).replace('.', ',')}${x.bitwise_equal ? ' (idéntico bit a bit)' : ''}.`);
      parityOut.replaceChildren(
        h('p', { class: 'conservation ' + (r.ok ? 'ok' : 'ko') }, h('span', { 'aria-hidden': 'true' }, r.ok ? '✓ ' : '✗ '), r.ok ? 'Coincide con CPython.' : 'No coincide con CPython.'),
        h('ul', { class: 'small' }, row('Con selección', r.results.seleccion), row('Control', r.results.control)),
        h('p', { class: 'small muted' }, `${fmt(ms / 1000, 2)} s. Las diferencias de ~1e-16 vienen de que Python 3.12+ suma los decimales con compensación de errores.`));
    } catch (e) { parityOut.replaceChildren(errorBox(e)); }
    parityBtn.disabled = false;
  }

  live.append(configCard, arenaCard, agentCard, chartsCard, parityCard);
  const needsPy = [configCard, arenaCard, agentCard, chartsCard, parityCard];
  needsPy.forEach((c) => { c.dataset.py = 'off'; c.classList.add('needs-py'); });
  pyGate(live, () => {
    needsPy.forEach((c) => { c.dataset.py = 'on'; });
    run();
  }, 'Esta pestaña');
}

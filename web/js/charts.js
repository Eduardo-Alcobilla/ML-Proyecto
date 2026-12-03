// Gráficas SVG sin dependencias: líneas (con bandas y referencia) y barras con intervalos.
// Cada gráfica lleva role="img" con una descripción y una leyenda en texto: la información
// no depende solo del color (las series también se distinguen por el trazo).
import { h, fmt } from './ui.js';

const NS = 'http://www.w3.org/2000/svg';
const s = (tag, attrs = {}) => {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) el.setAttribute(k, v);
  return el;
};
export const DASHES = ['', '6 4', '2 3', '10 3 2 3', '1 5'];
// Ancho del viewBox según el contenedor: en móvil el texto no se encoge hasta ser ilegible.
const widthFor = (el) => Math.max(340, Math.min(760, Math.round(el.clientWidth || 640)));

function niceTicks(lo, hi, n = 5) {
  if (!(hi > lo)) { hi = lo + 1; }
  const span = hi - lo;
  const step0 = span / n;
  const mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((st) => span / st <= n) || 10 * mag;
  const ticks = [];
  for (let t = Math.ceil(lo / step) * step; t <= hi + step * 1e-9; t += step) ticks.push(+t.toFixed(10));
  return { ticks, step };
}

/**
 * lineChart(contenedor, opciones) -> {update(opciones), setCursor(x)}
 * opciones: {title, xLabel, yLabel, yMin, yMax, height, series: [{name, color, dash, width,
 * points: [[x, y]], band: [[x, lo, hi]]}], refs: [{y, label}], digits}
 */
export function lineChart(container, opts) {
  container.classList.add('chart');
  const fig = h('figure', { style: 'margin:0' });
  const svgBox = h('div', { role: 'img' });
  const legend = h('div', { class: 'legend' });
  fig.append(svgBox, legend);
  container.replaceChildren(fig);
  let cursorLine = null;
  let geom = null;

  function render(o) {
    const W = widthFor(container), H = Math.round((o.height || 260) * Math.min(1, Math.max(0.75, W / 640))), m = { l: 48, r: 14, t: 12, b: 36 };
    const all = o.series.flatMap((se) => [...(se.points || []), ...(se.band || []).flatMap(([x, lo, hi]) => [[x, lo], [x, hi]])])
      .filter(([, y]) => y !== null && y !== undefined && !Number.isNaN(y));
    const xs = all.map((p) => p[0]);
    const ys = all.map((p) => p[1]).concat((o.refs || []).map((r) => r.y));
    let x0 = o.xMin ?? Math.min(...xs), x1 = o.xMax ?? Math.max(...xs);
    if (!(x1 > x0)) x1 = x0 + 1;
    let y0 = o.yMin ?? Math.min(...ys), y1 = o.yMax ?? Math.max(...ys);
    if (!isFinite(y0) || !isFinite(y1)) { y0 = 0; y1 = 1; }
    if (o.yMin === undefined) { const pad = (y1 - y0) * 0.06 || 0.5; y0 -= pad; }
    if (o.yMax === undefined) { const pad = (y1 - y0) * 0.06 || 0.5; y1 += pad; }
    const X = (x) => m.l + ((x - x0) / (x1 - x0)) * (W - m.l - m.r);
    const Y = (y) => H - m.b - ((y - y0) / (y1 - y0)) * (H - m.t - m.b);
    geom = { X, Y, m, W, H };
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'xMidYMid meet' });
    const gx = s('g', { class: 'axis' }), gy = s('g', { class: 'axis' });
    const { ticks: yt } = niceTicks(y0, y1, 5);
    for (const t of yt) {
      if (t < y0 - 1e-12 || t > y1 + 1e-12) continue;
      svg.append(s('line', { class: 'gridline', x1: m.l, x2: W - m.r, y1: Y(t), y2: Y(t) }));
      const tx = s('text', { x: m.l - 6, y: Y(t) + 4, 'text-anchor': 'end' });
      tx.textContent = fmt(t, o.digits ?? (Math.abs(y1 - y0) < 2 ? 2 : 0));
      gy.append(tx);
    }
    const { ticks: xt } = niceTicks(x0, x1, 6);
    for (const t of xt) {
      if (t < x0 - 1e-9 || t > x1 + 1e-9) continue;
      gx.append(s('line', { x1: X(t), x2: X(t), y1: H - m.b, y2: H - m.b + 4 }));
      const tx = s('text', { x: X(t), y: H - m.b + 16, 'text-anchor': 'middle' });
      tx.textContent = fmt(t, 0);
      gx.append(tx);
    }
    gx.append(s('line', { x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b }));
    svg.append(gx, gy);
    if (o.xLabel) { const t = s('text', { class: 'lbl', x: (m.l + W - m.r) / 2, y: H - 4, 'text-anchor': 'middle' }); t.textContent = o.xLabel; svg.append(t); }
    if (o.yLabel) { const t = s('text', { class: 'lbl', x: 12, y: m.t + 2, 'text-anchor': 'start' }); t.textContent = o.yLabel; svg.append(t); }
    for (const r of o.refs || []) {
      if (r.y < y0 || r.y > y1) continue;
      svg.append(s('line', { class: 'ref', x1: m.l, x2: W - m.r, y1: Y(r.y), y2: Y(r.y) }));
      if (r.label) { const t = s('text', { class: 'lbl', x: W - m.r - 4, y: Y(r.y) - 5, 'text-anchor': 'end' }); t.textContent = r.label; svg.append(t); }
    }
    o.series.forEach((se, i) => {
      if (se.band && se.band.length) {
        const up = se.band.map(([x, , hi]) => `${X(x)},${Y(hi)}`);
        const dn = se.band.slice().reverse().map(([x, lo]) => `${X(x)},${Y(lo)}`);
        svg.append(s('polygon', { points: [...up, ...dn].join(' '), fill: se.color, opacity: 0.16, stroke: 'none' }));
      }
      const pts = (se.points || []).filter(([, y]) => y !== null && y !== undefined && !Number.isNaN(y));
      if (!pts.length) return;
      const d = pts.map(([x, y], k) => `${k ? 'L' : 'M'}${X(x).toFixed(1)},${Y(y).toFixed(1)}`).join('');
      svg.append(s('path', { d, fill: 'none', stroke: se.color, 'stroke-width': se.width || 2.2,
        'stroke-dasharray': se.dash ?? DASHES[i % DASHES.length], 'stroke-linejoin': 'round', opacity: se.opacity ?? 1 }));
      if (se.markers) for (const [x, y] of pts) svg.append(s('circle', { cx: X(x), cy: Y(y), r: 2.6, fill: se.color }));
    });
    cursorLine = s('line', { class: 'ref', x1: 0, x2: 0, y1: m.t, y2: H - m.b, visibility: 'hidden' });
    svg.append(cursorLine);
    svgBox.replaceChildren(svg);
    svgBox.setAttribute('aria-label', o.title || 'Gráfica');
    legend.replaceChildren(...o.series.filter((se) => se.name && !se.hideLegend).map((se, i) => h('span', {},
      h('span', { class: 'sw', style: `border-top-color:${se.color};border-top-style:${(se.dash ?? DASHES[i % DASHES.length]) ? 'dashed' : 'solid'}` }), se.name)));
  }
  render(opts);
  return {
    update: (o) => render(o),
    setCursor(x) {
      if (!geom || x === null || x === undefined) { cursorLine && cursorLine.setAttribute('visibility', 'hidden'); return; }
      const px = geom.X(x);
      cursorLine.setAttribute('x1', px); cursorLine.setAttribute('x2', px);
      cursorLine.setAttribute('visibility', 'visible');
    },
  };
}

/**
 * Barras horizontales con intervalo opcional: items [{label, value, lo, hi, color, note}].
 * El valor se escribe junto a cada barra.
 */
export function barChart(container, { items, title, digits = 3, unit = '', min, max, refs = [] }) {
  container.classList.add('chart');
  const W = widthFor(container), rowH = 34, m = { l: W < 480 ? 112 : 150, r: 60, t: 8, b: 26 };
  const H = m.t + m.b + rowH * items.length;
  const vals = items.flatMap((it) => [it.value, it.lo ?? it.value, it.hi ?? it.value]).concat(refs.map((r) => r.x), [0]);
  let x0 = min ?? Math.min(...vals), x1 = max ?? Math.max(...vals);
  const pad = (x1 - x0) * 0.08 || 0.1; if (min === undefined) x0 -= pad; if (max === undefined) x1 += pad;
  const X = (x) => m.l + ((x - x0) / (x1 - x0)) * (W - m.l - m.r);
  const svg = s('svg', { viewBox: `0 0 ${W} ${H}` });
  const { ticks } = niceTicks(x0, x1, 5);
  const ax = s('g', { class: 'axis' });
  for (const t of ticks) {
    if (t < x0 || t > x1) continue;
    svg.append(s('line', { class: 'gridline', x1: X(t), x2: X(t), y1: m.t, y2: H - m.b }));
    const tx = s('text', { x: X(t), y: H - m.b + 15, 'text-anchor': 'middle' }); tx.textContent = fmt(t, 2); ax.append(tx);
  }
  svg.append(ax);
  svg.append(s('line', { x1: X(0), x2: X(0), y1: m.t, y2: H - m.b, stroke: 'currentColor', opacity: 0.5 }));
  for (const r of refs) svg.append(s('line', { class: 'ref', x1: X(r.x), x2: X(r.x), y1: m.t, y2: H - m.b }));
  items.forEach((it, i) => {
    const yc = m.t + rowH * i + rowH / 2;
    const lab = s('text', { class: 'lbl', x: m.l - 8, y: yc + 4, 'text-anchor': 'end', style: 'font-size:12px' }); lab.textContent = it.label;
    const xa = X(Math.min(0, it.value)), xb = X(Math.max(0, it.value));
    svg.append(lab, s('rect', { x: xa, y: yc - 9, width: Math.max(1, xb - xa), height: 18, rx: 3, fill: it.color || 'var(--c1)', opacity: 0.85 }));
    if (it.lo !== undefined && it.hi !== undefined) {
      svg.append(s('line', { x1: X(it.lo), x2: X(it.hi), y1: yc, y2: yc, stroke: 'var(--text)', 'stroke-width': 1.5 }));
      for (const v of [it.lo, it.hi]) svg.append(s('line', { x1: X(v), x2: X(v), y1: yc - 6, y2: yc + 6, stroke: 'var(--text)', 'stroke-width': 1.5 }));
    }
    const vt = s('text', { class: 'lbl', x: W - m.r + 6, y: yc + 4, style: 'font-size:12px' });
    vt.textContent = `${fmt(it.value, digits)}${unit}`;
    svg.append(vt);
  });
  const box = h('div', { role: 'img', 'aria-label': `${title}: ${items.map((it) => `${it.label} ${fmt(it.value, digits)}`).join('; ')}` });
  box.append(svg);
  container.replaceChildren(box);
}

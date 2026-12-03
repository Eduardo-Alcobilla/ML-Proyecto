// Utilidades de interfaz compartidas por las pestañas.
import { ensurePython, onStatus } from './py.js';

export const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Número en formato español; null/NaN -> «—». */
export function fmt(x, digits = 3) {
  if (x === null || x === undefined || Number.isNaN(x)) return '—';
  return Number(x).toLocaleString('es-ES', { minimumFractionDigits: digits, maximumFractionDigits: digits });
}
export function fmtSigned(x, digits = 3) {
  if (x === null || x === undefined || Number.isNaN(x)) return '—';
  return (x > 0 ? '+' : x < 0 ? '−' : '') + fmt(Math.abs(x), digits);
}
export const fmtInt = (x) => (x === null || x === undefined ? '—' : Number(x).toLocaleString('es-ES'));

/** Crea un elemento: h('div', {class: 'x', onclick: fn}, 'texto', otroNodo). */
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'html') el.innerHTML = v;
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else if (v === true) el.setAttribute(k, '');
    else el.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

const dataCache = new Map();
/** Lee un JSON precalculado de web/data/ (ruta relativa: funciona bajo /ML-Proyecto/). */
export function loadData(name) {
  if (!dataCache.has(name)) {
    dataCache.set(name, fetch(`data/${name}`).then((r) => {
      if (!r.ok) throw new Error(`No se encontró data/${name} (${r.status})`);
      return r.json();
    }));
  }
  return dataCache.get(name);
}
export function loadDataText(name) {
  return fetch(`data/${name}`).then((r) => { if (!r.ok) throw new Error(`data/${name}`); return r.text(); });
}

/** Color resuelto de una variable CSS (para canvas). */
export const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export const ORIGINS = {
  aleatoria: 'Aleatoria',
  heuristico: 'Heurística',
  nash: 'Nash',
  uniforme: 'Uniforme',
  siempre_iguala: 'Siempre iguala',
};
export const originName = (k) => ORIGINS[k] || k;
export const originColor = (k) => `var(--o-${k}, var(--c1))`;

export const STATE_LABELS = [];  // se rellena con las etiquetas de los 12 estados
export const CARDS = ['J', 'Q', 'K'];
export const HISTS = ['', 'p', 'b', 'pb'];
export const HIST_LABEL = { '': 'abre', p: 'tras pasar', b: 'ante apuesta', pb: 'pasa y le apuestan' };
export const HIST_ACTION = { '': 'apostar', p: 'apostar', b: 'igualar', pb: 'igualar' };
export const ACTION_ES = { check: 'pasa', bet: 'apuesta', fold: 'se retira', call: 'iguala' };

/**
 * Bloque que carga Python cuando la pestaña lo necesita. Muestra el progreso y un botón de
 * reintento si falla la red. `onReady` se llama una sola vez, cuando Python está listo.
 */
export function pyGate(container, onReady, what = 'Esta pestaña') {
  const bar = h('span');
  const text = h('p', { class: 'small muted', 'aria-live': 'polite' }, 'Preparando…');
  const retry = h('button', { class: 'btn', type: 'button', hidden: true, onclick: () => start() }, 'Reintentar');
  const box = h('div', { class: 'card py-loader', role: 'status' },
    h('p', {}, h('strong', {}, `${what} ejecuta el código Python del proyecto en tu navegador.`),
      ' La primera vez se descarga Pyodide (unos 5 MB comprimidos); después queda en la caché.'),
    h('div', { class: 'progress', role: 'progressbar', 'aria-label': 'Carga de Python', 'aria-valuemin': 0, 'aria-valuemax': 100 }, bar),
    text, retry);
  container.prepend(box);
  let done = false;
  let off = null;
  off = onStatus((s) => {
    if (s.status === 'loading') {
      const pct = Math.round((100 * (s.step + 0.5)) / (s.total + 0.5));
      bar.style.width = `${pct}%`;
      bar.parentElement.setAttribute('aria-valuenow', pct);
      text.textContent = s.text;
    } else if (s.status === 'error') {
      text.innerHTML = '';
      text.append(h('span', { class: 'ko' }, 'No se pudo cargar Python. '),
        'Comprueba tu conexión (Pyodide se descarga de cdn.jsdelivr.net) y vuelve a intentarlo. ',
        'El resto de la página sigue funcionando. ', h('span', { class: 'mono' }, `(${s.error})`));
      retry.hidden = false;
    } else if (s.status === 'ready' && !done) {
      done = true;
      box.remove();
      // Si Python ya estaba listo, onStatus llama antes de devolver `off`: se quita después.
      if (off) off(); else queueMicrotask(() => off && off());
      onReady(s.info);
    }
  });
  function start() { retry.hidden = true; ensurePython().catch(() => {}); }
  start();
}

/** Barra de botones de segmento accesible (radio). */
export function segmented(name, options, value, onChange, label) {
  const wrap = h('div', { class: 'btn-row', role: 'radiogroup', 'aria-label': label });
  const buttons = options.map(([v, text]) => h('button', {
    type: 'button', class: 'btn', role: 'radio', 'aria-checked': String(v === value),
    onclick: () => select(v),
  }, text));
  function select(v) {
    buttons.forEach((b, i) => b.setAttribute('aria-checked', String(options[i][0] === v)));
    buttons.forEach((b, i) => b.classList.toggle('primary', options[i][0] === v));
    onChange(v);
  }
  buttons.forEach((b, i) => b.classList.toggle('primary', options[i][0] === value));
  wrap.append(...buttons);
  return wrap;
}

/** Control deslizante con etiqueta y valor visible. */
export function slider({ id, label, min, max, step = 1, value, hint, format = (v) => v, onInput }) {
  const out = h('output', { for: id }, format(value));
  const input = h('input', { type: 'range', id, min, max, step, value, 'aria-describedby': hint ? `${id}-hint` : null });
  input.addEventListener('input', () => { out.textContent = format(Number(input.value)); onInput && onInput(Number(input.value)); });
  const field = h('div', { class: 'field' },
    h('div', { class: 'field-row' }, h('label', { for: id }, label), out), input,
    hint ? h('span', { class: 'hint', id: `${id}-hint` }, hint) : null);
  field.input = input;
  field.set = (v) => { input.value = v; out.textContent = format(Number(v)); };
  return field;
}

export function numberField({ id, label, min, max, value, hint }) {
  const input = h('input', { type: 'number', id, min, max, value, inputmode: 'numeric' });
  const field = h('div', { class: 'field' }, h('label', { for: id }, label), input,
    hint ? h('span', { class: 'hint' }, hint) : null);
  field.input = input;
  return field;
}

export function errorBox(err) {
  return h('p', { class: 'callout warn', role: 'alert' }, `Error: ${err.message || err}`);
}

// Formulario de configuración de una población y ejecución en el worker (con cancelación).
// Lo usan las pestañas Población y Laboratorio. Los límites son los de adapter.LIMITS.
import { call } from './py.js';
import { h, fmt, fmtInt, slider, numberField, originName } from './ui.js';

export const MIX_KEYS = ['aleatoria', 'heuristico', 'nash', 'uniforme', 'siempre_iguala'];
export const END_ES = {
  completed: 'completó todas las rondas',
  extinct: 'se extinguió',
  single_survivor: 'quedó un único superviviente',
  explosion: 'superó el tamaño máximo',
};
export const REGIME_ES = {
  extincion: 'extinción', crecimiento: 'crecimiento', declive: 'declive',
  oscilacion: 'oscilación', estabilizacion: 'estabilización',
};

/**
 * configForm(prefix, {seed}) -> elemento con .read() -> {config, control}
 * `seed: false` oculta la semilla (el laboratorio pide varias).
 */
export function configForm(prefix, { seed = true, defaults = {} } = {}) {
  const d = { n_agents: 24, n_rounds: 200, divide_threshold: 40, sigma: 0.05, hands_per_review: 20, seed: 1,
    mix: { aleatoria: 50, heuristico: 25, nash: 25, uniforme: 0, siempre_iguala: 0 }, ...defaults };
  const nAgents = slider({ id: `${prefix}-n`, label: 'Agentes iniciales', min: 2, max: 80, step: 1, value: d.n_agents, format: fmtInt,
    hint: 'Cada uno empieza con 20 fichas. Tope de la población: 150 agentes (se elimina a los más pobres).' });
  const rounds = slider({ id: `${prefix}-r`, label: 'Rondas', min: 10, max: 400, step: 10, value: d.n_rounds, format: fmtInt });
  const thr = slider({ id: `${prefix}-t`, label: 'Umbral de división (fichas)', min: 6, max: 200, step: 1, value: d.divide_threshold, format: fmtInt,
    hint: 'Un agente con al menos este dinero se divide en dos hijos.' });
  const sigma = slider({ id: `${prefix}-s`, label: 'Mutación σ', min: 0, max: 0.5, step: 0.01, value: d.sigma, format: (v) => fmt(v, 2) });
  const hands = slider({ id: `${prefix}-h`, label: 'Manos por revisión', min: 2, max: 100, step: 2, value: d.hands_per_review, format: fmtInt,
    hint: 'Manos que juega cada pareja antes de revisar quién se divide y quién muere (siempre pares: manos emparejadas).' });
  const seedField = numberField({ id: `${prefix}-seed`, label: 'Semilla', min: 0, max: 1000000000, value: d.seed });
  const control = h('input', { type: 'checkbox', id: `${prefix}-ctl` });
  const mixInputs = {};
  const mixSum = h('span', { class: 'small muted', 'aria-live': 'polite' });
  const mixBox = h('fieldset', { class: 'mix' }, h('legend', {}, 'Mezcla inicial (pesos)'),
    ...MIX_KEYS.map((k) => {
      const inp = h('input', { type: 'number', min: 0, max: 100, step: 5, value: d.mix[k] || 0, id: `${prefix}-mix-${k}`, inputmode: 'numeric' });
      inp.addEventListener('input', showMix);
      mixInputs[k] = inp;
      return h('div', { class: 'field mix-field' }, h('label', { for: inp.id }, h('span', { class: 'dot', style: `background:var(--o-${k})`, 'aria-hidden': 'true' }), originName(k)), inp);
    }), mixSum);
  function weights() {
    return Object.fromEntries(MIX_KEYS.map((k) => [k, Math.max(0, Number(mixInputs[k].value) || 0)]).filter(([, w]) => w > 0));
  }
  function showMix() {
    const w = weights(), tot = Object.values(w).reduce((a, b) => a + b, 0);
    const n = Number(nAgents.input.value);
    mixSum.textContent = tot > 0
      ? 'Se normaliza: ' + Object.entries(w).map(([k, v]) => `${originName(k)} ${fmt((100 * v) / tot, 0)} %`).join(', ') + ` de ${n} agentes.`
      : 'Pon algún peso mayor que 0.';
  }
  nAgents.input.addEventListener('input', showMix);
  showMix();

  const el = h('div', { class: 'config-form' },
    h('div', { class: 'grid grid-2' },
      h('div', {}, nAgents, rounds, thr),
      h('div', {}, sigma, hands, seed ? seedField : null)),
    mixBox,
    h('label', { class: 'check', for: control.id }, control,
      ' Control sin selección (', h('code', {}, 'PoblacionControl'), '): mismas reglas, pero el dinero se baraja al azar entre los agentes antes de cada revisión.'));

  el.read = () => {
    const w = weights();
    const keys = Object.keys(w);
    if (!keys.length) throw new Error('la mezcla inicial necesita algún peso mayor que 0');
    const tot = keys.reduce((s, k) => s + w[k], 0);
    const cfg = {
      n_agents: Number(nAgents.input.value), n_rounds: Number(rounds.input.value),
      divide_threshold: Number(thr.input.value), sigma: Number(sigma.input.value),
      hands_per_review: Number(hands.input.value),
      seed: Math.min(1e9, Math.max(0, Math.floor(Number(seedField.input.value) || 0))),
    };
    if (keys.length === 1) cfg.initial_strategy = keys[0];
    else { cfg.initial_strategy = 'mezcla'; cfg.initial_mix = Object.fromEntries(keys.map((k) => [k, w[k] / tot])); }
    return { config: cfg, control: control.checked };
  };
  el.setSeed = (s) => { seedField.input.value = s; };
  return el;
}

/**
 * Ejecuta una población completa en el worker, por tramos, para poder cancelar y mostrar el
 * progreso. Devuelve {meta, frames, summary, ms} o null si se canceló.
 */
export async function runPopulation({ config, control = false, light = false, onProgress, isCancelled, chunk = 20 }) {
  const t0 = performance.now();
  const start = await call('run_start', { config, control, light });
  const frames = [start.frame];
  let summary = null;
  try {
    for (;;) {
      if (isCancelled && isCancelled()) return null;
      const r = await call('run_advance', { run: start.run, n: chunk });
      frames.push(...r.frames);
      onProgress && onProgress(frames[frames.length - 1].r, config.n_rounds);
      if (r.done) { summary = r.summary; break; }
    }
  } finally {
    if (!summary) call('run_drop', { run: start.run }).catch(() => {});
  }
  return { run: start.run, meta: start.meta, frames, summary, ms: performance.now() - t0 };
}

/** Texto de la comprobación de conservación del dinero a partir de los fotogramas. */
export function conservationCheck(frames, initialTotal) {
  const bad = frames.filter((f) => f.tm !== initialTotal);
  return { ok: bad.length === 0, rounds: frames.length - 1, bad: bad.length };
}

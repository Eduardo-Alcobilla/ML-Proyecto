// Tabla de una estrategia: P(acción agresiva) en los 12 estados (carta × historial).
// El orden del vector es el de adapter.STATES: J'', J'p', J'b', J'pb', Q'', ..., K'pb'.
import { h, fmt, CARDS, HISTS } from './ui.js';

export const COLS = [
  ['', 'Abre', 'P(apostar)'],
  ['p', 'Le pasan', 'P(apostar)'],
  ['b', 'Le apuestan', 'P(igualar)'],
  ['pb', 'Pasó y le apuestan', 'P(igualar)'],
];
export const idx = (ci, hi) => ci * 4 + hi;
export const stateName = (i) => `${CARDS[Math.floor(i / 4)]} · ${COLS[i % 4][1].toLowerCase()}`;

/**
 * Pinta una estrategia. Con `editable`, cada casilla es un deslizador accesible y
 * `onChange(vector)` se llama al moverlo.
 */
export function strategyGrid(vector, { editable = false, onChange, compare = null, idPrefix = 's' } = {}) {
  const grid = h('div', { class: 'strat-grid' + (editable ? ' strat-edit' : '') });
  grid.append(h('span', {}));
  for (const [, title, sub] of COLS) grid.append(h('span', { class: 'h' }, title, h('br'), h('span', { class: 'small' }, sub)));
  const v = vector.slice();
  CARDS.forEach((card, ci) => {
    grid.append(h('strong', { style: 'font-family:Georgia,serif;font-size:1.05rem;padding-right:4px' }, card));
    HISTS.forEach((hist, hi) => {
      const i = idx(ci, hi);
      if (editable) {
        const out = h('output', {}, fmt(v[i], 2));
        const input = h('input', { type: 'range', min: 0, max: 1, step: 0.01, value: v[i], id: `${idPrefix}-${i}`,
          'aria-label': `Carta ${card}, ${COLS[hi][1].toLowerCase()}: ${COLS[hi][2]}` });
        input.addEventListener('input', () => { v[i] = Number(input.value); out.textContent = fmt(v[i], 2); onChange && onChange(v.slice()); });
        grid.append(h('div', { class: 'strat-cell' }, out, input));
      } else {
        const diff = compare ? v[i] - compare[i] : null;
        grid.append(h('div', { class: 'strat-cell', title: `${card} · ${COLS[hi][1]}: ${COLS[hi][2]} = ${fmt(v[i], 3)}` },
          fmt(v[i], 2),
          diff !== null && Math.abs(diff) >= 0.005 ? h('span', { class: 'small muted' }, ` (${diff > 0 ? '+' : '−'}${fmt(Math.abs(diff), 2)})`) : null,
          h('span', { class: 'bar', style: `width:${Math.round(v[i] * 100)}%`, 'aria-hidden': 'true' })));
      }
    });
  });
  grid.set = (nv) => {
    if (!editable) return;
    nv.forEach((x, i) => { const inp = grid.querySelector(`#${idPrefix}-${i}`); inp.value = x; inp.previousSibling.textContent = fmt(x, 2); v[i] = x; });
  };
  return grid;
}

// 1 · Entorno: una mano contra Nash, los cuatro rivales, la matriz de duelos y un duelo en vivo.
import { call } from '../py.js';
import { h, fmt, fmtSigned, fmtInt, loadData, pyGate, segmented, slider, numberField, errorBox, ACTION_ES } from '../ui.js';
import { strategyGrid } from '../strategy.js';
import { barChart } from '../charts.js';

const ACTION_BTN = { check: 'Pasar', bet: 'Apostar', fold: 'Retirarse', call: 'Igualar' };

export async function init(panel) {
  const data = await loadData('entorno.json');
  const names = Object.fromEntries(data.rivales.map((r) => [r.key, r.name]));

  // ---------------------------------------------------------------- cabecera
  panel.append(h('div', { class: 'section-head' },
    h('h1', {}, '1 · El entorno: Kuhn poker'),
    h('p', {}, 'Tres cartas (J < Q < K), dos jugadores. Cada uno pone 1 ficha y recibe una carta. El primero pasa o apuesta 1 ficha; ante una apuesta el otro se retira o iguala. Si nadie se retira, gana la carta más alta. Es el póker más pequeño que conserva los faroles, y su equilibrio de Nash se conoce de forma exacta.'),
    h('p', { class: 'small muted' }, 'Código: ', h('code', {}, 'environment.KuhnPoker'), ', ', h('code', {}, 'baselines.py'), ', ', h('code', {}, 'metrics.exploitability'), '.')));

  const live = h('div', { class: 'stack' });
  panel.append(live);

  // ---------------------------------------------------------------- jugar una mano
  const handCard = h('section', { class: 'card', 'aria-labelledby': 'hand-title' });
  let seat = 0, seed = Math.floor(Math.random() * 1e6), total = 0, played = 0;
  const table = h('div', { class: 'table-felt' });
  const actions = h('div', { class: 'btn-row', 'aria-label': 'Tus acciones' });
  const log = h('ol', { class: 'hand-log', 'aria-live': 'polite' });
  const score = h('p', { class: 'small muted' });
  const newBtn = h('button', { class: 'btn primary', type: 'button', onclick: () => newHand() }, 'Nueva mano');
  handCard.append(
    h('h2', { id: 'hand-title' }, 'Juega una mano contra el equilibrio de Nash'),
    h('p', { class: 'small muted' }, 'Tu rival usa ', h('code', {}, 'nash_equilibrium()'), ' en el asiento que le toque. A la larga nadie le gana: lo mejor que puedes hacer es no perder demasiado.'),
    h('div', { class: 'row' },
      segmented('asiento', [[0, 'Juego primero'], [1, 'Juego segundo']], 0, (v) => { seat = v; newHand(); }, 'Tu asiento'),
      newBtn),
    table, actions, log, score);

  function cardEl(c, hidden = false, label = '') {
    return h('div', { style: 'display:flex;flex-direction:column;align-items:center;gap:4px' },
      h('div', { class: 'playing-card' + (hidden ? ' back' : ''), role: 'img', 'aria-label': hidden ? `${label}: carta oculta` : `${label}: ${c}` }, hidden ? '?' : c),
      h('span', { class: 'small muted', 'aria-hidden': 'true' }, label));
  }
  function renderHand(st) {
    table.replaceChildren(cardEl(st.card, false, 'Tu carta'), cardEl(st.rival_card, !st.done, 'Nash'),
      h('div', {}, h('div', { class: 'kpi' }, h('div', { class: 'v' }, st.pot), h('div', { class: 'l' }, 'fichas en el bote')),
        h('p', { class: 'small muted', style: 'margin-top:6px' }, `Historial: «${st.history || '—'}»`)));
    log.replaceChildren(...st.log.map(([who, a]) => h('li', {}, h('strong', {}, who), ` ${ACTION_ES[a]}`)));
    actions.replaceChildren(...st.legal.map((a) => h('button', { class: 'btn', type: 'button', onclick: () => act(a) }, ACTION_BTN[a])));
    if (st.done) {
      total += st.payoff; played += 1;
      const msg = st.payoff > 0 ? `Ganas ${st.payoff} ficha${st.payoff > 1 ? 's' : ''}.` : `Pierdes ${-st.payoff} ficha${st.payoff < -1 ? 's' : ''}.`;
      log.append(h('li', {}, h('strong', { class: st.payoff > 0 ? 'ok' : 'ko' }, msg)));
      score.textContent = `Llevas ${played} mano${played > 1 ? 's' : ''}: ${fmtSigned(total, 0)} fichas (${fmtSigned(total / played, 2)} por mano).`;
      actions.append(h('button', { class: 'btn primary', type: 'button', onclick: () => newHand() }, 'Otra mano'));
      actions.lastChild.focus();
    } else if (actions.firstChild) {
      actions.firstChild.focus({ preventScroll: true });
    }
  }
  async function newHand() {
    seed += 1;
    try { renderHand(await call('hand_new', { seed, seat })); } catch (e) { actions.replaceChildren(errorBox(e)); }
  }
  async function act(a) {
    try { renderHand(await call('hand_act', { action: a })); } catch (e) { actions.replaceChildren(errorBox(e)); }
  }

  // ---------------------------------------------------------------- rivales
  const rivalsCard = h('section', { class: 'card', 'aria-labelledby': 'rivals-title' });
  const rivalsGrid = h('div', { class: 'grid grid-2' });
  const rivalsNote = h('p', { class: 'small muted', 'aria-live': 'polite' }, 'Valores de web/data/entorno.json (calculados con el mismo código). Se recalculan en tu navegador cuando Python esté listo.');
  rivalsCard.append(h('h2', { id: 'rivals-title' }, 'Los cuatro rivales de referencia'),
    h('p', { class: 'small muted' }, 'Probabilidad de la acción agresiva (apostar o igualar) en cada uno de los 12 estados: tu carta y lo que ha pasado antes. La explotabilidad es lo que ganaría por mano un rival que conociera la estrategia; vale 0 en Nash.'),
    rivalsGrid, rivalsNote);
  const DESC = {
    aleatorio: 'Elige al azar entre las dos acciones legales.',
    siempre_iguala: 'Nunca apuesta primero y siempre iguala.',
    heuristico: 'K apuesta e iguala; Q pasa e iguala; J pasa y se retira.',
    nash: 'Un equilibrio de Nash (α = 1/3), fusionado para los dos asientos.',
  };
  function renderRivals(rivals, liveCalc) {
    rivalsGrid.replaceChildren(...rivals.map((r) => h('article', {},
      h('h3', {}, r.name, ' ', h('span', { class: 'badge' }, `explotabilidad ${fmt(r.exploitability, 3)}`)),
      h('p', { class: 'small muted' }, DESC[r.key]),
      strategyGrid(r.vector))));
    if (liveCalc) rivalsNote.replaceChildren(h('span', { class: 'ok' }, '✓ '), `Recalculado en tu navegador con metrics.exploitability: coincide con los datos precalculados${liveCalc}.`);
  }
  renderRivals(data.rivales, null);

  // ---------------------------------------------------------------- matriz de duelos
  const keys = data.claves;
  const M = data.duelos.matriz_mean_a;
  const matrixCard = h('section', { class: 'card', 'aria-labelledby': 'matrix-title' },
    h('h2', { id: 'matrix-title' }, 'Matriz de duelos'),
    h('p', { class: 'small muted' }, `Ganancia media por mano de la fila contra la columna con `, h('code', {}, 'paired_match'),
      ` (${fmtInt(data.duelos.n_pairs)} parejas de manos con asientos y cartas intercambiados, semilla ${data.duelos.seed}). Positivo: gana la fila.`),
    h('div', { class: 'table-wrap' }, h('table', {},
      h('caption', {}, 'Fichas por mano (precalculado)'),
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'Fila \\ columna'), ...keys.map((k) => h('th', { scope: 'col' }, names[k])))),
      h('tbody', {}, ...keys.map((a, i) => h('tr', {}, h('th', { scope: 'row' }, names[a]),
        ...keys.map((b, j) => h('td', { class: i === j ? 'muted' : M[i][j] > 0.005 ? 'ok' : M[i][j] < -0.005 ? 'ko' : '' }, fmtSigned(M[i][j], 3)))))))),
    h('p', { class: 'note' }, 'Nash no pierde contra nadie, pero tampoco aprovecha a fondo los errores de los demás: el heurístico le gana más al aleatorio que Nash. Una celda de la diagonal no es exactamente 0 por el ruido de las cartas.'));

  // ---------------------------------------------------------------- duelo en vivo
  const duelOut = h('div', { 'aria-live': 'polite' });
  const selA = h('select', { id: 'duel-a' }, ...keys.map((k) => h('option', { value: k }, names[k])));
  const selB = h('select', { id: 'duel-b' }, ...keys.map((k) => h('option', { value: k }, names[k])));
  selA.value = 'heuristico'; selB.value = 'nash';
  const pairs = slider({ id: 'duel-n', label: 'Parejas de manos', min: 100, max: 20000, step: 100, value: 2000, format: fmtInt });
  const seedField = numberField({ id: 'duel-seed', label: 'Semilla', min: 0, max: 999999, value: 1 });
  const runBtn = h('button', { class: 'btn primary', type: 'button', onclick: runDuel }, 'Jugar el duelo');
  const duelCard = h('section', { class: 'card', 'aria-labelledby': 'duel-title' },
    h('h2', { id: 'duel-title' }, 'Duelo en vivo'),
    h('div', { class: 'grid grid-2' },
      h('div', {},
        h('div', { class: 'row' },
          h('div', { class: 'field' }, h('label', { for: 'duel-a' }, 'Jugador A'), selA),
          h('div', { class: 'field' }, h('label', { for: 'duel-b' }, 'Jugador B'), selB)),
        pairs, seedField, runBtn),
      duelOut));
  async function runDuel() {
    runBtn.disabled = true; duelOut.replaceChildren(h('p', { class: 'muted' }, 'Jugando…'));
    const t0 = performance.now();
    try {
      const n = Number(pairs.input.value), sd = Math.max(0, Math.floor(Number(seedField.input.value) || 0));
      const r = await call('duel', { a: selA.value, b: selB.value, n_pairs: n, seed: sd });
      const ms = performance.now() - t0;
      const chart = h('div');
      duelOut.replaceChildren(
        h('div', { class: 'kpis' },
          h('div', { class: 'kpi' }, h('div', { class: 'v' }, fmtSigned(r.mean_a, 3)), h('div', { class: 'l' }, `${names[selA.value]} (A), fichas por mano`)),
          h('div', { class: 'kpi' }, h('div', { class: 'v' }, fmtInt(r.hands)), h('div', { class: 'l' }, 'manos jugadas'))),
        chart,
        h('p', { class: 'small muted' }, `Total: A ${fmtSigned(r.total_a, 0)}, B ${fmtSigned(r.total_b, 0)} fichas (suma cero). ${fmt(ms / 1000, 2)} s en tu navegador.`));
      barChart(chart, { title: 'Ganancia por mano', items: [
        { label: `A: ${names[selA.value]}`, value: r.mean_a, color: 'var(--c1)' },
        { label: `B: ${names[selB.value]}`, value: r.mean_b, color: 'var(--c2)' }] });
    } catch (e) { duelOut.replaceChildren(errorBox(e)); }
    runBtn.disabled = false;
  }

  live.append(handCard, rivalsCard, matrixCard, duelCard);

  // ---------------------------------------------------------------- Python
  const needsPy = [handCard, duelCard];
  needsPy.forEach((c) => { c.dataset.py = 'off'; c.classList.add('needs-py'); });
  pyGate(live, async () => {
    needsPy.forEach((c) => { c.dataset.py = 'on'; });
    newHand();
    try {
      const rivals = await call('rivals');
      const maxDiff = Math.max(...rivals.map((r, i) => Math.abs(r.exploitability - data.rivales[i].exploitability)));
      renderRivals(rivals, maxDiff === 0 ? ' exactamente' : ` (diferencia máxima ${maxDiff.toExponential(1).replace('.', ',')})`);
    } catch (e) { rivalsNote.replaceChildren(errorBox(e)); }
  }, 'La mano contra Nash y el duelo en vivo');
}

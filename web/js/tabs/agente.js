// 2 · Agente: crear un agente, editar su estrategia, dividirlo y ver la deriva sin selección.
import { call } from '../py.js';
import { h, fmt, fmtInt, pyGate, segmented, slider, numberField, errorBox } from '../ui.js';
import { strategyGrid } from '../strategy.js';
import { lineChart } from '../charts.js';

const KINDS = [
  ['uniforme', 'Uniforme'],
  ['aleatoria', 'Aleatoria'],
  ['rival', 'Desde un rival'],
  ['nash', 'Nash'],
];
const BASELINES = [['heuristico', 'Heurístico'], ['siempre_iguala', 'Siempre iguala'], ['aleatorio', 'Aleatorio']];
const KIND_CODE = {
  uniforme: 'Strategy.uniform()',
  aleatoria: 'Strategy.random(rng)',
  rival: 'Strategy.from_baseline(…)',
  nash: 'Strategy.from_nash()',
};
const DRIFT_N = 150;

export async function init(panel) {
  panel.append(h('div', { class: 'section-head' },
    h('h1', {}, '2 · El agente'),
    h('p', {}, 'Un agente tiene dinero, una estrategia y un linaje. La estrategia es una tabla: en cada uno de los 12 estados (carta y lo que ha pasado antes) da la probabilidad de cada acción. Cuando un agente se divide, cada hijo recibe la mitad del dinero y una copia de la estrategia con ruido gaussiano de tamaño σ.'),
    h('p', { class: 'small muted' }, 'Código: ', h('code', {}, 'agent.Strategy'), ', ', h('code', {}, 'agent.Agent.divide'), ', ', h('code', {}, 'metrics.exploitability'), '.')));

  const live = h('div', { class: 'stack' });
  panel.append(live);

  // Estado: el agente actual (en JSON, tal como lo entiende adapter.divide).
  let agent = null;
  let nextId = 2;
  const history = []; // agentes anteriores del linaje, para mostrarlo

  // ---------------------------------------------------------------- crear
  let kind = 'uniforme';
  const baseSel = h('select', { id: 'ag-base' }, ...BASELINES.map(([v, t]) => h('option', { value: v }, t)));
  const baseField = h('div', { class: 'field', hidden: true }, h('label', { for: 'ag-base' }, 'Rival'), baseSel);
  const seedField = numberField({ id: 'ag-seed', label: 'Semilla', min: 0, max: 999999, value: 1 });
  seedField.hidden = true;
  const moneyField = numberField({ id: 'ag-money', label: 'Dinero inicial (fichas)', min: 2, max: 1000, value: 40 });
  const createBtn = h('button', { class: 'btn primary', type: 'button', onclick: create }, 'Crear el agente');
  const createMsg = h('p', { class: 'small muted', 'aria-live': 'polite' });
  const createCard = h('section', { class: 'card', 'aria-labelledby': 'ag-create-title' },
    h('h2', { id: 'ag-create-title' }, 'Crea un agente'),
    h('p', { class: 'small muted' }, 'Las cuatro formas de construir una estrategia que tiene el código.'),
    segmented('ag-kind', KINDS, kind, (v) => {
      kind = v; baseField.hidden = v !== 'rival'; seedField.hidden = v !== 'aleatoria';
    }, 'Tipo de estrategia'),
    h('div', { class: 'row', style: 'margin-top:12px' }, baseField, seedField, moneyField),
    h('div', { class: 'btn-row' }, createBtn), createMsg);

  // ---------------------------------------------------------------- editar
  const kpiExpl = h('div', { class: 'v' }, '—');
  const kpiNash = h('div', { class: 'v' }, '—');
  const kpiMoney = h('div', { class: 'v' }, '—');
  const kpiGen = h('div', { class: 'v' }, '—');
  const editHolder = h('div');
  const editCard = h('section', { class: 'card', 'aria-labelledby': 'ag-edit-title' },
    h('h2', { id: 'ag-edit-title' }, 'Edita su estrategia'),
    h('p', { class: 'small muted' }, 'Cada control es la probabilidad de la acción agresiva (apostar o igualar) en un estado. La explotabilidad se recalcula con ', h('code', {}, 'metrics.exploitability'), ' cada vez que mueves uno.'),
    h('div', { class: 'kpis', 'aria-live': 'polite' },
      h('div', { class: 'kpi' }, kpiExpl, h('div', { class: 'l' }, 'explotabilidad (fichas por mano)')),
      h('div', { class: 'kpi' }, kpiNash, h('div', { class: 'l' }, 'distancia a Nash (L1 media por estado)')),
      h('div', { class: 'kpi' }, kpiMoney, h('div', { class: 'l' }, 'dinero')),
      h('div', { class: 'kpi' }, kpiGen, h('div', { class: 'l' }, 'generación'))),
    editHolder);

  // Solo una petición en curso; si llegan más cambios mientras tanto, se calcula el último.
  let pending = null, busy = false;
  async function refreshInfo(vector) {
    pending = vector;
    if (busy) return;
    busy = true;
    while (pending) {
      const v = pending; pending = null;
      try {
        const info = await call('strategy_info', { vector: v });
        agent.vector = info.vector; agent.exploitability = info.exploitability; agent.nash_distance = info.nash_distance;
        showKpis();
      } catch (e) { editHolder.append(errorBox(e)); }
    }
    busy = false;
  }
  function showKpis() {
    kpiExpl.textContent = fmt(agent.exploitability, 3);
    kpiNash.textContent = fmt(agent.nash_distance, 3);
    kpiMoney.textContent = fmtInt(agent.money);
    kpiGen.textContent = String(agent.generation);
  }
  function showAgent() {
    showKpis();
    editHolder.replaceChildren(strategyGrid(agent.vector, { editable: true, idPrefix: 'ag-e', onChange: refreshInfo }));
    renderLineage();
  }

  async function create() {
    createBtn.disabled = true;
    try {
      const k = kind === 'rival' ? baseSel.value : kind;
      const seed = Math.max(0, Math.floor(Number(seedField.input.value) || 0));
      const money = Math.min(1000, Math.max(2, Math.floor(Number(moneyField.input.value) || 40)));
      const info = await call('strategy', { kind: k, seed });
      const label = kind === 'rival' ? BASELINES.find(([v]) => v === k)[1] : KINDS.find(([v]) => v === kind)[1];
      agent = { id: 1, money, parent_id: null, generation: 0, lineage: [], label, ...info };
      nextId = 2; history.length = 0;
      createMsg.textContent = `Agente 1 creado con ${KIND_CODE[kind]}, ${money} fichas.`;
      showAgent();
      divideOut.replaceChildren(h('p', { class: 'muted' }, 'Pulsa «Dividir» para ver a sus dos hijos.'));
    } catch (e) { createMsg.replaceChildren(errorBox(e)); }
    createBtn.disabled = false;
  }

  // ---------------------------------------------------------------- dividir
  let sigma = 0.05;
  const sigmaSlider = slider({ id: 'ag-sigma', label: 'Tamaño de la mutación σ', min: 0, max: 0.5, step: 0.01, value: sigma,
    format: (v) => fmt(v, 2), hint: 'Desviación del ruido gaussiano que se suma a cada probabilidad antes de renormalizar.',
    onInput: (v) => { sigma = v; } });
  const divSeed = numberField({ id: 'ag-div-seed', label: 'Semilla', min: 0, max: 999999, value: 1 });
  const divideBtn = h('button', { class: 'btn primary', type: 'button', onclick: divideNow }, 'Dividir');
  const divideOut = h('div', { 'aria-live': 'polite' });
  const lineageEl = h('div', { class: 'lineage', 'aria-label': 'Linaje del agente actual' });
  const divideCard = h('section', { class: 'card', 'aria-labelledby': 'ag-div-title' },
    h('h2', { id: 'ag-div-title' }, 'Divídelo'),
    h('p', { class: 'small muted' }, h('code', {}, 'Agent.divide'), ' reparte el dinero sin crear ni destruir fichas (el primer hijo recibe el suelo de la mitad), muta la estrategia de cada hijo por separado y deja al padre inactivo con 0 fichas.'),
    h('div', { class: 'row' }, sigmaSlider, divSeed),
    h('div', { class: 'btn-row' }, divideBtn),
    divideOut,
    h('h3', { style: 'margin-top:16px' }, 'Linaje'), lineageEl);

  function renderLineage() {
    const chain = [...history, agent];
    lineageEl.replaceChildren(...chain.flatMap((a, i) => [
      i ? h('span', { class: 'muted', 'aria-hidden': 'true' }, ' → ') : null,
      h('span', { class: 'badge' + (i === chain.length - 1 ? ' current' : '') },
        `#${a.id} · gen ${a.generation} · ${fmtInt(a.money)} fichas · expl. ${fmt(a.exploitability, 3)}`),
    ]).filter(Boolean));
  }

  async function divideNow() {
    if (!agent) return;
    divideBtn.disabled = true;
    try {
      const seed = Math.max(0, Math.floor(Number(divSeed.input.value) || 0));
      const parent = { ...agent };
      const r = await call('divide', { agent: { ...agent, next_id: nextId }, sigma, seed });
      nextId = r.next_id;
      const total = r.children.reduce((s, c) => s + c.money, 0);
      const childCard = (c, n) => h('article', { class: 'card', style: 'margin:0' },
        h('h3', {}, `Hijo ${n}: agente #${c.id}`),
        h('div', { class: 'kpis' },
          h('div', { class: 'kpi' }, h('div', { class: 'v' }, fmtInt(c.money)), h('div', { class: 'l' }, 'fichas')),
          h('div', { class: 'kpi' }, h('div', { class: 'v' }, fmt(c.distance_to_parent, 3)), h('div', { class: 'l' }, 'distancia L1 al padre')),
          h('div', { class: 'kpi' }, h('div', { class: 'v' }, fmt(c.exploitability, 3)), h('div', { class: 'l' }, `explotabilidad (padre ${fmt(parent.exploitability, 3)})`))),
        h('p', { class: 'small muted' }, `Linaje: ${c.lineage.map((x) => '#' + x).join(' → ')} → #${c.id}`),
        strategyGrid(c.vector, { compare: parent.vector }),
        h('div', { class: 'btn-row' }, h('button', { class: 'btn', type: 'button', onclick: () => follow(parent, c) }, `Seguir con el hijo ${n}`)));
      divideOut.replaceChildren(
        h('p', { class: 'conservation ok' }, h('span', { 'aria-hidden': 'true' }, '✓ '),
          `Dinero: padre ${fmtInt(parent.money)} → hijos ${r.children.map((c) => fmtInt(c.money)).join(' + ')} = ${fmtInt(total)}`,
          total === parent.money ? ' (se conserva).' : ' (¡no se conserva!)',
          ` El padre queda inactivo con ${fmtInt(r.parent.money)} fichas.`),
        h('p', { class: 'small muted' }, `Distancia L1 entre los dos hijos: ${fmt(r.distance_between_children, 3)}. Entre paréntesis, el cambio respecto al padre.`),
        h('div', { class: 'grid grid-2' }, ...r.children.map((c, i) => childCard(c, i + 1))));
      if (total !== parent.money) divideOut.firstChild.className = 'conservation ko';
      divSeed.input.value = seed + 1;
    } catch (e) { divideOut.replaceChildren(errorBox(e)); }
    divideBtn.disabled = false;
  }
  function follow(parent, child) {
    history.push({ ...parent, money: 0 });
    agent = { id: child.id, money: child.money, parent_id: child.parent_id, generation: child.generation,
      lineage: child.lineage, label: child.label, vector: child.vector, exploitability: child.exploitability,
      nash_distance: child.nash_distance };
    showAgent();
    divideOut.replaceChildren(h('p', { class: 'muted' }, `Ahora el agente actual es el #${agent.id}. Puedes volver a dividirlo.`));
    editCard.scrollIntoView({ block: 'start' });
  }

  // ---------------------------------------------------------------- deriva
  const driftSeed = numberField({ id: 'ag-drift-seed', label: 'Semilla', min: 0, max: 999999, value: 7 });
  const driftBtn = h('button', { class: 'btn primary', type: 'button', onclick: runDrift }, `${DRIFT_N} divisiones sin selección`);
  const driftOut = h('div', { 'aria-live': 'polite' });
  const driftCard = h('section', { class: 'card', 'aria-labelledby': 'ag-drift-title' },
    h('h2', { id: 'ag-drift-title' }, 'Mutación sin selección'),
    h('p', { class: 'small muted' }, `Partiendo del agente actual, se divide ${DRIFT_N} veces seguidas y siempre se sigue al primer hijo, sin mirar si juega mejor o peor (con la σ elegida arriba). Es lo que haría la evolución sin selección: un paseo aleatorio.`),
    h('div', { class: 'row' }, driftSeed),
    h('div', { class: 'btn-row' }, driftBtn), driftOut);

  async function runDrift() {
    if (!agent) return;
    driftBtn.disabled = true; driftOut.replaceChildren(h('p', { class: 'muted' }, 'Calculando…'));
    const t0 = performance.now();
    try {
      const seed = Math.max(0, Math.floor(Number(driftSeed.input.value) || 0));
      const r = await call('drift', { vector: agent.vector, n: DRIFT_N, sigma, seed });
      const ms = performance.now() - t0;
      const c1 = h('div'), c2 = h('div');
      const pts = (ys) => ys.map((y, i) => [i, y]);
      const e0 = r.exploitability[0], eN = r.exploitability[DRIFT_N];
      driftOut.replaceChildren(
        h('div', { class: 'grid grid-2' }, c1, c2),
        h('p', {}, `Tras ${DRIFT_N} divisiones (generación ${r.generation}) la explotabilidad pasa de ${fmt(e0, 3)} a ${fmt(eN, 3)} y la estrategia se ha alejado ${fmt(r.distance[DRIFT_N], 3)} de la original. `,
          h('strong', {}, 'Sin selección no hay nada que empuje hacia abajo:'), ' en una trayectoria la explotabilidad puede subir o bajar por azar (prueba otras semillas), pero la mutación sola solo dispersa la estrategia. Lo que la empuja hacia estrategias menos explotables es la selección por dinero (pestañas 3 y 4).'),
        h('p', { class: 'small muted' }, `${fmt(ms / 1000, 2)} s en tu navegador.`),
        h('details', {}, h('summary', {}, 'Estrategia final'), strategyGrid(r.final.vector, { compare: agent.vector })));
      lineChart(c1, { title: 'Distancia L1 a la estrategia original por división', xLabel: 'división', yLabel: 'distancia L1', yMin: 0,
        series: [{ name: 'distancia a la original', color: 'var(--c1)', dash: '', points: pts(r.distance) }] });
      lineChart(c2, { title: 'Explotabilidad por división', xLabel: 'división', yLabel: 'explotabilidad', yMin: 0,
        series: [{ name: 'explotabilidad', color: 'var(--c2)', dash: '', points: pts(r.exploitability) }],
        refs: [{ y: 0, label: 'Nash' }] });
    } catch (e) { driftOut.replaceChildren(errorBox(e)); }
    driftBtn.disabled = false;
  }

  live.append(createCard, editCard, divideCard, driftCard);
  const needsPy = [createCard, editCard, divideCard, driftCard];
  needsPy.forEach((c) => { c.dataset.py = 'off'; c.classList.add('needs-py'); });
  pyGate(live, async () => {
    needsPy.forEach((c) => { c.dataset.py = 'on'; });
    await create();
  }, 'Esta pestaña');
}

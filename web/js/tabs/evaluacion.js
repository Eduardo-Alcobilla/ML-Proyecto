// 4 · Evaluación: resultados precalculados con evaluar.py, errores.py y metrics.py.
import { h, fmt, fmtSigned, fmtInt, loadData } from '../ui.js';
import { lineChart, barChart, DASHES } from '../charts.js';
import { COLS } from '../strategy.js';

const RIVAL_ES = { aleatorio: 'Aleatorio', 'siempre iguala': 'Siempre iguala', 'heurístico': 'Heurístico', Nash: 'Nash' };
const RIVAL_COLOR = ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)'];

// Escala divergente para el mapa de diferencias (texto oscuro siempre legible sobre ella).
function diverging(v) {
  const t = Math.max(-1, Math.min(1, v));
  const a = Math.abs(t);
  const [r, g, b] = t >= 0 ? [214, 96, 77] : [67, 147, 195];
  const mix = (c) => Math.round(255 + (c - 255) * a);
  return `rgb(${mix(r)}, ${mix(g)}, ${mix(b)})`;
}

export async function init(panel) {
  let ev;
  try { ev = await loadData('evaluacion.json'); } catch (e) {
    panel.append(h('p', { class: 'callout warn' }, 'No se pudo leer data/evaluacion.json. Genera los datos con python tools/generar_datos_web.py.'));
    return;
  }
  const cfg = ev.control.config;
  const sel = ev.control.condiciones.seleccion, ctl = ev.control.condiciones.control;
  const sim = ev.simulacion;

  panel.append(h('div', { class: 'section-head' },
    h('h1', {}, '4 · Evaluación'),
    h('p', {}, `Resultados de `, h('code', {}, 'python evaluar.py'), ` con `, h('code', {}, ev.config_archivo), `: ${cfg.n_agents} agentes aleatorios, ${cfg.n_rounds} rondas, umbral de división ${cfg.divide_threshold}, σ = ${fmt(cfg.sigma, 2)}, tope de ${cfg.max_population} agentes. Las evaluaciones usan semillas distintas de las de la simulación.`),
    h('p', { class: 'small muted' }, 'Precalculado con el código del repositorio por ', h('code', {}, 'tools/generar_datos_web.py'),
      ev.origen?.commit ? ` (commit ${ev.origen.commit}, Python ${ev.origen.python})` : '', '. Los tests comprueban que coincide con lo que dejan evaluar.py en resultados/ y con una serie repetida.')));

  // ---------------------------------------------------------------- conclusión
  panel.append(h('section', { class: 'callout', 'aria-label': 'Conclusión' },
    h('p', {}, h('strong', {}, 'La selección funciona: '),
      `con selección por dinero la explotabilidad media pasa de ${fmt(sel.inicial, 2)} a ${fmt(sel.final_media, 2)} ± ${fmt(sel.final_desv, 2)} fichas por mano (media ± desviación de ${sel.semillas} semillas). `,
      `El control, con las mismas reglas pero el dinero barajado al azar antes de cada revisión, no mejora: ${fmt(ctl.inicial, 2)} → ${fmt(ctl.final_media, 2)} ± ${fmt(ctl.final_desv, 2)}. `,
      'Como lo único que cambia es la selección, la mejora se debe a ella y no a la mutación.'),
    h('p', {}, h('strong', {}, 'Pero no llega al equilibrio de Nash: '),
      `tras ${cfg.n_rounds} rondas la explotabilidad sigue lejos de 0, la población pierde contra Nash y contra el heurístico, y su estrategia media se aparta mucho de Nash en algunos estados. La selección por dinero premia ganar a los vecinos de ahora, no ser inexplotable.`)));

  const live = h('div', { class: 'stack' });
  panel.append(live);

  // ---------------------------------------------------------------- selección vs control
  const cCtl = h('div');
  const showSeeds = h('input', { type: 'checkbox', id: 'ev-seeds' });
  const ctlTable = h('div', { class: 'table-wrap' }, h('table', {},
    h('caption', {}, `Explotabilidad media (fichas por mano), ${sel.semillas} semillas (${ev.control.semillas.join(', ')})`),
    h('thead', {}, h('tr', {}, ...['Condición', 'Inicial', 'Final (media ± desv.)', ...ev.control.semillas.map((s) => `Semilla ${s}`)].map((t) => h('th', { scope: 'col' }, t)))),
    h('tbody', {}, ...[['Con selección', sel], ['Control sin selección', ctl]].map(([name, c]) => h('tr', {},
      h('th', { scope: 'row' }, name), h('td', {}, fmt(c.inicial, 3)), h('td', {}, `${fmt(c.final_media, 3)} ± ${fmt(c.final_desv, 3)}`),
      ...c.series.map((s) => h('td', {}, fmt(s.valores[s.valores.length - 1], 3))))))));
  function drawCtl() {
    const band = (c) => c.rondas.map((r, i) => [r, c.media[i] - c.desv[i], c.media[i] + c.desv[i]]);
    const mean = (c) => c.rondas.map((r, i) => [r, c.media[i]]);
    const series = [
      { name: 'selección por riqueza (media ± desv.)', color: 'var(--c1)', dash: '', width: 2.8, points: mean(sel), band: showSeeds.checked ? null : band(sel) },
      { name: 'control sin selección (media ± desv.)', color: 'var(--c2)', dash: DASHES[1], width: 2.8, points: mean(ctl), band: showSeeds.checked ? null : band(ctl) },
    ];
    if (showSeeds.checked) {
      for (const [c, color, dash] of [[sel, 'var(--c1)', ''], [ctl, 'var(--c2)', DASHES[1]]]) {
        for (const s of c.series) series.push({ name: '', hideLegend: true, color, dash, width: 1, opacity: 0.45, points: s.rondas.map((r, i) => [r, s.valores[i]]) });
      }
    }
    lineChart(cCtl, { title: 'Explotabilidad media por ronda: selección frente a control', xLabel: 'ronda', yLabel: 'fichas/mano', yMin: 0, height: 280,
      series, refs: [{ y: 0, label: 'Nash (0)' }] });
  }
  showSeeds.addEventListener('change', drawCtl);
  live.append(h('section', { class: 'card', 'aria-labelledby': 'ev-ctl-title' },
    h('h2', { id: 'ev-ctl-title' }, '¿La mejora viene de la selección?'),
    h('p', { class: 'small muted' }, h('code', {}, 'evaluar.comparar_con_control'), ': las mismas semillas con ', h('code', {}, 'Population'), ' y con ', h('code', {}, 'PoblacionControl'), `. Explotabilidad exacta (`, h('code', {}, 'metrics.exploitability'), `) media de los agentes, cada ${ev.control.cada} rondas.`),
    h('label', { class: 'check', for: 'ev-seeds' }, showSeeds, ' Mostrar cada semilla por separado'),
    cCtl, ctlTable));
  drawCtl();

  // ---------------------------------------------------------------- contra los rivales
  const cFinal = h('div');
  const fin = ev.evaluacion_final;
  live.append(h('section', { class: 'card', 'aria-labelledby': 'ev-fin-title' },
    h('h2', { id: 'ev-fin-title' }, 'Resultados contra los cuatro rivales'),
    h('p', { class: 'small muted' }, h('code', {}, 'evaluar.evaluacion_final'), `: ${fin[0].agentes} agentes de la población final al azar, 1000 parejas de manos contra cada rival. Barra: ganancia media por mano; línea: intervalo de confianza al 95 % entre agentes.`),
    cFinal,
    h('div', { class: 'table-wrap' }, h('table', {},
      h('caption', {}, 'Fichas por mano (positivo: gana la población)'),
      h('thead', {}, h('tr', {}, ...['Rival', 'Población (media)', 'IC 95 %', 'Agente más rico (exacto)'].map((t) => h('th', { scope: 'col' }, t)))),
      h('tbody', {}, ...fin.map((r) => h('tr', {}, h('th', { scope: 'row' }, RIVAL_ES[r.rival] || r.rival),
        h('td', { class: r.media > 0 ? 'ok' : 'ko' }, fmtSigned(r.media, 3)), h('td', {}, `[${fmtSigned(r.ic_inf, 3)}, ${fmtSigned(r.ic_sup, 3)}]`),
        h('td', {}, fmtSigned(r.exacta_agente_mas_rico, 3))))))),
    h('p', { class: 'note' }, 'La población explota a los rivales débiles (aleatorio, siempre iguala) pero pierde contra el heurístico y contra Nash: no ha aprendido a jugar de forma inexplotable.')));
  barChart(cFinal, { title: 'Ganancia por mano contra cada rival con IC al 95 %', digits: 3,
    items: fin.map((r, i) => ({ label: RIVAL_ES[r.rival] || r.rival, value: r.media, lo: r.ic_inf, hi: r.ic_sup, color: RIVAL_COLOR[i] })) });

  // ---------------------------------------------------------------- diferencias con Nash
  const dif = Object.fromEntries(ev.errores.diferencias.map(([c, hh, v]) => [`${c}|${hh}`, v]));
  const heat = h('div', { class: 'heat', role: 'table', 'aria-label': 'Diferencia de P(agresiva) entre la población y Nash por estado' },
    h('span', { role: 'columnheader' }), ...COLS.map(([, t, sub]) => h('span', { class: 'h', role: 'columnheader' }, t, h('br'), sub)));
  for (const c of ['J', 'Q', 'K']) {
    heat.append(h('strong', { role: 'rowheader', style: 'align-self:center;font-family:Georgia,serif' }, c));
    for (const [hh, t] of COLS) {
      const v = dif[`${c}|${hh}`];
      heat.append(h('span', { class: 'c', role: 'cell', style: `background:${diverging(v)}`, title: `${c} · ${t}: ${fmtSigned(v, 2)}` },
        `${fmtSigned(v, 2)}${Math.abs(v) >= 0.5 ? ' ●' : ''}`));
    }
  }
  const far = ev.errores.mas_alejados.map(([c, hh, v]) => `${c} · ${COLS.find((x) => x[0] === hh)[1].toLowerCase()} (${fmtSigned(v, 2)})`).join(', ');
  live.append(h('section', { class: 'card', 'aria-labelledby': 'ev-dif-title' },
    h('h2', { id: 'ev-dif-title' }, '¿En qué estados se aleja de Nash?'),
    h('p', { class: 'small muted' }, h('code', {}, 'errores.diferencias_con_nash'), ': probabilidad de la acción agresiva de la estrategia media de la población (ponderada por dinero) menos la de Nash. Rojo: más agresiva que Nash; azul: más pasiva. ● marca diferencias de 0,5 o más.'),
    heat,
    h('p', {}, `Los estados más alejados: ${far}. Con Q, la población apuesta y paga mucho más que Nash; con K tras pasar, apuesta mucho menos.`)));

  // ---------------------------------------------------------------- explotabilidad por asiento
  const cSeat = h('div');
  const [a0, a1] = ev.errores.explotabilidad_asiento;
  live.append(h('section', { class: 'card', 'aria-labelledby': 'ev-seat-title' },
    h('h2', { id: 'ev-seat-title' }, 'Explotabilidad según el asiento del explotador'),
    h('p', { class: 'small muted' }, h('code', {}, 'errores.explotabilidad_por_asiento_media'), ': lo que pierde de media cada agente de la población final frente a la mejor respuesta cuando esta juega primero (asiento 0) o segundo (asiento 1).'),
    cSeat,
    h('p', {}, a0 > a1
      ? `La población es más explotable cuando el explotador abre (${fmt(a0, 3)}) que cuando juega segundo (${fmt(a1, 3)}).`
      : `La población es más explotable cuando el explotador juega segundo (${fmt(a1, 3)}) que cuando abre (${fmt(a0, 3)}).`)));
  barChart(cSeat, { title: 'Explotabilidad por asiento del explotador', digits: 3, min: 0,
    items: [{ label: 'Explotador en asiento 0', value: a0, color: 'var(--c1)' }, { label: 'Explotador en asiento 1', value: a1, color: 'var(--c2)' }] });

  // ---------------------------------------------------------------- simulación detallada
  const cExp = h('div'), cSize = h('div'), cDiv = h('div'), cRiv = h('div');
  const f = sim.final;
  live.append(h('section', { class: 'card', 'aria-labelledby': 'ev-sim-title' },
    h('h2', { id: 'ev-sim-title' }, `Simulación detallada (semilla ${cfg.seed})`),
    h('p', { class: 'small muted' }, h('code', {}, 'evaluar.simular'), `: medidas cada 10 rondas. Al final: ${f.agentes} agentes, régimen «${f.regimen}», generación máxima ${f.generacion_max}, dinero ${fmtInt(f.dinero_inicial)} → ${fmtInt(f.dinero_final)} ${f.conservado ? '(conservado en todas las rondas)' : '(¡no conservado!)'}.`),
    h('div', { class: 'grid grid-2' },
      h('div', {}, h('h3', {}, 'Explotabilidad y distancia a Nash'), cExp),
      h('div', {}, h('h3', {}, 'Ganancia contra cada rival'), h('p', { class: 'small muted' }, 'Media de 15 agentes, 100 parejas de manos, con IC al 95 %.'), cRiv),
      h('div', {}, h('h3', {}, 'Tamaño de la población'), cSize),
      h('div', {}, h('h3', {}, 'Diversidad'), cDiv))));
  const pts = (ys) => sim.pasos.map((p, i) => [p, ys[i]]);
  lineChart(cExp, { title: 'Explotabilidad media y distancia a Nash por ronda', xLabel: 'ronda', yLabel: 'valor', yMin: 0, height: 240,
    series: [{ name: 'explotabilidad media (fichas/mano)', color: 'var(--c1)', dash: '', points: pts(sim.explotabilidad) },
      { name: 'distancia a Nash (variación total)', color: 'var(--c4)', dash: DASHES[2], points: pts(sim.distancia_nash) }],
    refs: [{ y: 0, label: 'Nash' }] });
  const riv = Object.entries(sim.vs_rivales);
  lineChart(cRiv, { title: 'Ganancia por mano contra cada rival durante la simulación', xLabel: 'ronda', yLabel: 'fichas/mano', height: 240,
    series: riv.map(([name, s], i) => ({ name: RIVAL_ES[name] || name, color: RIVAL_COLOR[i], dash: DASHES[i],
      points: s.pasos.map((p, k) => [p, s.media[k]]), band: s.pasos.map((p, k) => [p, s.lo[k], s.hi[k]]) })),
    refs: [{ y: 0, label: 'empate' }] });
  lineChart(cSize, { title: 'Agentes por ronda', xLabel: 'ronda', yLabel: 'agentes', yMin: 0, height: 200, digits: 0,
    series: [{ name: 'agentes', color: 'var(--c3)', dash: '', points: pts(sim.n) }] });
  lineChart(cDiv, { title: 'Diversidad por ronda', xLabel: 'ronda', yLabel: 'variación total', yMin: 0, height: 200,
    series: [{ name: 'diversidad', color: 'var(--c5)', dash: '', points: pts(sim.diversidad) }] });
}

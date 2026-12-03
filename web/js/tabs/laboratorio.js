// 3 · Laboratorio: la misma configuración con hasta 5 semillas (y, si se quiere, su control).
import { call } from '../py.js';
import { h, fmt, fmtInt, pyGate, errorBox } from '../ui.js';
import { lineChart, DASHES } from '../charts.js';
import { configForm, runPopulation, conservationCheck, END_ES } from '../popform.js';

const MAX_SEEDS = 5;
const COLORS = ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)'];

function parseSeeds(text) {
  const seeds = [...new Set((text.match(/\d+/g) || []).map(Number).filter((n) => n <= 1e9))];
  if (!seeds.length) throw new Error('escribe al menos una semilla (números separados por comas o espacios)');
  if (seeds.length > MAX_SEEDS) throw new Error(`como mucho ${MAX_SEEDS} semillas`);
  return seeds;
}
const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
const sd = (xs) => { if (xs.length < 2) return 0; const m = mean(xs); return Math.sqrt(xs.reduce((a, b) => a + (b - m) ** 2, 0) / (xs.length - 1)); };

export async function init(panel) {
  panel.append(h('div', { class: 'section-head' },
    h('h1', {}, '3 · Laboratorio'),
    h('p', {}, 'Una sola ejecución puede engañar: el azar de las cartas y de las mutaciones pesa mucho. Aquí puedes repetir la misma configuración con varias semillas y, si marcas la casilla, comparar cada una con su control sin selección.'),
    h('p', { class: 'small muted' }, 'Las ejecuciones son ligeras (solo métricas por ronda) y se hacen una detrás de otra en tu navegador.')));
  const live = h('div', { class: 'stack' });
  panel.append(live);

  const form = configForm('lab', { seed: false });
  const seedsInput = h('input', { type: 'text', id: 'lab-seeds', value: '1, 2, 3', inputmode: 'numeric', style: 'width:14em', 'aria-describedby': 'lab-seeds-hint' });
  const both = h('input', { type: 'checkbox', id: 'lab-both', checked: true });
  const runBtn = h('button', { class: 'btn primary', type: 'button', onclick: runAll }, 'Ejecutar todas');
  const cancelBtn = h('button', { class: 'btn', type: 'button', disabled: true, onclick: () => { cancelled = true; } }, 'Cancelar');
  const progBar = h('span');
  const prog = h('div', { class: 'progress', role: 'progressbar', 'aria-label': 'Progreso del laboratorio', 'aria-valuemin': 0, 'aria-valuemax': 100, hidden: true }, progBar);
  const status = h('p', { class: 'small muted', 'aria-live': 'polite' });
  const configCard = h('section', { class: 'card', 'aria-labelledby': 'lab-cfg-title' },
    h('h2', { id: 'lab-cfg-title' }, 'Configuración común'),
    form,
    h('div', { class: 'row' },
      h('div', { class: 'field' }, h('label', { for: 'lab-seeds' }, `Semillas (hasta ${MAX_SEEDS})`), seedsInput,
        h('span', { class: 'hint', id: 'lab-seeds-hint' }, 'Por ejemplo: 1, 2, 3, 4, 5')),
      h('label', { class: 'check', for: 'lab-both' }, both, ' Ejecutar también el control de cada semilla (con la casilla de control de arriba desmarcada)')),
    h('div', { class: 'btn-row' }, runBtn, cancelBtn), prog, status);

  const out = h('div', { 'aria-live': 'polite' });
  const resultsCard = h('section', { class: 'card', 'aria-labelledby': 'lab-res-title' },
    h('h2', { id: 'lab-res-title' }, 'Resultados'), out);

  let cancelled = false;

  async function runAll() {
    let params, seeds;
    try { params = form.read(); seeds = parseSeeds(seedsInput.value); } catch (e) { status.replaceChildren(errorBox(e)); return; }
    const jobs = [];
    for (const seed of seeds) {
      jobs.push({ seed, control: params.control });
      if (both.checked && !params.control) jobs.push({ seed, control: true });
    }
    cancelled = false; runBtn.disabled = true; cancelBtn.disabled = false; prog.hidden = false;
    const results = [];
    const t0 = performance.now();
    try {
      for (let j = 0; j < jobs.length; j++) {
        const job = jobs[j];
        const cfg = { ...params.config, seed: job.seed };
        const label = `semilla ${job.seed}${job.control ? ' (control)' : ''}`;
        const r = await runPopulation({ config: cfg, control: job.control, light: true, chunk: 50, isCancelled: () => cancelled,
          onProgress: (rr, total) => {
            const pct = Math.round((100 * (j + rr / total)) / jobs.length);
            progBar.style.width = `${pct}%`; prog.setAttribute('aria-valuenow', pct);
            status.textContent = `Ejecución ${j + 1} de ${jobs.length} (${label}): ronda ${rr} de ${total}…`;
          } });
        if (!r) { status.textContent = `Cancelado tras ${results.length} de ${jobs.length} ejecuciones.`; break; }
        call('run_drop', { run: r.run }).catch(() => {}); // libera memoria en el worker
        results.push({ ...job, ...r });
      }
      if (!cancelled) status.textContent = `${results.length} ejecuciones en ${fmt((performance.now() - t0) / 1000, 1)} s en tu navegador.`;
      if (results.length) render(results, params);
    } catch (e) {
      status.replaceChildren(errorBox(e));
    } finally {
      runBtn.disabled = false; cancelBtn.disabled = true; prog.hidden = true;
    }
  }

  function render(results, params) {
    const seeds = [...new Set(results.map((r) => r.seed))];
    const color = (seed) => COLORS[seeds.indexOf(seed) % COLORS.length];
    const series = (fn, filterX = false) => results.map((r) => ({
      name: `${r.seed}${r.control ? ' control' : ''}`, color: color(r.seed), dash: r.control ? DASHES[1] : '', width: r.control ? 1.6 : 2.2,
      points: r.frames.filter((f) => !filterX || f.x !== null).map((f) => [f.r, fn(f)]),
    }));
    const cExp = h('div'), cSize = h('div');
    const sel = results.filter((r) => !r.control), ctl = results.filter((r) => r.control);
    const finalX = (rs) => rs.map((r) => r.summary.exploitability).filter((x) => x !== null);
    const initX = (rs) => rs.map((r) => r.frames[0].x);
    const line = (name, rs) => {
      const a = initX(rs), b = finalX(rs);
      return rs.length ? h('li', {}, h('strong', {}, name), `: explotabilidad media ${fmt(mean(a), 3)} → ${fmt(mean(b), 3)} ± ${fmt(sd(b), 3)} (media ± desviación de ${rs.length} semilla${rs.length > 1 ? 's' : ''}).`) : null;
    };
    const allConserved = results.every((r) => r.summary.conserved && conservationCheck(r.frames, r.meta.initial_total).ok);
    out.replaceChildren(
      h('ul', {}, line('Con selección', sel), line('Control sin selección', ctl)),
      h('p', { class: 'conservation ' + (allConserved ? 'ok' : 'ko') }, h('span', { 'aria-hidden': 'true' }, allConserved ? '✓ ' : '✗ '),
        allConserved ? 'Dinero conservado en todas las rondas de todas las ejecuciones.' : 'Alguna ejecución no conserva el dinero.'),
      h('div', { class: 'grid grid-2' },
        h('div', {}, h('h3', {}, 'Explotabilidad media'), h('p', { class: 'small muted' }, 'Trazo continuo: con selección; discontinuo: control. Un color por semilla.'), cExp),
        h('div', {}, h('h3', {}, 'Tamaño de la población'), h('p', { class: 'small muted' }, `Tope: 150 agentes.`), cSize)),
      h('div', { class: 'table-wrap' }, h('table', {},
        h('caption', {}, 'Resumen por ejecución'),
        h('thead', {}, h('tr', {}, ...['Semilla', 'Tipo', 'Final', 'Rondas', 'Agentes al final', 'Nacimientos', 'Explotabilidad inicial', 'Explotabilidad final', 'Dinero', 'Tiempo'].map((t) => h('th', { scope: 'col' }, t)))),
        h('tbody', {}, ...results.map((r) => h('tr', {},
          h('th', { scope: 'row' }, h('span', { class: 'dot', style: `background:${color(r.seed)}`, 'aria-hidden': 'true' }), r.seed),
          h('td', {}, r.control ? 'control' : 'selección'),
          h('td', {}, END_ES[r.summary.end_reason] || r.summary.end_reason),
          h('td', {}, r.summary.rounds), h('td', {}, r.summary.final_size), h('td', {}, fmtInt(r.summary.total_births)),
          h('td', {}, fmt(r.frames[0].x, 3)), h('td', {}, fmt(r.summary.exploitability, 3)),
          h('td', {}, r.summary.conserved ? '✓ conservado' : '✗'),
          h('td', {}, `${fmt(r.ms / 1000, 2)} s`)))))),
      h('p', { class: 'note' }, 'Lo esperable, según la evaluación de la Parte 4: con selección la explotabilidad baja, sin selección no; y en ningún caso llega a 0 (Nash). Con pocas semillas y pocas rondas el ruido puede tapar la diferencia.'));
    lineChart(cExp, { title: 'Explotabilidad media por ronda y semilla', xLabel: 'ronda', yLabel: 'fichas/mano', yMin: 0, height: 240,
      series: series((f) => f.x, true), refs: [{ y: 0, label: 'Nash' }] });
    lineChart(cSize, { title: 'Agentes por ronda y semilla', xLabel: 'ronda', yLabel: 'agentes', yMin: 0, height: 240, digits: 0,
      series: series((f) => f.n) });
  }

  live.append(configCard, resultsCard);
  [configCard, resultsCard].forEach((c) => { c.dataset.py = 'off'; c.classList.add('needs-py'); });
  pyGate(live, () => { [configCard, resultsCard].forEach((c) => { c.dataset.py = 'on'; }); }, 'Esta pestaña');
}

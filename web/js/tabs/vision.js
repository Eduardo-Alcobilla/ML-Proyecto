// Visión general: la pregunta, las cuatro partes, el resultado y cómo ejecutarlo.
import { h, fmt, loadData } from '../ui.js';

const PART_INFO = {
  1: { tab: 'entorno', what: 'Kuhn poker (3 cartas, apuesta fija), cuatro rivales de referencia y manos emparejadas para reducir la varianza.' },
  2: { tab: 'agente', what: 'Un agente con dinero, una estrategia tabular de 12 probabilidades y un linaje. Muta y se divide en dos hijos.' },
  3: { tab: 'poblacion', what: 'Una población que juega, se divide al acumular dinero y muere al arruinarse. Reproducible con semillas y checkpoints.' },
  4: { tab: 'evaluacion', what: 'Evaluación con semillas nuevas, control sin selección, explotabilidad exacta y análisis de errores.' },
};

export async function init(panel) {
  const result = h('p', { class: 'callout' }, 'Cargando el resultado…');
  const parts = h('div', { class: 'grid grid-4 parts' });
  panel.append(
    h('div', { class: 'section-head' },
      h('h1', {}, '¿Puede la selección natural aprender a jugar al póker?'),
      h('p', { class: 'lead' },
        'Una población de agentes juega al Kuhn poker. Ganar da dinero; con dinero suficiente un agente se divide en dos hijos con la estrategia ligeramente mutada, y sin dinero muere. Nadie le dice a ningún agente cómo jugar. La pregunta es si, solo con eso, la población se acerca al ',
        h('strong', {}, 'equilibrio de Nash'), ' (la forma de jugar que no se puede explotar).')),
    result,
    h('h2', { style: 'margin-top:24px' }, 'Las cuatro partes'),
    parts,
    h('div', { class: 'grid grid-2', style: 'margin-top:16px' },
      h('div', { class: 'card' },
        h('h2', {}, 'Cómo se calcula lo que ves'),
        h('p', {}, 'Las pestañas 1, 2 y 3 ejecutan el ', h('strong', {}, 'código Python real'),
          ' del repositorio dentro de tu navegador, con ', h('a', { href: 'https://pyodide.org/', rel: 'noopener' }, 'Pyodide'),
          ' en un proceso aparte para no bloquear la página. No hay una copia en JavaScript.'),
        h('p', {}, 'Lo pesado (5 semillas de 400 rondas, la evaluación final) se precalcula con el mismo código y se guarda en ',
          h('code', {}, 'web/data/'), '. La pestaña 4 lo muestra.'),
        h('p', { class: 'note' }, 'La explotabilidad es lo que gana por mano un rival que conoce tu estrategia y juega la mejor respuesta. Vale 0 en el equilibrio de Nash y es la medida principal del proyecto.')),
      h('div', { class: 'card' },
        h('h2', {}, 'Ejecutarlo en tu ordenador'),
        h('pre', {}, h('code', {}, [
          'git clone -b parte4-evaluacion-v2 \\',
          '  https://github.com/Eduardo-Alcobilla/ML-Proyecto.git',
          'cd ML-Proyecto',
          'python -m pip install -r requirements.txt -r requirements-optional.txt',
          'python demo_population.py     # una población evolucionando',
          'python evaluar.py             # resultados de la Parte 4',
          'python -m pytest -q'].join('\n'))),
        h('p', { class: 'small muted' }, 'Esta web está en la rama ', h('code', {}, 'demo-web'), '.'))),
  );

  try {
    const p = await loadData('proyecto.json');
    for (const part of p.partes) {
      const info = PART_INFO[part.numero] || {};
      parts.append(h('article', { class: 'card part-card' },
        h('h3', {}, h('span', { class: 'num' }, part.numero), part.nombre),
        h('p', { class: 'small' }, info.what || ''),
        h('p', { class: 'small muted' }, 'Autor: ', h('strong', {}, part.autor), h('br'), 'Rama: ', h('code', {}, part.rama)),
        info.tab ? h('a', { href: `#${info.tab}` }, 'Abrir la pestaña →') : null));
    }
  } catch (e) {
    parts.append(h('p', { class: 'muted' }, 'No se pudo leer data/proyecto.json.'));
  }

  try {
    const ev = await loadData('evaluacion.json');
    const sel = ev.control.condiciones.seleccion, ctl = ev.control.condiciones.control;
    result.replaceChildren(
      h('strong', {}, 'Resultado: '),
      `con selección por dinero, la explotabilidad media baja de ${fmt(sel.inicial, 2)} a ${fmt(sel.final_media, 2)} ± ${fmt(sel.final_desv, 2)} fichas por mano; `,
      `sin selección (control con el dinero barajado) no mejora: ${fmt(ctl.final_media, 2)} ± ${fmt(ctl.final_desv, 2)}. `,
      h('strong', {}, 'Pero la población no llega al equilibrio de Nash'), ' (explotabilidad 0). ',
      `Media y desviación de ${sel.semillas} semillas, ${ev.control.config.n_rounds} rondas. `,
      h('a', { href: '#evaluacion' }, 'Ver la evaluación →'));
  } catch (e) {
    result.textContent = 'Los resultados están en la pestaña Evaluación.';
  }
}

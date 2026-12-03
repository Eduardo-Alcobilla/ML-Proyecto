// Web Worker de módulo: carga Pyodide y el código Python real del proyecto (web/py/) y
// ejecuta comandos de web/py/adapter.py sin bloquear la interfaz.
//
// Mensajes de entrada:  {type: 'init'} | {type: 'call', id, command, args}
// Mensajes de salida:   {type: 'progress', step, total, text}
//                       {type: 'ready', info} | {type: 'init-error', error}
//                       {type: 'result', id, ok, result | error}
import { PYODIDE_BASE } from './config.js';

let pyodide = null;
let dispatch = null;
let loading = null;

const progress = (step, total, text) => postMessage({ type: 'progress', step, total, text });

async function init() {
  const TOTAL = 4;
  progress(0, TOTAL, 'Descargando Pyodide (≈ 5 MB comprimido, solo la primera vez)…');
  const { loadPyodide } = await import(PYODIDE_BASE + 'pyodide.mjs');
  progress(1, TOTAL, 'Iniciando Python en el navegador…');
  pyodide = await loadPyodide({ indexURL: PYODIDE_BASE });
  progress(2, TOTAL, 'Descargando el código del proyecto…');
  const base = new URL('../py/', import.meta.url);
  const manifest = await (await fetch(new URL('manifest.json', base), { cache: 'no-cache' })).json();
  const dir = '/home/pyodide/evopoker';
  pyodide.FS.mkdirTree(dir);
  for (const f of manifest.files) {
    const resp = await fetch(new URL(f.name, base), { cache: 'no-cache' });
    if (!resp.ok) throw new Error(`No se pudo descargar ${f.name} (${resp.status})`);
    pyodide.FS.writeFile(`${dir}/${f.name}`, new Uint8Array(await resp.arrayBuffer()));
  }
  progress(3, TOTAL, 'Importando los módulos…');
  pyodide.runPython(`import sys\nsys.path.insert(0, '${dir}')\nimport adapter`);
  dispatch = pyodide.pyimport('adapter').dispatch;
  const version = pyodide.runPython('import sys; sys.version.split()[0]');
  progress(4, TOTAL, 'Listo');
  return { python: version, modules: manifest.modules };
}

self.onmessage = async (ev) => {
  const msg = ev.data;
  if (msg.type === 'init') {
    try {
      loading = loading || init();
      postMessage({ type: 'ready', info: await loading });
    } catch (e) {
      loading = null;
      postMessage({ type: 'init-error', error: String(e && e.message || e) });
    }
    return;
  }
  if (msg.type === 'call') {
    try {
      if (!dispatch) throw new Error('Python no está cargado');
      const t0 = performance.now();
      const out = JSON.parse(dispatch(msg.command, JSON.stringify(msg.args || {})));
      postMessage({ type: 'result', id: msg.id, ms: performance.now() - t0, ...out });
    } catch (e) {
      postMessage({ type: 'result', id: msg.id, ok: false, error: String(e && e.message || e) });
    }
  }
};

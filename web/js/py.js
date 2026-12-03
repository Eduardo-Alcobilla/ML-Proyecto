// Cliente del worker de Python. Pyodide se carga la primera vez que algo lo necesita.
const listeners = new Set();
let worker = null;
let ready = null;
let nextId = 1;
const pending = new Map();
export const state = { status: 'idle', step: 0, total: 4, text: '', info: null, error: null };

function emit() { for (const fn of listeners) fn({ ...state }); }
export function onStatus(fn) { listeners.add(fn); fn({ ...state }); return () => listeners.delete(fn); }

function startWorker() {
  worker = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' });
  worker.onmessage = (ev) => {
    const m = ev.data;
    if (m.type === 'progress') {
      Object.assign(state, { status: 'loading', step: m.step, total: m.total, text: m.text });
      emit();
    } else if (m.type === 'result') {
      const p = pending.get(m.id);
      pending.delete(m.id);
      if (!p) return;
      if (m.ok) p.resolve(m.result); else p.reject(new Error(m.error));
    }
  };
  worker.onerror = (e) => {
    Object.assign(state, { status: 'error', error: e.message || 'Error en el worker' });
    emit();
  };
}

/** Carga Pyodide (una sola vez). Devuelve una promesa que se resuelve con la info de Python. */
export function ensurePython() {
  if (ready) return ready;
  if (!worker) startWorker();
  Object.assign(state, { status: 'loading', step: 0, text: 'Preparando…', error: null });
  emit();
  ready = new Promise((resolve, reject) => {
    const onMsg = (ev) => {
      const m = ev.data;
      if (m.type === 'ready') {
        worker.removeEventListener('message', onMsg);
        Object.assign(state, { status: 'ready', info: m.info, text: 'Python listo' });
        emit();
        resolve(m.info);
      } else if (m.type === 'init-error') {
        worker.removeEventListener('message', onMsg);
        worker.terminate();
        worker = null;
        ready = null;
        Object.assign(state, { status: 'error', error: m.error });
        emit();
        reject(new Error(m.error));
      }
    };
    worker.addEventListener('message', onMsg);
    worker.postMessage({ type: 'init' });
  });
  return ready;
}

/** Llama a un comando de adapter.dispatch en el worker. */
export async function call(command, args = {}) {
  await ensurePython();
  const id = nextId++;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    worker.postMessage({ type: 'call', id, command, args });
  });
}

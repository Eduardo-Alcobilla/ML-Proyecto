// Arranque: pestañas (con teclado y enlace por #hash), tema y estado de Python.
import { onStatus } from './py.js';
import { errorBox } from './ui.js';

const TABS = ['vision', 'entorno', 'agente', 'poblacion', 'laboratorio', 'evaluacion'];
const loaded = new Map();
const tabEls = TABS.map((t) => document.getElementById(`tab-${t}`));

// ---------------------------------------------------------------- tema
const root = document.documentElement;
const themeBtn = document.getElementById('theme-toggle');
const systemDark = matchMedia('(prefers-color-scheme: dark)');
const isDark = () => root.dataset.theme ? root.dataset.theme === 'dark' : systemDark.matches;
function syncThemeButton() {
  themeBtn.setAttribute('aria-label', isDark() ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro');
  themeBtn.title = themeBtn.getAttribute('aria-label');
}
themeBtn.addEventListener('click', () => {
  root.dataset.theme = isDark() ? 'light' : 'dark';
  try { localStorage.setItem('evopoker-tema', root.dataset.theme); } catch (e) { /* sin almacenamiento */ }
  syncThemeButton();
  window.dispatchEvent(new CustomEvent('themechange'));
});
systemDark.addEventListener('change', () => { syncThemeButton(); window.dispatchEvent(new CustomEvent('themechange')); });
syncThemeButton();

// ---------------------------------------------------------------- estado de Python
const chip = document.getElementById('py-chip');
onStatus((st) => {
  chip.dataset.state = st.status;
  chip.textContent = {
    idle: 'Python: sin cargar',
    loading: `Python: cargando ${st.step}/${st.total}`,
    ready: `Python ${st.info ? st.info.python : ''} listo`,
    error: 'Python: error de carga',
  }[st.status];
});

// ---------------------------------------------------------------- pestañas
async function activate(name, { focus = false, push = true } = {}) {
  if (!TABS.includes(name)) name = 'vision';
  TABS.forEach((t, i) => {
    const on = t === name;
    tabEls[i].setAttribute('aria-selected', String(on));
    tabEls[i].tabIndex = on ? 0 : -1;
    document.getElementById(`panel-${t}`).hidden = !on;
  });
  if (focus) tabEls[TABS.indexOf(name)].focus();
  if (push && location.hash !== `#${name}`) history.replaceState(null, '', `#${name}`);
  const panel = document.getElementById(`panel-${name}`);
  if (!loaded.has(name)) {
    loaded.set(name, import(`./tabs/${name}.js`)
      .then((m) => m.init(panel))
      .catch((e) => { console.error(e); panel.append(errorBox(e)); }));
  }
  panel.dispatchEvent(new CustomEvent('shown'));
}

tabEls.forEach((el, i) => {
  el.addEventListener('click', () => activate(TABS[i]));
  el.addEventListener('keydown', (e) => {
    const k = { ArrowRight: 1, ArrowLeft: -1, Home: -Infinity, End: Infinity }[e.key];
    if (k === undefined) return;
    e.preventDefault();
    let j = k === -Infinity ? 0 : k === Infinity ? TABS.length - 1 : (i + k + TABS.length) % TABS.length;
    activate(TABS[j], { focus: true });
  });
});
window.addEventListener('hashchange', () => activate(location.hash.slice(1), { push: false }));
document.addEventListener('click', (e) => {  // enlaces internos a pestañas: <a href="#poblacion">
  const a = e.target.closest('a[href^="#"]');
  if (a && TABS.includes(a.getAttribute('href').slice(1))) {
    e.preventDefault();
    activate(a.getAttribute('href').slice(1));
    window.scrollTo({ top: 0 });
  }
});
activate(location.hash.slice(1) || 'vision', { push: false });

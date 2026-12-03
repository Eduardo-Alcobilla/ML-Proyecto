"""Puente entre la demo web y el código real del proyecto.

Se ejecuta en el navegador (Pyodide, dentro de un Web Worker) junto a las copias exactas de
environment, baselines, agent, config, population, metrics y control que genera
tools/build_web.py. También se importa desde los tests con CPython, lo que permite comprobar
que la web calcula lo mismo que la línea de comandos.

Este módulo no reimplementa nada: solo traduce entre JSON y las clases del proyecto. En
particular, `WebRun` envuelve una `Population` (o `PoblacionControl`) y llama a `step()` tal
cual. Para saber con quién jugó cada agente, envuelve el método `pairings()` de esa instancia,
que devuelve exactamente lo mismo que el original.

Entrada única para JavaScript: `dispatch(comando, json_args) -> json`.
"""
from __future__ import annotations

import hashlib
import json
import random

import agent as agent_module
import metrics
from agent import HISTORIES, Agent, StateSpace, Strategy
from baselines import CallingStation, HeuristicAgent, RandomAgent, nash_equilibrium
from config import Config
from control import PoblacionControl
from environment import CARDS, KuhnPoker, paired_match
from population import Population, strategy_from_json, strategy_to_json

STATES = [(c, h) for c in CARDS for h in HISTORIES]  # orden fijo: J'', J'p', ..., K'pb'
AGGRESSIVE = metrics.AGGRESSIVE

# Límites de la web. El navegador es más lento que CPython y una ejecución debe acabar en
# pocos segundos; además, max_population acota el coste de cada ronda.
LIMITS = {
    'n_agents': (2, 80),
    'n_rounds': (1, 400),
    'hands_per_review': (2, 100),
    'divide_threshold': (6, 200),
    'sigma': (0.0, 0.5),
    'seed': (0, 10**9),
}
WEB_MAX_POPULATION = 150
# Campos que la web puede cambiar; el resto sale de esta base.
WEB_FIELDS = ('n_agents', 'initial_strategy', 'initial_mix', 'divide_threshold', 'sigma',
              'hands_per_review', 'n_rounds', 'seed', 'dead_money_policy')
WEB_BASE = dict(name='web', n_agents=24, n_rounds=200, initial_money=20, divide_threshold=40,
                hands_per_review=20, population_policy='capped', max_population=WEB_MAX_POPULATION,
                cap_policy='poorest', eval_every=0, eval_pairs=100, checkpoint_every=0)
EXPLOIT_EVERY = 10
PARITY_REL_TOL = 1e-9
PARITY_CONFIG = dict(n_agents=24, n_rounds=60, seed=7, initial_strategy='mezcla',
                     initial_mix={'aleatoria': 0.5, 'heuristico': 0.25, 'nash': 0.25})

RIVALS = {
    'aleatorio': ('Aleatorio', RandomAgent),
    'siempre_iguala': ('Siempre iguala', CallingStation),
    'heuristico': ('Heurístico', HeuristicAgent),
    'nash': ('Nash', None),
}


# ------------------------------------------------------------------ utilidades
def _strategy(kind, seed=0):
    space = StateSpace('fine')
    if kind == 'uniforme':
        return Strategy.uniform(space)
    if kind == 'aleatoria':
        return Strategy.random(space, random.Random(seed))
    if kind == 'nash':
        return Strategy.from_nash()
    if kind in RIVALS and RIVALS[kind][1] is not None:
        return Strategy.from_baseline(RIVALS[kind][1](), space)
    raise ValueError(f'estrategia desconocida: {kind!r}')


def _aggressive_vector(strategy):
    """P(acción agresiva) en los 12 estados, en el orden de STATES."""
    return [strategy.probs[s][AGGRESSIVE[s[1]]] for s in STATES]


def _from_vector(vec):
    """Strategy a partir de 12 probabilidades de la acción agresiva."""
    if len(vec) != len(STATES):
        raise ValueError('hacen falta 12 probabilidades')
    probs = {}
    for (c, h), p in zip(STATES, vec):
        p = float(p)
        if not 0 <= p <= 1:
            raise ValueError(f'probabilidad fuera de [0, 1] en {c}/{h!r}: {p}')
        passive, aggressive = ('check', 'bet') if h in ('', 'p') else ('fold', 'call')
        probs[(c, h)] = {passive: 1 - p, aggressive: p}
    return Strategy(StateSpace('fine'), probs)


def _strategy_payload(strategy):
    nash = metrics.nash_distance(strategy)
    return {'vector': _aggressive_vector(strategy),
            'exploitability': metrics.exploitability(strategy),
            'nash_distance': nash}


def history_digest(history):
    """sha256 del historial completo, con los floats bit a bit."""
    data = json.dumps(history, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    return hashlib.sha256(data.encode()).hexdigest()


def discrete_digest(history):
    """sha256 de la parte discreta del historial (tamaños, nacimientos, muertes, dinero entero,
    etiquetas, descansos...): los floats se sustituyen por un marcador.

    Los floats pueden variar en la última cifra entre versiones de Python (desde 3.12, `sum()`
    de floats usa suma compensada y `Strategy.distance` la usa) o entre plataformas. Esa
    diferencia no cambia ninguna decisión de la simulación, pero sí el digest bit a bit, así
    que la paridad se comprueba en dos niveles: discreto exacto y floats con tolerancia."""
    def strip(v):
        return 'float' if isinstance(v, float) else v
    data = json.dumps([{k: strip(v) for k, v in r.items()} for r in history], sort_keys=True,
                      separators=(',', ':'), ensure_ascii=True)
    return hashlib.sha256(data.encode()).hexdigest()


def compare_histories(a, b, rel_tol=PARITY_REL_TOL):
    """Compara dos historiales: discreto exacto y floats con tolerancia relativa."""
    max_rel, discrete_equal = 0.0, len(a) == len(b)
    for ra, rb in zip(a, b):
        if ra.keys() != rb.keys():
            discrete_equal = False
            continue
        for k in ra:
            x, y = ra[k], rb[k]
            if isinstance(x, float) and isinstance(y, float):
                max_rel = max(max_rel, abs(x - y) / max(abs(x), abs(y), 1e-300))
            elif x != y or type(x) is not type(y):
                discrete_equal = False
    return {'discrete_equal': discrete_equal, 'max_rel_float_diff': max_rel,
            'ok': discrete_equal and max_rel <= rel_tol}


def make_config(params=None):
    """Config de la web: WEB_BASE + los campos permitidos, comprobando los límites."""
    params = dict(params or {})
    unknown = set(params) - set(WEB_FIELDS)
    if unknown:
        raise ValueError(f'campos no permitidos en la web: {sorted(unknown)}')
    for k, (lo, hi) in LIMITS.items():
        if k in params and not lo <= params[k] <= hi:
            raise ValueError(f'{k} debe estar entre {lo} y {hi} en la web')
    if params.get('n_agents', WEB_BASE['n_agents']) > WEB_MAX_POPULATION:
        raise ValueError(f'como mucho {WEB_MAX_POPULATION} agentes')
    return Config(**{**WEB_BASE, **params})


# ------------------------------------------------------------------ simulación
class WebRun:
    """Ejecuta una Population ronda a ronda y exporta fotogramas compactos.

    Fotograma (una ronda): r ronda, n tamaño, tm dinero de los vivos + banco, bank banco,
    div diversidad, x explotabilidad media de los agentes (cada EXPLOIT_EVERY rondas; si no,
    None), lab vivos por origen (índice de `labels`), end motivo de fin.
    Si no es ligero, además: a [[id, dinero], ...], p parejas [[id, id], ...], rest id que
    descansa, b nacidos [[id, padre, generación, origen], ...], d muertos (incluye eliminados
    por el tope), v ids que se dividieron.
    """

    def __init__(self, params, control=False, light=False, exploit_every=EXPLOIT_EVERY):
        self.config = make_config(params)
        self.control = bool(control)
        self.light = bool(light)
        self.exploit_every = exploit_every
        self.pop = (PoblacionControl if self.control else Population)(self.config)
        self.labels = sorted({a.label for a in self.pop.agents})
        self._label_idx = {l: i for i, l in enumerate(self.labels)}
        self._exploit_cache = {}
        self._last_pairs = ([], None)
        original = self.pop.pairings

        def recording_pairings():
            pairs, resting = original()
            self._last_pairs = (pairs, resting)
            return pairs, resting

        self.pop.pairings = recording_pairings  # mismo resultado; solo se anota
        self.first_frame = self._frame(set(), initial=True)

    # -- métricas
    def mean_exploitability(self):
        agents = self.pop.agents
        if not agents:
            return None
        for a in agents:
            if a.id not in self._exploit_cache:  # la estrategia de un agente no cambia nunca
                self._exploit_cache[a.id] = metrics.exploitability(a.strategy)
        return sum(self._exploit_cache[a.id] for a in agents) / len(agents)

    def _frame(self, before, initial=False):
        pop, row = self.pop, self.pop.history[-1]
        sample = initial or pop.finished or pop.round % self.exploit_every == 0
        counts = [0] * len(self.labels)
        for a in pop.agents:
            counts[self._label_idx[a.label]] += 1
        f = {'r': pop.round, 'n': len(pop.agents), 'tm': pop.total_money(), 'bank': pop.bank,
             'div': row['diversity'], 'x': self.mean_exploitability() if sample else None,
             'lab': counts, 'end': pop.end_reason}
        if not self.light:
            alive = {a.id for a in pop.agents}
            born = [a for a in pop.agents if a.id not in before]
            parents = {a.parent_id for a in born if a.parent_id is not None}
            pairs, resting = ([], None) if initial else self._last_pairs
            f.update({
                'a': [[a.id, a.money] for a in pop.agents],
                'p': [[x.id, y.id] for x, y in pairs],
                'rest': resting.id if resting is not None else None,
                'b': [[a.id, a.parent_id, a.generation, self._label_idx[a.label]] for a in born],
                'd': sorted(before - alive - parents),
                'v': sorted(parents),
            })
        return f

    # -- avance
    def advance(self, n):
        frames = []
        for _ in range(n):
            if self.pop.finished:
                break
            before = {a.id for a in self.pop.agents}
            self.pop.step()
            frames.append(self._frame(before))
        return frames

    def summary(self):
        pop = self.pop
        hist = pop.history
        regime, _ = pop.regime()
        return {'end_reason': pop.end_reason, 'regime': regime, 'rounds': pop.round,
                'final_size': len(pop.agents), 'initial_total': pop.initial_total,
                'final_total': pop.total_money(), 'bank': pop.bank,
                'conserved': all(r['total_money'] == pop.initial_total for r in hist),
                'total_births': sum(r['births'] for r in hist),
                'total_deaths': sum(r['deaths'] for r in hist),
                'total_culled': sum(r['culled'] for r in hist),
                'max_generation': max((a.generation for a in pop.agents), default=None),
                'exploitability': self.mean_exploitability(),
                'history_digest': history_digest(hist)}

    def agent_info(self, agent_id):
        for a in self.pop.agents:
            if a.id == agent_id:
                return {'id': a.id, 'money': a.money, 'label': a.label,
                        'generation': a.generation, 'lineage': list(a.lineage),
                        'parent_id': a.parent_id, 'born': self.pop.birth_round[a.id],
                        **_strategy_payload(a.strategy)}
        return None

    def meta(self):
        return {'labels': self.labels, 'config': self.config.to_dict(), 'control': self.control,
                'initial_total': self.pop.initial_total, 'exploit_every': self.exploit_every}


def run_to_end(params, control=False):
    """Ejecución completa con WebRun (usado por los tests y la comprobación de paridad)."""
    run = WebRun(params, control=control, light=True)
    while not run.pop.finished:
        run.advance(50)
    return run


def parity():
    """Ejecuta la configuración fija PARITY_CONFIG (con y sin selección) y devuelve sus
    historiales y digests. tools/generar_datos_web.py lo guarda en web/data/paridad.json con
    CPython; la web lo repite en Pyodide y compara con `parity_check`."""
    out = {}
    for name, control in (('seleccion', False), ('control', True)):
        run = run_to_end(PARITY_CONFIG, control=control)
        s = run.summary()
        out[name] = {'discrete_digest': discrete_digest(run.pop.history),
                     'history_digest': s['history_digest'], 'rounds': s['rounds'],
                     'final_size': s['final_size'], 'exploitability': s['exploitability'],
                     'history': run.pop.history}
    return {'config': PARITY_CONFIG, 'rel_tol': PARITY_REL_TOL, 'results': out}


def parity_check(stored):
    """Repite la paridad aquí y la compara con la guardada (calculada con CPython).
    `stored` puede ser el texto de paridad.json: así no pasa por JavaScript, que convertiría
    20.0 en 20 y cambiaría el tipo."""
    if isinstance(stored, str):
        stored = json.loads(stored)
    if stored.get('config') != PARITY_CONFIG:
        raise ValueError('paridad.json se generó con otra configuración')
    here = parity()['results']
    out = {}
    for name, ref in stored['results'].items():
        cmp = compare_histories(here[name]['history'], ref['history'])
        out[name] = {**cmp, 'discrete_digest': here[name]['discrete_digest'],
                     'discrete_digest_ok': here[name]['discrete_digest'] == ref['discrete_digest'],
                     'bitwise_equal': here[name]['history_digest'] == ref['history_digest']}
    return {'results': out, 'ok': all(r['ok'] and r['discrete_digest_ok'] for r in out.values())}


# ------------------------------------------------------------------ una mano contra Nash
class HandVsNash:
    """Una mano de Kuhn: el usuario en un asiento y nash_equilibrium() en el otro."""

    def __init__(self, seed, seat):
        if seat not in (0, 1):
            raise ValueError('asiento 0 o 1')
        self.rng = random.Random(seed)
        self.seat = seat
        self.rival = nash_equilibrium()[1 - seat]  # la política del asiento que ocupa
        self.game = KuhnPoker.deal(self.rng)
        self.log = []
        self._advance_rival()

    def _advance_rival(self):
        g = self.game
        while not g.terminal and g.current_player != self.seat:
            obs = g.observe(g.current_player)
            action = self.rival.act(obs, self.rng)
            self.log.append(['Nash', action])
            g.step(action)

    def act(self, action):
        g = self.game
        if g.terminal or g.current_player != self.seat:
            raise ValueError('no es tu turno')
        g.step(action)  # el entorno rechaza las acciones ilegales
        self.log.append(['Tú', action])
        self._advance_rival()
        return self.state()

    def state(self):
        g = self.game
        done = g.terminal
        return {'seat': self.seat, 'card': g.cards[self.seat], 'history': g.history,
                'pot': g.pot, 'contributions': list(g.contributions),
                'legal': list(g.legal_actions()) if not done else [],
                'log': self.log, 'done': done,
                'rival_card': g.cards[1 - self.seat] if done else None,
                'payoff': g.payoff()[self.seat] if done else None}


# ------------------------------------------------------------------ agente
class _ids_from:
    """Usa el contador global de ids de agent.py desde `start` y luego lo deja como estaba."""

    def __init__(self, start):
        self.start = start

    def __enter__(self):
        self.outside = next(agent_module._id_counter)
        agent_module.reset_ids(self.start)
        return self

    def __exit__(self, *exc):
        self.next_id = next(agent_module._id_counter)
        agent_module.reset_ids(self.outside)


def divide(agent, sigma, seed, rate=1.0, min_prob=0.0, split=0.5):
    """Divide un agente descrito en JSON con Agent.divide. Los ids siguen a `next_id`."""
    strategy = _from_vector(agent['vector'])
    parent = Agent(strategy, money=agent['money'], id=agent['id'],
                   parent_id=agent.get('parent_id'), generation=agent.get('generation', 0),
                   lineage=tuple(agent.get('lineage', ())), label=agent.get('label', ''))
    with _ids_from(agent['next_id']) as ids:
        children = parent.divide(random.Random(seed), sigma=sigma, rate=rate,
                                 min_prob=min_prob, split=split)
    next_id = ids.next_id
    out = []
    for ch in children:
        out.append({'id': ch.id, 'money': ch.money, 'parent_id': ch.parent_id,
                    'generation': ch.generation, 'lineage': list(ch.lineage), 'label': ch.label,
                    'distance_to_parent': strategy.distance(ch.strategy),
                    **_strategy_payload(ch.strategy)})
    return {'parent': {'alive': parent.alive, 'money': parent.money}, 'children': out,
            'distance_between_children': children[0].strategy.distance(children[1].strategy),
            'next_id': next_id}


def drift(vector, n, sigma, seed):
    """n divisiones seguidas sin selección (siempre se sigue al primer hijo), como demo.py."""
    rng = random.Random(seed)
    origin = _from_vector(vector)
    current = Agent(origin, money=1, id=1)
    dist, expl = [0.0], [metrics.exploitability(origin)]
    with _ids_from(2):
        for _ in range(n):
            current = current.divide(rng, sigma=sigma)[0]
            dist.append(origin.distance(current.strategy))
            expl.append(metrics.exploitability(current.strategy))
    return {'distance': dist, 'exploitability': expl, 'final': _strategy_payload(current.strategy),
            'generation': current.generation}


# ------------------------------------------------------------------ rivales
def rival_strategy(key):
    return Strategy.from_nash() if key == 'nash' else _strategy(key)


def rivals():
    return [{'key': k, 'name': name, **_strategy_payload(rival_strategy(k))}
            for k, (name, _) in RIVALS.items()]


def rival_player(key):
    return metrics.StrategyPlayer(Strategy.from_nash()) if key == 'nash' else RIVALS[key][1]()


def duel(a, b, n_pairs, seed):
    if not 1 <= n_pairs <= 20000:
        raise ValueError('entre 1 y 20000 parejas de manos')
    return paired_match(rival_player(a), rival_player(b), n_pairs=n_pairs, seed=seed)


# ------------------------------------------------------------------ despacho
_RUNS = {}
_HAND = {}
_NEXT_RUN = [1]
MAX_RUNS = 8


def _run_start(args):
    while len(_RUNS) >= MAX_RUNS:  # descarta la más antigua
        _RUNS.pop(min(_RUNS))
    run = WebRun(args.get('config'), control=args.get('control', False),
                 light=args.get('light', False))
    rid = _NEXT_RUN[0]
    _NEXT_RUN[0] += 1
    _RUNS[rid] = run
    return {'run': rid, 'meta': run.meta(), 'frame': run.first_frame}


def _run_advance(args):
    run = _RUNS[args['run']]
    frames = run.advance(int(args.get('n', 20)))
    done = run.pop.finished
    return {'frames': frames, 'done': done, 'summary': run.summary() if done else None}


def _hand_new(args):
    _HAND['h'] = HandVsNash(int(args.get('seed', 0)), int(args.get('seat', 0)))
    return _HAND['h'].state()


COMMANDS = {
    'ping': lambda a: {'ok': True},
    'limits': lambda a: {'limits': LIMITS, 'max_population': WEB_MAX_POPULATION,
                         'base': WEB_BASE, 'exploit_every': EXPLOIT_EVERY,
                         'states': [[c, h] for c, h in STATES]},
    'rivals': lambda a: rivals(),
    'duel': lambda a: duel(a['a'], a['b'], int(a['n_pairs']), int(a['seed'])),
    'hand_new': _hand_new,
    'hand_act': lambda a: _HAND['h'].act(a['action']),
    'strategy': lambda a: _strategy_payload(_strategy(a['kind'], int(a.get('seed', 0)))),
    'strategy_info': lambda a: _strategy_payload(_from_vector(a['vector'])),
    'divide': lambda a: divide(a['agent'], float(a['sigma']), int(a['seed'])),
    'drift': lambda a: drift(a['vector'], int(a['n']), float(a['sigma']), int(a['seed'])),
    'run_start': _run_start,
    'run_advance': _run_advance,
    'run_agent': lambda a: _RUNS[a['run']].agent_info(int(a['id'])),
    'run_drop': lambda a: {'dropped': _RUNS.pop(a['run'], None) is not None},
    'parity_check': lambda a: parity_check(a['stored_text']),
}


def dispatch(command, json_args='{}'):
    """Ejecuta un comando y devuelve JSON: {"ok": true, "result": ...} o {"ok": false, "error": ...}."""
    try:
        if command not in COMMANDS:
            raise ValueError(f'comando desconocido: {command}')
        result = COMMANDS[command](json.loads(json_args or '{}'))
        return json.dumps({'ok': True, 'result': result}, ensure_ascii=False, allow_nan=False)
    except Exception as e:  # el error vuelve a la interfaz como texto, no rompe el worker
        return json.dumps({'ok': False, 'error': f'{type(e).__name__}: {e}'}, ensure_ascii=False)

"""Métricas de la población: dinámica, diversidad, evaluación y régimen (Parte 3).

Sin dependencias externas. Nada de aquí consume los flujos aleatorios de la dinámica:
la evaluación usa semillas propias derivadas de (semilla maestra, ronda), de modo que
evaluar con más o menos frecuencia no cambia la evolución.
"""
from __future__ import annotations

import itertools
import json
import math
import random
from collections import Counter

from agent import HISTORIES, Strategy
from baselines import CallingStation, HeuristicAgent, RandomAgent
from environment import CARDS, TERMINAL, KuhnPoker, paired_match

# Acción agresiva (bet o call) en cada historial y asiento que decide.
AGGRESSIVE = {'': 'bet', 'p': 'bet', 'b': 'call', 'pb': 'call'}
SEAT = {'': 0, 'p': 1, 'b': 1, 'pb': 0}
DEALS = tuple(itertools.permutations(CARDS, 2))

BASELINES = ('random', 'heuristic', 'calling', 'nash')
TARGETS = ('mean', 'richest')
EVAL_FIELDS = tuple(f'{t}_{m}' for t in TARGETS
                    for m in [f'vs_{b}' for b in BASELINES] + ['nash_dist', 'exploit'])
ROW_FIELDS = ('round', 'size', 'births', 'deaths', 'culled', 'released_money', 'living_money',
              'bank', 'total_money', 'mean_money', 'max_money', 'mean_age', 'mean_generation',
              'max_generation', 'diversity', 'labels', 'resting_id', 'hands',
              'stopped_matches', 'end_reason') + EVAL_FIELDS
REGIMES = ('crecimiento', 'declive', 'estabilizacion', 'oscilacion', 'extincion')


class StrategyPlayer:
    """Jugador con una Strategy fija. A diferencia de Agent, no consume ids ni tiene dinero."""

    def __init__(self, strategy):
        self.strategy = strategy

    def act(self, obs, rng):
        state = self.strategy.space.state_of(obs)
        return self.strategy.sample(state, obs.legal_actions, rng)


# ------------------------------------------------------------------ estrategias
def mean_strategy(strategies):
    """Media (sin ponderar) de las probabilidades de cada estado."""
    strategies = list(strategies)
    if not strategies:
        return None
    space = strategies[0].space
    n = len(strategies)
    probs = {}
    for s in space.states():
        acts = space.legal_actions(s)
        mean = {a: math.fsum(st.probs[s][a] for st in strategies) / n for a in acts}
        total = math.fsum(mean.values())
        probs[s] = {a: p / total for a, p in mean.items()}
    return Strategy(space, probs)


def diversity(strategies, max_pairs, rng):
    """Distancia media (Strategy.distance) entre pares de estrategias distintas.

    Exacta si hay como mucho `max_pairs` pares; si no, se estima con `max_pairs` pares
    elegidos al azar con `rng` (flujo 'metrics', que no afecta a la dinámica)."""
    strategies = list(strategies)
    n = len(strategies)
    if n < 2:
        return 0.0
    total_pairs = n * (n - 1) // 2
    if total_pairs <= max_pairs:
        pairs = itertools.combinations(range(n), 2)
        count = total_pairs
    else:
        pairs = (tuple(rng.sample(range(n), 2)) for _ in range(max_pairs))
        count = max_pairs
    return math.fsum(strategies[i].distance(strategies[j]) for i, j in pairs) / count


def nash_distance(strategy):
    """Distancia a Strategy.from_nash() (solo en el espacio 'fine'; si no, None).
    Ojo: es la distancia a UN equilibrio (alfa=1/3); ver `exploitability`."""
    nash = Strategy.from_nash()
    if strategy.space != nash.space:
        return None
    return strategy.distance(nash)


# ------------------------------------------------------------------ explotabilidad exacta
def _action(history, code):
    if history in ('', 'p'):
        return 'check' if code == 'p' else 'bet'
    return 'fold' if code == 'p' else 'call'


def _terminal_payoffs():
    out = {}
    for deal in DEALS:
        for h in TERMINAL:
            game = KuhnPoker(deal)
            for code in h:
                game.step(_action(game.history, code))
            out[(deal, h)] = game.payoff()[0]
    return out


_PAYOFF0 = _terminal_payoffs()


def _ev0(deal, policies, h=''):
    """Valor esperado exacto para el asiento 0 en un reparto, dadas las políticas
    policies[asiento](carta, historial) -> P(acción agresiva)."""
    if h in TERMINAL:
        return _PAYOFF0[(deal, h)]
    seat = SEAT[h]
    p = policies[seat](deal[seat], h)
    return p * _ev0(deal, policies, h + 'b') + (1 - p) * _ev0(deal, policies, h + 'p')


def exploitability(strategy):
    """Ganancia media por mano de una mejor respuesta contra `strategy`, promediando
    los dos asientos. Es >= 0 y vale 0 exactamente en cualquier equilibrio de Nash.

    Se calcula de forma exacta enumerando las 2^6 estrategias puras del rival en cada
    asiento (6 conjuntos de información: 3 cartas x 2 historiales). La mejor respuesta
    conoce su carta (espacio 'fine') aunque `strategy` use otro agrupamiento."""
    buckets = strategy.space.card_buckets

    def sigma(card, h):
        return strategy.probs[(buckets[card], h)][AGGRESSIVE[h]]

    best = []
    for br_seat in (0, 1):
        infosets = [(c, h) for c in CARDS for h in HISTORIES if SEAT[h] == br_seat]
        best_value = -math.inf
        for bits in itertools.product((0.0, 1.0), repeat=len(infosets)):
            pure = dict(zip(infosets, bits))

            def br(card, h, pure=pure):
                return pure[(card, h)]

            policies = (br, sigma) if br_seat == 0 else (sigma, br)
            v = math.fsum(_ev0(d, policies) for d in DEALS) / len(DEALS)
            best_value = max(best_value, v if br_seat == 0 else -v)
        best.append(best_value)
    return (best[0] + best[1]) / 2


# ------------------------------------------------------------------ evaluación
def baseline_opponents():
    return {'random': RandomAgent(), 'heuristic': HeuristicAgent(),
            'calling': CallingStation(), 'nash': StrategyPlayer(Strategy.from_nash())}


def eval_seed(master_seed, round_):
    """Semilla de evaluación: distinta de todos los flujos de entrenamiento."""
    return random.Random(f'evopoker:{master_seed}:eval:{round_}').getrandbits(31)


def evaluate_strategy(strategy, seed, n_pairs):
    """Ganancia media por mano con paired_match contra cada baseline, más distancia a
    Nash y explotabilidad. El rival 'nash' juega el equilibrio en ambos asientos."""
    player = StrategyPlayer(strategy)
    out = {f'vs_{name}': paired_match(player, opp, n_pairs=n_pairs, seed=seed)['mean_a']
           for name, opp in baseline_opponents().items()}
    out['nash_dist'] = nash_distance(strategy)
    out['exploit'] = exploitability(strategy)
    return out


def evaluate_agents(agents, master_seed, round_, n_pairs):
    """Evalúa la estrategia media y la del agente más rico (desempate: id menor)."""
    if not agents:
        return {f: None for f in EVAL_FIELDS}
    seed = eval_seed(master_seed, round_)
    richest = min(agents, key=lambda a: (-a.money, a.id))
    targets = {'mean': mean_strategy(a.strategy for a in agents), 'richest': richest.strategy}
    row = {}
    for t, strat in targets.items():
        for k, v in evaluate_strategy(strat, seed, n_pairs).items():
            row[f'{t}_{k}'] = v
    return row


def label_counts(agents):
    """Descendientes vivos por label, como JSON compacto y ordenado."""
    return json.dumps(dict(sorted(Counter(a.label for a in agents).items())),
                      ensure_ascii=False, separators=(',', ':'))


# ------------------------------------------------------------------ régimen
def _linear_fit(ys):
    n = len(ys)
    xs = range(n)
    mx, my = (n - 1) / 2, math.fsum(ys) / n
    sxx = math.fsum((x - mx) ** 2 for x in xs)
    slope = math.fsum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    return slope, my - slope * mx


def detect_regime(sizes, end_reason, window, growth_tol, osc_tol, min_crossings, trend_r2):
    """Etiqueta la dinámica del tamaño de la población con una regla simple.

      * 'extincion'     : la población llega a 0.
      * 'crecimiento'   : aborto por explosión, o en la ventana final (fracción `window`
                          de la ejecución) la recta ajustada sube más de `growth_tol`
                          en relación con el tamaño medio y explica al menos `trend_r2`
                          de la varianza (R²); así una oscilación amplia no se confunde
                          con una tendencia.
      * 'declive'       : igual, pero bajando más de `growth_tol`.
      * 'oscilacion'    : sin tendencia, los residuos respecto a la recta tienen un
                          coeficiente de variación > `osc_tol` y cruzan la recta al
                          menos `min_crossings` veces.
      * 'estabilizacion': el resto.
    Devuelve (régimen, detalles)."""
    if end_reason == 'extinct' or (sizes and sizes[-1] == 0):
        return 'extincion', {}
    if end_reason == 'explosion':
        return 'crecimiento', {}
    k = max(3, math.ceil(window * len(sizes)))
    ys = [float(s) for s in sizes[-k:]]
    if len(ys) < 3:
        return 'estabilizacion', {'window': len(ys)}
    slope, intercept = _linear_fit(ys)
    mean = math.fsum(ys) / len(ys)
    rel_change = slope * (len(ys) - 1) / max(mean, 1.0)
    resid = [y - (intercept + slope * i) for i, y in enumerate(ys)]
    cv = math.sqrt(math.fsum(r * r for r in resid) / len(resid)) / max(mean, 1.0)
    signs = [r > 0 for r in resid if abs(r) > 1e-12]
    crossings = sum(a != b for a, b in zip(signs, signs[1:]))
    ss_tot = math.fsum((y - mean) ** 2 for y in ys)
    r2 = 1 - math.fsum(r * r for r in resid) / ss_tot if ss_tot else 0.0
    details = {'window': len(ys), 'rel_change': rel_change, 'r2': r2, 'resid_cv': cv,
               'crossings': crossings}
    if r2 >= trend_r2 and rel_change > growth_tol:
        return 'crecimiento', details
    if r2 >= trend_r2 and rel_change < -growth_tol:
        return 'declive', details
    if cv > osc_tol and crossings >= min_crossings:
        return 'oscilacion', details
    return 'estabilizacion', details

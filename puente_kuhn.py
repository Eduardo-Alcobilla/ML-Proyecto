"""Parte 4 (puente): conecta el Agent/Strategy de la Parte 2 con evaluacion.py.

Contiene lo específico de Kuhn: cómo jugar una mano, cómo leer la estrategia de un agente como
vectores [P(pasivo), P(agresivo)] y los valores EXACTOS (sin simulación) de ganancia entre dos
agentes. La explotabilidad exacta ya la calcula `metrics.exploitability` (Parte 3); aquí solo se
añade su desglose por asiento y se comprueba en los tests que ambas coinciden.

Explotabilidad = lo que perdería la estrategia, en fichas por mano, frente a un rival que
conociera su estrategia y jugara la mejor respuesta. Vale 0 en un equilibrio de Nash y es la
medida rigurosa de "distancia a Nash" (en Kuhn hay una familia de equilibrios, así que la
distancia a uno concreto puede engañar).
"""
import itertools
import random

import numpy as np

import evaluacion as ev
import metrics
from agent import ACTIONS_BY_HISTORY, HISTORIES, Agent, Strategy
from baselines import CallingStation, HeuristicAgent, RandomAgent
from environment import CARDS, RANK, TERMINAL, play_hand

ACCIONES = ("pasivo", "agresivo")      # check/fold  y  bet/call
HISTORIALES = HISTORIES
ESTADOS = [(c, h) for h in HISTORIALES for c in CARDS]
SEMILLA_EVAL = 10**6   # las evaluaciones usan semillas distintas de las de la simulación


# ---------------------------------------------------------------- conexión con evaluacion.py
def jugar_mano_pareada(a, b, semilla):
    """Un PAR de manos con el mismo reparto, asientos intercambiados y cada agente
    conservando su carta (igual que `environment.paired_match` y que la Parte 3).
    Devuelve (ganancia media de a, ganancia media de b) por mano. Contrato de evaluacion.py
    con pareada=True."""
    rng = random.Random(semilla)
    cartas = tuple(rng.sample(CARDS, 2))
    (ga, gb), _ = play_hand((a, b), cartas, rng)
    (gb2, ga2), _ = play_hand((b, a), cartas[::-1], rng)
    return (ga + ga2) / 2.0, (gb + gb2) / 2.0


def estrategia_vectores(agente):
    """{(carta, hist): array([P(pasivo), P(agresivo)])} a partir de un Agent (cualquier
    agrupamiento de cartas: cada carta usa la fila de su categoría)."""
    buckets = agente.strategy.space.card_buckets
    out = {}
    for c, h in ESTADOS:
        pasivo, agresivo = ACTIONS_BY_HISTORY[h]
        p = agente.strategy.probs[(buckets[c], h)]
        out[(c, h)] = np.array([p[pasivo], p[agresivo]])
    return out


ADAPTADOR = ev.Adaptador(
    estrategia=estrategia_vectores,
    id=lambda ag: ag.id,
    linaje=lambda ag: ag.lineage[0] if ag.lineage else ag.id,   # ancestro de generación 0
    dinero=lambda ag: ag.money,
)


def nash_agente():
    """Nash como Agent: una sola tabla válida en ambos asientos (Strategy.from_nash).
    Ojo: `nash_equilibrium()` devuelve dos agentes, cada uno válido solo en su asiento."""
    return Agent(Strategy.from_nash(), label="nash")


def baselines():
    return {"aleatorio": RandomAgent(), "siempre iguala": CallingStation(),
            "heurístico": HeuristicAgent(), "Nash": nash_agente()}


def como_agente(x):
    """Agent tal cual; un baseline (RandomAgent, HeuristicAgent...) se convierte en Agent."""
    return x if isinstance(x, Agent) else Agent(Strategy.from_baseline(x))


# ------------------------------------------------------------ valor exacto y explotabilidad
def _tabla_agresiva(agente):
    """{(carta, hist): P(acción agresiva)}"""
    return {s: float(v[1]) for s, v in estrategia_vectores(agente).items()}


def _valor(c0, c1, h, t0, t1):
    """Ganancia esperada del asiento 0 desde el historial h con las cartas (c0, c1)."""
    if h in TERMINAL:
        if h == "bp":
            return 1.0
        if h == "pbp":
            return -1.0
        base = 1.0 if h == "pp" else 2.0
        return base if RANK[c0] > RANK[c1] else -base
    asiento = 0 if len(h) in (0, 2) else 1
    p = (t0 if asiento == 0 else t1)[((c0, c1)[asiento], h)]
    return p * _valor(c0, c1, h + "b", t0, t1) + (1 - p) * _valor(c0, c1, h + "p", t0, t1)


def _valor_asiento0(t0, t1):
    return float(np.mean([_valor(c0, c1, "", t0, t1)
                          for c0, c1 in itertools.permutations(CARDS, 2)]))


def ganancia_exacta(a, b):
    """Ganancia esperada exacta de `a` contra `b` por mano, promediando ambos asientos.
    Es el límite al que tiende `ganancia_duplicada` con infinitas manos."""
    ta, tb = _tabla_agresiva(como_agente(a)), _tabla_agresiva(como_agente(b))
    return 0.5 * (_valor_asiento0(ta, tb) - _valor_asiento0(tb, ta))


def _mejor_respuesta(asiento, t_rival):
    hists = ("", "pb") if asiento == 0 else ("p", "b")
    claves = [(c, h) for h in hists for c in CARDS]
    mejor = -np.inf
    for acciones in itertools.product((0.0, 1.0), repeat=len(claves)):   # 64 estrategias puras
        t = {k: 0.0 for k in ESTADOS}
        t.update(zip(claves, acciones))
        v = _valor_asiento0(t, t_rival) if asiento == 0 else -_valor_asiento0(t_rival, t)
        mejor = max(mejor, v)
    return mejor


def explotabilidad_por_asiento(agente):
    """(ganancia de la mejor respuesta en el asiento 0, en el asiento 1) contra `agente`."""
    t = _tabla_agresiva(como_agente(agente))
    return _mejor_respuesta(0, t), _mejor_respuesta(1, t)


def explotabilidad(agente):
    """Fichas por mano que pierde `agente` contra su mejor respuesta (0 = Nash).
    Mismo valor que `metrics.exploitability(agente.strategy)` de la Parte 3."""
    return metrics.exploitability(como_agente(agente).strategy)


def explotabilidad_media(agentes):
    return float(np.mean([explotabilidad(a) for a in agentes]))

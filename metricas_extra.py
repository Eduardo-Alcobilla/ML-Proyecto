"""Parte 4: métricas adicionales de evaluación (todas EXACTAS, sin simulación).

Complementan la ganancia media por mano frente a cada rival (`puente_kuhn.ganancia_exacta`) con
tres preguntas distintas. Se calculan recorriendo los 6 repartos posibles (3 cartas, 2 jugadores)
con las mismas tablas de estrategia que usa el cálculo exacto de `puente_kuhn`.

1. Ganancia por carta: ¿con qué carta gana o pierde fichas el agente frente a un rival?
2. Porcentaje de manos ganadas: ¿gana a menudo, aunque sea poco? (en Kuhn no hay empates)
3. Tasa de farol: ¿con qué frecuencia apuesta con la J (la peor carta)?

Convención: un agente `a` se mide en AMBOS asientos y se promedia, igual que `ganancia_exacta`.
"""
import itertools

import numpy as np

import puente_kuhn as pk
from environment import CARDS, RANK, TERMINAL


def _tabla(x):
    return pk._tabla_agresiva(pk.como_agente(x))


def _prob_gana_asiento0(c0, c1, h, t0, t1):
    """Probabilidad de que el asiento 0 gane la mano, desde el historial h."""
    if h in TERMINAL:
        if h == "bp":      # el asiento 1 se retira
            return 1.0
        if h == "pbp":     # el asiento 0 se retira
            return 0.0
        return 1.0 if RANK[c0] > RANK[c1] else 0.0
    asiento = 0 if len(h) in (0, 2) else 1
    p = (t0 if asiento == 0 else t1)[((c0, c1)[asiento], h)]
    return (p * _prob_gana_asiento0(c0, c1, h + "b", t0, t1)
            + (1 - p) * _prob_gana_asiento0(c0, c1, h + "p", t0, t1))


def ganancia_por_carta(a, b):
    """{carta: ganancia esperada por mano de `a` contra `b` cuando a recibe esa carta},
    promediando ambos asientos. La media de las tres cartas es `puente_kuhn.ganancia_exacta`."""
    ta, tb = _tabla(a), _tabla(b)
    out = {}
    for carta in CARDS:
        otras = [c for c in CARDS if c != carta]
        g0 = np.mean([pk._valor(carta, c, "", ta, tb) for c in otras])       # a abre
        g1 = np.mean([-pk._valor(c, carta, "", tb, ta) for c in otras])      # a responde
        out[carta] = float(0.5 * (g0 + g1))
    return out


def porcentaje_manos_ganadas(a, b):
    """Probabilidad (0-1) de que `a` gane una mano contra `b`, promediando ambos asientos.
    No hay empates en Kuhn, así que la de `b` es 1 - esta."""
    ta, tb = _tabla(a), _tabla(b)
    pares = list(itertools.permutations(CARDS, 2))
    w0 = np.mean([_prob_gana_asiento0(c0, c1, "", ta, tb) for c0, c1 in pares])
    w1 = np.mean([1.0 - _prob_gana_asiento0(c0, c1, "", tb, ta) for c0, c1 in pares])
    return float(0.5 * (w0 + w1))


def tasa_farol(x):
    """(P(apostar con J al abrir), P(apostar con J tras pasar el rival)). Con J apostar es un
    farol. En el equilibrio de Nash la primera vale α ∈ [0, 1/3] y la segunda 1/3."""
    t = _tabla(x)
    return float(t[("J", "")]), float(t[("J", "p")])


def resumen_poblacion(agentes, rivales):
    """Una fila por rival con la media sobre los agentes de: ganancia por carta (J, Q, K) y
    porcentaje de manos ganadas. Más una fila 'tasa de farol' de la población y de Nash.
    Devuelve (filas_por_rival, farol) listos para escribir en CSV."""
    filas = []
    for nombre, r in rivales.items():
        por_carta = [ganancia_por_carta(a, r) for a in agentes]
        filas.append({
            "rival": nombre,
            "gana_J": float(np.mean([g["J"] for g in por_carta])),
            "gana_Q": float(np.mean([g["Q"] for g in por_carta])),
            "gana_K": float(np.mean([g["K"] for g in por_carta])),
            "manos_ganadas": float(np.mean([porcentaje_manos_ganadas(a, r) for a in agentes])),
        })
    farol = np.array([tasa_farol(a) for a in agentes])
    return filas, {"abre_con_J": float(farol[:, 0].mean()), "tras_pasar_con_J": float(farol[:, 1].mean()),
                   "abre_con_J_desv": float(farol[:, 0].std()),
                   "tras_pasar_con_J_desv": float(farol[:, 1].std())}

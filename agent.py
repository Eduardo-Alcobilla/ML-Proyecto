"""Agente evolutivo para Kuhn poker: estado, estrategia, decisión, mutación y división.

Piezas:
  * StateSpace : qué ve el agente y cómo se agrupa (carta -> categoría de fuerza,
                 más el historial público, que ya codifica turno, ronda y apuesta previa).
  * Strategy   : probabilidades de cada acción legal por estado; siempre suman 1.
  * Agent      : dinero + estrategia + linaje. Decide (`act`), muta y se divide (`divide`).

El agente cumple la interfaz del entorno: `act(obs, rng) -> acción`, de modo que puede
usarse directamente en `play_hand` y `paired_match`.
"""
from __future__ import annotations

import itertools
import math
import random
from dataclasses import dataclass, field

from baselines import PolicyAgent, RandomAgent, nash_equilibrium
from environment import CARDS, Observation

HISTORIES = ('', 'p', 'b', 'pb')

# Acciones legales según el historial público (idéntico a KuhnPoker.legal_actions).
# '' / 'p'  -> nadie ha apostado todavía: pasar o apostar.
# 'b' / 'pb'-> hay una apuesta pendiente: retirarse o igualar.
ACTIONS_BY_HISTORY = {
    '': ('check', 'bet'),
    'p': ('check', 'bet'),
    'b': ('fold', 'call'),
    'pb': ('fold', 'call'),
}

TOL = 1e-9

# Datos públicos de cada historial (aportaciones por asiento y asiento que decide).
_CONTRIBUTIONS = {'': (1, 1), 'p': (1, 1), 'b': (2, 1), 'pb': (1, 2)}
_SEAT = {'': 0, 'p': 1, 'b': 1, 'pb': 0}


# --------------------------------------------------------------------------- estado
class StateSpace:
    """Define el estado observable y su agrupación.

    Un estado es la tupla (categoría_de_mano, historial). El historial público
    ('', 'p', 'b', 'pb') identifica a la vez el turno, la ronda (primera decisión o
    respuesta a una apuesta) y si hay apuesta previa, y además distingue el asiento,
    así que una única estrategia sirve para jugar en cualquiera de los dos.

    La agrupación de manos es configurable: `card_buckets` asigna a cada carta una
    etiqueta de categoría. Con el preset 'fine' hay 3 categorías (J, Q, K -> 12 estados);
    con 'coarse', 2 categorías (J/Q frente a K -> 8 estados).
    """

    PRESETS = {
        'fine': {'J': 'J', 'Q': 'Q', 'K': 'K'},
        'coarse': {'J': 'low', 'Q': 'low', 'K': 'high'},
    }

    def __init__(self, card_buckets='fine'):
        mapping = dict(self.PRESETS[card_buckets]) if isinstance(card_buckets, str) \
            else dict(card_buckets)
        if set(mapping) != set(CARDS):
            raise ValueError(f'card_buckets debe asignar categoría a exactamente {CARDS}')
        self.card_buckets = mapping
        # Categorías en orden estable de aparición (J, Q, K).
        self.bucket_names = tuple(dict.fromkeys(mapping[c] for c in CARDS))

    def state_of(self, obs):
        """Estado agrupado a partir de una Observation del entorno (sin carta rival)."""
        return (self.card_buckets[obs.card], obs.history)

    def states(self):
        return [(b, h) for b in self.bucket_names for h in HISTORIES]

    @staticmethod
    def legal_actions(state):
        return ACTIONS_BY_HISTORY[state[1]]

    def __eq__(self, other):
        return isinstance(other, StateSpace) and self.card_buckets == other.card_buckets

    def __hash__(self):
        return hash(tuple(sorted(self.card_buckets.items())))


# ----------------------------------------------------------------------- estrategia
def _normalize(weights):
    """Normaliza un dict de pesos no negativos a suma 1 (None si la masa es 0)."""
    total = sum(weights.values())
    if not math.isfinite(total) or total <= 0:
        return None
    return {a: w / total for a, w in weights.items()}


class Strategy:
    """Estrategia tabular: probs[estado][acción] = P(acción | estado).

    Invariante (comprobado en `validate`): para cada estado del espacio, las claves son
    exactamente las acciones legales y las probabilidades están en [0, 1] y suman 1.
    Una Strategy es tratada como inmutable: mutar devuelve una Strategy nueva.
    """

    def __init__(self, space, probs):
        self.space = space
        self.probs = {s: dict(p) for s, p in probs.items()}
        self.validate()

    # -- construcción
    @classmethod
    def uniform(cls, space=None):
        space = space or StateSpace()
        probs = {}
        for s in space.states():
            acts = space.legal_actions(s)
            probs[s] = {a: 1 / len(acts) for a in acts}
        return cls(space, probs)

    @classmethod
    def random(cls, space=None, rng=None):
        """Distribución aleatoria uniforme sobre el simplex (Dirichlet(1))."""
        space = space or StateSpace()
        rng = rng or random.Random()
        probs = {}
        for s in space.states():
            w = {a: rng.expovariate(1.0) for a in space.legal_actions(s)}
            probs[s] = _normalize(w)
        return cls(space, probs)

    @classmethod
    def from_baseline(cls, baseline, space=None):
        """Estrategia equivalente a un baseline (solo con el espacio 'fine').

        RandomAgent -> uniforme; PolicyAgent -> sus probabilidades; el resto (agentes
        deterministas como HeuristicAgent o CallingStation) se interroga en cada estado.
        """
        space = space or StateSpace('fine')
        if space != StateSpace('fine'):
            raise ValueError("from_baseline requiere el espacio 'fine' (una categoría por carta)")
        rng = random.Random(0)
        probs = {}
        for card, history in space.states():
            legal = ACTIONS_BY_HISTORY[history]
            if isinstance(baseline, RandomAgent):
                p = 0.5
            elif isinstance(baseline, PolicyAgent):
                p = baseline.probabilities[(card, history)]
            else:
                c = _CONTRIBUTIONS[history]
                obs = Observation(_SEAT[history], card, history, sum(c), c, legal,
                                  max(c) - c[_SEAT[history]])
                p = 1.0 if baseline.act(obs, rng) == legal[1] else 0.0
            probs[(card, history)] = {legal[0]: 1 - p, legal[1]: p}
        return cls(space, probs)

    @classmethod
    def from_nash(cls):
        """Equilibrio de `nash_equilibrium()` fusionado en una sola estrategia.

        Como el historial distingue el asiento, se toma la política del asiento 0 en los
        historiales '' y 'pb', y la del asiento 1 en 'p' y 'b'.
        """
        s0, s1 = (cls.from_baseline(a) for a in nash_equilibrium())
        probs = {s: (s0 if _SEAT[s[1]] == 0 else s1).probs[s] for s in s0.probs}
        return cls(s0.space, probs)

    def table(self):
        """Tabla legible con la probabilidad de la acción agresiva (bet/call) por estado."""
        lines = ['carta   ' + '  '.join(f"{'hist=' + repr(h):>9}" for h in HISTORIES)]
        for b in self.space.bucket_names:
            cells = []
            for h in HISTORIES:
                d = self.probs[(b, h)]
                cells.append(f"{d['bet'] if 'bet' in d else d['call']:>9.2f}")
            lines.append(f'{b:<7} ' + '  '.join(cells))
        lines.append("(bet con hist '' o 'p'; call con hist 'b' o 'pb')")
        return '\n'.join(lines)

    # -- validación
    def validate(self):
        expected = set(self.space.states())
        if set(self.probs) != expected:
            raise ValueError('La estrategia debe definir exactamente los estados del espacio')
        for s, dist in self.probs.items():
            if set(dist) != set(self.space.legal_actions(s)):
                raise ValueError(f'Acciones inválidas en el estado {s}: {sorted(dist)}')
            for a, p in dist.items():
                if not (math.isfinite(p) and 0 <= p <= 1):
                    raise ValueError(f'Probabilidad fuera de [0,1] en {s}/{a}: {p}')
            if abs(sum(dist.values()) - 1) > TOL:
                raise ValueError(f'Las probabilidades de {s} no suman 1: {sum(dist.values())}')

    # -- decisión
    def distribution(self, state, legal_actions):
        """Distribución restringida a `legal_actions` y renormalizada.

        Si la estrategia diera masa 0 a todas las acciones legales (p. ej. una estrategia
        pensada para otro juego), se recurre a la uniforme sobre las legales.
        """
        legal = tuple(legal_actions)
        if not legal:
            raise ValueError('No hay acciones legales')
        dist = self.probs[state]
        restricted = _normalize({a: dist.get(a, 0.0) for a in legal})
        return restricted if restricted is not None else {a: 1 / len(legal) for a in legal}

    def sample(self, state, legal_actions, rng):
        dist = self.distribution(state, legal_actions)
        u, acc, last = rng.random(), 0.0, None
        for a, p in dist.items():
            acc += p
            last = a
            if u < acc:
                return a
        return last  # redondeo: u muy cercano a 1

    # -- mutación
    def mutated(self, sigma, rng, rate=1.0, min_prob=0.0):
        """Devuelve una Strategy nueva con pequeños cambios.

        Para cada estado (con probabilidad `rate`) se suma ruido gaussiano N(0, sigma)
        a cada probabilidad, se recorta a >= 0 y se renormaliza.
          sigma    : tamaño de la mutación (0 -> copia exacta).
          rate     : probabilidad de que un estado concreto mute.
          min_prob : suelo de exploración por acción (0 <= min_prob < 1/nº acciones);
                     se aplica por mezcla, así que la suma sigue siendo 1 exactamente.
                     Solo se garantiza en los estados que mutan (no en los copiados).
        """
        if sigma < 0:
            raise ValueError('sigma debe ser >= 0')
        if not 0 <= rate <= 1:
            raise ValueError('rate debe estar en [0,1]')
        new = {}
        for s, dist in self.probs.items():
            n = len(dist)
            if not 0 <= min_prob < 1 / n:
                raise ValueError(f'min_prob debe estar en [0, {1 / n})')
            if sigma == 0 or rng.random() >= rate:
                new[s] = dict(dist)  # estado sin mutar: se copia tal cual
                continue
            noisy = {a: max(0.0, p + rng.gauss(0, sigma)) for a, p in dist.items()}
            norm = _normalize(noisy)
            if norm is None:  # todo recortado a 0: partir de la distribución anterior
                norm = dist
            new[s] = {a: (1 - n * min_prob) * p + min_prob for a, p in norm.items()}
        return Strategy(self.space, new)

    def distance(self, other):
        """Distancia L1 media por estado (útil para medir cuánto ha cambiado)."""
        total = sum(abs(self.probs[s][a] - other.probs[s][a])
                    for s in self.probs for a in self.probs[s])
        return total / len(self.probs)

    def __eq__(self, other):
        return isinstance(other, Strategy) and self.space == other.space \
            and self.probs == other.probs


# -------------------------------------------------------------------------- agente
_id_counter = itertools.count(1)


def reset_ids(start=1):
    """Reinicia el contador global de identificadores (para experimentos reproducibles)."""
    global _id_counter
    _id_counter = itertools.count(start)


@dataclass
class Agent:
    """Agente con dinero, estrategia y linaje.

    Linaje: `parent_id` (None en la generación 0), `generation` y `lineage`, la tupla de
    ids de todos los ancestros del más antiguo al padre. `label` es una etiqueta libre que
    indica de dónde viene la estrategia original y se hereda en cada división.
    """
    strategy: Strategy
    money: float = 0
    id: int = field(default_factory=lambda: next(_id_counter))
    parent_id: int | None = None
    generation: int = 0
    lineage: tuple = ()
    alive: bool = True
    label: str = ''  # origen de la estrategia (p. ej. 'aleatoria'); los hijos lo heredan

    def act(self, obs, rng):
        """Muestrea una acción según la estrategia, restringida a las acciones legales."""
        state = self.strategy.space.state_of(obs)
        return self.strategy.sample(state, obs.legal_actions, rng)

    def apply_payoff(self, delta):
        """Suma la ganancia neta (positiva o negativa) de una mano."""
        self.money += delta

    def divide(self, rng, sigma=0.05, rate=1.0, min_prob=0.0, split=0.5):
        """Divide al agente en dos hijos.

        Cada hijo recibe la estrategia del padre mutada de forma independiente y una parte
        del dinero: el primero `split` del total y el segundo el resto, de forma que el
        dinero total se conserva exactamente. Con dinero entero el primero recibe el
        suelo de money*split. El padre queda inactivo (`alive=False`) con dinero 0, para
        que la población no cuente el mismo dinero dos veces.
        """
        if not self.alive:
            raise ValueError('El agente ya se ha dividido')
        if self.money < 0:
            raise ValueError('No se puede dividir un agente con dinero negativo')
        if not 0 <= split <= 1:
            raise ValueError('split debe estar en [0,1]')
        if isinstance(self.money, int):
            first = math.floor(self.money * split)
        else:
            first = self.money * split
        second = self.money - first
        lineage = self.lineage + (self.id,)
        children = tuple(
            Agent(strategy=self.strategy.mutated(sigma, rng, rate, min_prob),
                  money=m, parent_id=self.id, generation=self.generation + 1,
                  lineage=lineage, label=self.label)
            for m in (first, second)
        )
        self.money = 0 if isinstance(self.money, int) else 0.0
        self.alive = False
        return children
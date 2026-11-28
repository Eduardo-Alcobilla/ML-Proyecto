"""Población de agentes evolutivos que juegan Kuhn poker (Parte 3).

Cada ronda tiene dos fases separadas:

  1. `play_round()`  — emparejar al azar a los vivos y jugar `hands_per_review` manos
                       emparejadas por pareja, actualizando el dinero mano a mano.
  2. `review()`      — aplicar las reglas de selección (división, muerte, tope).

`step()` ejecuta una ronda completa y comprueba la conservación del dinero:
dinero de los vivos + banco = constante.

Aleatoriedad: una semilla maestra genera flujos independientes (ver `STREAMS`), de
modo que cambiar, por ejemplo, la mutación no altera el emparejamiento ni las cartas.
"""
from __future__ import annotations

import contextlib
import random

import agent as agent_module
from agent import Agent, StateSpace, Strategy
from baselines import CallingStation, HeuristicAgent
from config import MAX_LOSS_PER_HAND, Config
from environment import CARDS, play_hand

# Flujos aleatorios independientes derivados de la semilla maestra.
#   init      estrategias iniciales      pairing   emparejamiento y descanso
#   cards     reparto de cartas          actions   muestreo de acciones en las manos
#   mutation  mutación al dividirse      selection eliminación al azar y restos de reparto
#   metrics   muestreo de pares para estimar la diversidad (no afecta a la dinámica)
STREAMS = ('init', 'pairing', 'cards', 'actions', 'mutation', 'selection', 'metrics')

END_COMPLETED = 'completed'
END_EXTINCT = 'extinct'
END_SINGLE = 'single_survivor'
END_EXPLOSION = 'explosion'


class ConservationError(AssertionError):
    """Se ha creado o destruido dinero: vivos + banco ya no es constante."""


def make_streams(seed):
    """Un `random.Random` por flujo. Las semillas de texto se convierten con SHA-512,
    así que son deterministas entre ejecuciones y versiones de Python."""
    return {name: random.Random(f'evopoker:{seed}:{name}') for name in STREAMS}


def initial_strategy(name, space, rng):
    if name == 'aleatoria':
        return Strategy.random(space, rng)
    if name == 'uniforme':
        return Strategy.uniform(space)
    if name == 'heuristico':
        return Strategy.from_baseline(HeuristicAgent(), space)
    if name == 'siempre_iguala':
        return Strategy.from_baseline(CallingStation(), space)
    if name == 'nash':
        return Strategy.from_nash()
    raise ValueError(f'estrategia inicial desconocida: {name!r}')


def allocate(n, fractions):
    """Reparte n agentes según fracciones (método del mayor resto, desempate por nombre)."""
    exact = {k: n * f for k, f in fractions.items()}
    counts = {k: int(v) for k, v in exact.items()}
    left = n - sum(counts.values())
    for k in sorted(exact, key=lambda k: (-(exact[k] - counts[k]), k))[:left]:
        counts[k] += 1
    return counts


def _peek_next_id():
    """Siguiente id del contador global de agent.py, sin consumirlo."""
    n = next(agent_module._id_counter)
    agent_module.reset_ids(n)
    return n


class Population:
    def __init__(self, config: Config):
        self.config = config
        self.space = StateSpace(config.state_space)
        self.rngs = make_streams(config.seed)
        self.zero = 0 if config.integer_money else 0.0
        self.round = 0
        self.bank = self.zero
        self.next_id = 1
        self.agents: list[Agent] = []
        self.birth_round: dict[int, int] = {}
        self.end_reason = None
        self.history: list[dict] = []  # una fila de métricas por ronda (incluida la 0)
        self._populate()
        self.initial_total = self.total_money()
        self.history.append(self.record())

    # ------------------------------------------------------------------ creación
    @contextlib.contextmanager
    def _ids(self):
        """Usa el contador global de ids como si fuera propio de esta población y después
        lo deja como estaba, para que varias poblaciones (o código externo) no interfieran."""
        outside = _peek_next_id()
        agent_module.reset_ids(self.next_id)
        try:
            yield
        finally:
            self.next_id = _peek_next_id()
            agent_module.reset_ids(outside)

    def _populate(self):
        cfg = self.config
        if cfg.initial_strategy == 'mezcla':
            plan = allocate(cfg.n_agents, cfg.initial_mix)
        else:
            plan = {cfg.initial_strategy: cfg.n_agents}
        money = cfg.initial_money
        with self._ids():
            for name in sorted(plan):
                label = cfg.label or name
                for _ in range(plan[name]):
                    strat = initial_strategy(name, self.space, self.rngs['init'])
                    self._add(Agent(strat, money=money, label=label))

    def _add(self, a):
        self.agents.append(a)
        self.birth_round[a.id] = self.round

    # ------------------------------------------------------------------ dinero
    def living_money(self):
        return sum((a.money for a in self.agents), self.zero)

    def total_money(self):
        return self.living_money() + self.bank

    def check_conservation(self):
        total = self.total_money()
        if self.config.integer_money:
            ok = total == self.initial_total
        else:
            tol = self.config.conservation_tol * max(1.0, abs(self.initial_total))
            ok = abs(total - self.initial_total) <= tol
        if not ok:
            raise ConservationError(
                f'ronda {self.round}: vivos + banco = {total}, esperado {self.initial_total}')

    @staticmethod
    def solvent(a):
        """Puede cubrir la pérdida máxima de una mano."""
        return a.money >= MAX_LOSS_PER_HAND

    # ------------------------------------------------------------------ fase 1: jugar
    def pairings(self):
        """Empareja al azar a los vivos. Si son impares, descansa el último tras barajar."""
        order = list(self.agents)
        self.rngs['pairing'].shuffle(order)
        resting = order.pop() if len(order) % 2 else None
        return list(zip(order[0::2], order[1::2])), resting

    def play_match(self, a, b):
        """Juega hands_per_review manos emparejadas entre a y b.

        Cada par repite el mismo reparto con asientos y cartas intercambiados, de modo
        que cada agente conserva su carta en asientos opuestos. Antes de cada mano se
        exige que ambos puedan cubrir la pérdida máxima; si no, la partida se corta
        (política de quiebra: el dinero nunca es negativo).
        Devuelve (manos jugadas, cortada?).
        """
        hands = 0
        cards_rng, actions_rng = self.rngs['cards'], self.rngs['actions']
        for _ in range(self.config.hands_per_review // 2):
            cards = tuple(cards_rng.sample(CARDS, 2))
            for seats, deal in (((a, b), cards), ((b, a), cards[::-1])):
                if not (self.solvent(a) and self.solvent(b)):
                    return hands, True
                (r0, r1), _ = play_hand(seats, deal, actions_rng)
                seats[0].apply_payoff(r0)
                seats[1].apply_payoff(r1)
                hands += 1
        return hands, False

    def play_round(self):
        pairs, resting = self.pairings()
        hands = stopped = 0
        for a, b in pairs:
            h, s = self.play_match(a, b)
            hands += h
            stopped += s
        return {'resting_id': resting.id if resting else None,
                'pairs': len(pairs), 'hands': hands, 'stopped_matches': stopped}

    # ------------------------------------------------------------------ fase 2: revisar
    def review(self):
        """Aplica las reglas de selección. Devuelve un resumen de lo ocurrido."""
        return {}

    # ------------------------------------------------------------------ ronda completa
    @property
    def finished(self):
        return self.end_reason is not None

    def step(self):
        if self.finished:
            raise RuntimeError(f'la simulación ya terminó ({self.end_reason})')
        self.round += 1
        played = self.play_round()
        reviewed = self.review()
        if self.config.check_conservation:
            self.check_conservation()
        self._update_end()
        self.history.append(self.record(played, reviewed))
        return self.history[-1]

    def _update_end(self):
        if self.end_reason is not None:
            return
        if not self.agents:
            self.end_reason = END_EXTINCT
        elif len(self.agents) == 1:
            self.end_reason = END_SINGLE  # sin pareja no se puede jugar: fin limpio
        elif self.round >= self.config.n_rounds:
            self.end_reason = END_COMPLETED

    def run(self, on_round=None):
        """Avanza hasta n_rounds o hasta que la simulación termine.
        `on_round(pop)` se llama tras cada ronda (p. ej. para guardar checkpoints)."""
        while not self.finished:
            self.step()
            if on_round:
                on_round(self)
        return self

    # ------------------------------------------------------------------ registro
    def record(self, played=None, reviewed=None):
        played = played or {}
        return {
            'round': self.round,
            'size': len(self.agents),
            'living_money': self.living_money(),
            'bank': self.bank,
            'total_money': self.total_money(),
            'resting_id': played.get('resting_id'),
            'hands': played.get('hands', 0),
            'stopped_matches': played.get('stopped_matches', 0),
            'end_reason': self.end_reason or '',
        }

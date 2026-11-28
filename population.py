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
import json
import os
import random

import agent as agent_module
import metrics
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
        """Aplica las reglas de selección y devuelve un resumen de lo ocurrido.

        Orden, sobre los vivos al empezar la revisión (los recién nacidos no se revisan
        hasta la ronda siguiente, así que cada agente se divide como mucho una vez):
          1. Muerte: si no `config.survives(money)`, es decir, money <= death_threshold o
             money < pérdida máxima de una mano (insolvente). Muere con alive=False.
          2. División: si money >= divide_threshold, `Agent.divide`. El padre desaparece
             de la población (alive=False, dinero 0) y entran sus dos hijos.
             La configuración garantiza divide_threshold > death_threshold, así que
             ningún agente cumple ambas condiciones.
          3. Tamaño: 'free' aborta de forma controlada si se supera max_population;
             'capped' elimina el exceso ('poorest' o 'random').
          4. El dinero que dejan muertos y eliminados se libera según dead_money_policy.
        """
        cfg = self.config
        survivors, newborn = [], []
        released = self.zero
        deaths = divisions = culled = 0
        with self._ids():
            for a in self.agents:
                if not cfg.survives(a.money):
                    released += self._remove(a)
                    deaths += 1
                elif a.money >= cfg.divide_threshold:
                    children = a.divide(self.rngs['mutation'], sigma=cfg.sigma, rate=cfg.rate,
                                        min_prob=cfg.min_prob, split=cfg.split)
                    del self.birth_round[a.id]
                    newborn.extend(children)
                    divisions += 1
                else:
                    survivors.append(a)
        self.agents = survivors
        for child in newborn:
            self._add(child)

        excess = len(self.agents) - cfg.max_population
        if excess > 0:
            if cfg.population_policy == 'free':
                self.end_reason = END_EXPLOSION  # aborto controlado: el estado sigue válido
            else:
                for a in self._choose_culled(excess):
                    released += self._remove(a)
                    culled += 1
                gone = {id(a) for a in self.agents if not a.alive}
                self.agents = [a for a in self.agents if id(a) not in gone]

        self._release(released)
        return {'deaths': deaths, 'divisions': divisions, 'births': 2 * divisions,
                'culled': culled, 'released_money': released}

    def _remove(self, a):
        """Saca a un agente de la población; devuelve el dinero que deja."""
        money, a.money, a.alive = a.money, self.zero, False
        self.birth_round.pop(a.id, None)
        return money

    def _choose_culled(self, k):
        if self.config.cap_policy == 'random':
            return self.rngs['selection'].sample(self.agents, k)
        # 'poorest': los k más pobres; empate -> el de id menor (más antiguo)
        return sorted(self.agents, key=lambda a: (a.money, a.id))[:k]

    def _release(self, amount):
        """Destino del dinero de muertos y eliminados.

        'redistribute' (por defecto): a partes iguales entre los vivos; con dinero entero,
            el resto se reparte de ficha en ficha a vivos elegidos al azar, de modo que el
            dinero de los vivos no cambia. Si no queda nadie, va al banco.
        'bank': se acumula en el banco y sale de la economía.
        """
        if amount == 0:
            return
        if self.config.dead_money_policy == 'bank' or not self.agents:
            self.bank += amount
            return
        n = len(self.agents)
        if self.config.integer_money:
            share, rest = divmod(amount, n)
            for a in self.agents:
                a.apply_payoff(share)
            for a in self.rngs['selection'].sample(self.agents, rest):
                a.apply_payoff(1)
        else:
            share = amount / n
            for a in self.agents:
                a.apply_payoff(share)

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
    def is_eval_round(self):
        """Se evalúa en la ronda 0, cada eval_every rondas y al terminar."""
        every = self.config.eval_every
        return self.round == 0 or self.finished or (every and self.round % every == 0)

    def record(self, played=None, reviewed=None):
        """Fila de métricas de la ronda actual (columnas: metrics.ROW_FIELDS)."""
        played, reviewed = played or {}, reviewed or {}
        cfg, agents = self.config, self.agents
        n = len(agents)
        ages = [self.round - self.birth_round[a.id] for a in agents]
        gens = [a.generation for a in agents]
        row = {
            'round': self.round,
            'size': n,
            'births': reviewed.get('births', 0),
            'deaths': reviewed.get('deaths', 0),
            'culled': reviewed.get('culled', 0),
            'released_money': reviewed.get('released_money', self.zero),
            'living_money': self.living_money(),
            'bank': self.bank,
            'total_money': self.total_money(),
            'mean_money': self.living_money() / n if n else None,
            'max_money': max((a.money for a in agents), default=None),
            'mean_age': sum(ages) / n if n else None,
            'mean_generation': sum(gens) / n if n else None,
            'max_generation': max(gens, default=None),
            'diversity': metrics.diversity([a.strategy for a in agents],
                                           cfg.diversity_max_pairs, self.rngs['metrics']),
            'labels': metrics.label_counts(agents),
            'resting_id': played.get('resting_id'),
            'hands': played.get('hands', 0),
            'stopped_matches': played.get('stopped_matches', 0),
            'end_reason': self.end_reason or '',
        }
        if self.is_eval_round():
            row.update(metrics.evaluate_agents(agents, cfg.seed, self.round, cfg.eval_pairs))
        else:
            row.update({f: None for f in metrics.EVAL_FIELDS})
        return row

    def regime(self):
        cfg = self.config
        return metrics.detect_regime([r['size'] for r in self.history], self.end_reason,
                                     cfg.regime_window, cfg.regime_growth_tol,
                                     cfg.regime_osc_tol, cfg.regime_min_crossings,
                                     cfg.regime_trend_r2)

    # ------------------------------------------------------------------ checkpoints
    def to_checkpoint(self):
        """Estado completo y legible (JSON) para reanudar exactamente donde se dejó."""
        return {
            'format': CHECKPOINT_FORMAT,
            'config': self.config.to_dict(),
            'round': self.round,
            'bank': self.bank,
            'initial_total': self.initial_total,
            'next_id': self.next_id,
            'end_reason': self.end_reason,
            'agents': [{
                'id': a.id, 'money': a.money, 'parent_id': a.parent_id,
                'generation': a.generation, 'lineage': list(a.lineage), 'alive': a.alive,
                'label': a.label, 'birth_round': self.birth_round[a.id],
                'strategy': strategy_to_json(a.strategy),
            } for a in self.agents],
            'rngs': {name: rng_state_to_json(r.getstate()) for name, r in self.rngs.items()},
            'history': self.history,
        }

    @classmethod
    def from_checkpoint(cls, data, n_rounds=None):
        """Reconstruye una población. `n_rounds` permite alargar una ejecución terminada
        por llegar al número de rondas (no una extinta o abortada)."""
        if data.get('format') != CHECKPOINT_FORMAT:
            raise ValueError(f"formato de checkpoint desconocido: {data.get('format')!r}")
        config = Config.from_dict(data['config'])
        if n_rounds is not None:
            config = config.replace(n_rounds=n_rounds)
        pop = cls.__new__(cls)
        pop.config = config
        pop.space = StateSpace(config.state_space)
        pop.zero = 0 if config.integer_money else 0.0
        pop.round = data['round']
        pop.bank = data['bank']
        pop.initial_total = data['initial_total']
        pop.next_id = data['next_id']
        pop.end_reason = data['end_reason']
        if pop.end_reason == END_COMPLETED and pop.round < config.n_rounds:
            pop.end_reason = None  # se alarga la ejecución
        pop.agents, pop.birth_round = [], {}
        for d in data['agents']:
            a = Agent(strategy_from_json(pop.space, d['strategy']), money=d['money'],
                      id=d['id'], parent_id=d['parent_id'], generation=d['generation'],
                      lineage=tuple(d['lineage']), alive=d['alive'], label=d['label'])
            pop.agents.append(a)
            pop.birth_round[a.id] = d['birth_round']
        pop.rngs = {}
        for name in STREAMS:
            r = random.Random()
            r.setstate(rng_state_from_json(data['rngs'][name]))
            pop.rngs[name] = r
        pop.history = [dict(row) for row in data['history']]
        if config.check_conservation:
            pop.check_conservation()
        return pop

    def save_checkpoint(self, path):
        tmp = f'{path}.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(self.to_checkpoint(), fh, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, path)  # escritura atómica: nunca queda un checkpoint a medias

    @classmethod
    def load_checkpoint(cls, path, n_rounds=None):
        with open(path, encoding='utf-8') as fh:
            return cls.from_checkpoint(json.load(fh), n_rounds=n_rounds)


CHECKPOINT_FORMAT = 'evopoker-checkpoint-1'


def strategy_to_json(strategy):
    """{'carta|historial': {acción: prob}}; los floats de JSON se recuperan exactos."""
    return {f'{b}|{h}': dict(d) for (b, h), d in strategy.probs.items()}


def strategy_from_json(space, data):
    return Strategy(space, {tuple(k.split('|', 1)): v for k, v in data.items()})


def rng_state_to_json(state):
    version, internal, gauss_next = state
    return [version, list(internal), gauss_next]


def rng_state_from_json(data):
    version, internal, gauss_next = data
    return (version, tuple(internal), gauss_next)

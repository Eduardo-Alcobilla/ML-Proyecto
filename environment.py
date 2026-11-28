"""Kuhn poker clásico: 2 jugadores, 3 cartas, ante=1 y apuesta fija=1.
Los beneficios son netos respecto al comienzo de la mano.
"""
from dataclasses import dataclass, field
import random

CARDS = ('J', 'Q', 'K')
RANK = {c: i for i, c in enumerate(CARDS)}
# p=check/fold, b=bet/call (notación académica de Kuhn)
TERMINAL = {'pp', 'bp', 'bb', 'pbp', 'pbb'}

@dataclass(frozen=True)
class Observation:
    player: int
    card: str
    history: str
    pot: int
    contributions: tuple[int, int]
    legal_actions: tuple[str, ...]
    to_call: int

@dataclass
class KuhnPoker:
    cards: tuple[str, str]
    history: str = ''
    contributions: list[int] = field(default_factory=lambda: [1, 1])
    initial_stack: int = 2  # 2 fichas disponibles por jugador al inicio

    def __post_init__(self):
        if len(self.cards) != 2 or len(set(self.cards)) != 2 or any(c not in CARDS for c in self.cards):
            raise ValueError('Reparto inválido: dos cartas distintas de J/Q/K')
        if self.initial_stack < 2:
            raise ValueError('Cada jugador necesita al menos 2 fichas')
        if self.history != '' or self.contributions != [1, 1]:
            raise ValueError('Crear una mano nueva sin historial ni apuestas previas')

    @classmethod
    def deal(cls, rng=None):
        rng = rng or random.Random()
        return cls(tuple(rng.sample(CARDS, 2)))

    @property
    def terminal(self):
        return self.history in TERMINAL

    @property
    def current_player(self):
        if self.terminal:
            return None
        return 0 if len(self.history) in (0, 2) else 1

    @property
    def pot(self):
        return sum(self.contributions)

    def legal_actions(self):
        if self.terminal:
            return ()
        return ('check', 'bet') if self.history in ('', 'p') else ('fold', 'call')

    def observe(self, player):
        if player not in (0, 1):
            raise ValueError('Jugador inválido')
        if self.terminal or player != self.current_player:
            raise ValueError('Solo puede observar para decidir el jugador en turno')
        to_call = max(self.contributions) - self.contributions[player]
        return Observation(player, self.cards[player], self.history, self.pot,
                           tuple(self.contributions), self.legal_actions(), to_call)

    def step(self, action):
        if self.terminal:
            raise ValueError('La mano ya ha terminado')
        if action not in self.legal_actions():
            raise ValueError(f'Acción ilegal {action!r}; legales: {self.legal_actions()}')
        player = self.current_player
        code = {'check': 'p', 'fold': 'p', 'bet': 'b', 'call': 'b'}[action]
        if action in ('bet', 'call'):
            if self.contributions[player] + 1 > self.initial_stack:
                raise ValueError('Saldo insuficiente')
            self.contributions[player] += 1
        self.history += code
        assert sum(self.contributions) == self.pot
        assert all(1 <= c <= self.initial_stack for c in self.contributions)
        return self

    def payoff(self):
        if not self.terminal:
            raise ValueError('La mano todavía no ha terminado')
        if self.history in ('bp', 'pbp'):
            winner = 0 if self.history == 'bp' else 1
        else:
            winner = 0 if RANK[self.cards[0]] > RANK[self.cards[1]] else 1
        result = [-c for c in self.contributions]
        result[winner] += self.pot
        assert sum(result) == 0
        return tuple(result)


def play_hand(agents, cards=None, rng=None):
    """agents: dos objetos con método act(observation, rng)->acción.
    Retorna (ganancias netas, estado terminal).
    """
    rng = rng or random.Random()
    game = KuhnPoker(tuple(cards)) if cards is not None else KuhnPoker.deal(rng)
    while not game.terminal:
        player = game.current_player
        action = agents[player].act(game.observe(player), rng)
        game.step(action)
    return game.payoff(), game


def paired_match(agent_a, agent_b, n_pairs=1000, seed=0):
    """Cada pareja repite el mismo reparto por posición, intercambiando agentes.
    A recibe el mismo rango en ambas manos (en asientos opuestos).
    """
    rng = random.Random(seed)
    total_a = total_b = 0
    for _ in range(n_pairs):
        cards = tuple(rng.sample(CARDS, 2))
        (a, b), _ = play_hand((agent_a, agent_b), cards, rng)
        (b2, a2), _ = play_hand((agent_b, agent_a), cards[::-1], rng)
        total_a += a + a2
        total_b += b + b2
    assert total_a + total_b == 0
    return {'hands': 2*n_pairs, 'mean_a': total_a/(2*n_pairs),
            'mean_b': total_b/(2*n_pairs), 'total_a': total_a, 'total_b': total_b}

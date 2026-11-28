import itertools
import random

import pytest

from agent import (ACTIONS_BY_HISTORY, HISTORIES, Agent, StateSpace, Strategy,
                   reset_ids)
from baselines import HeuristicAgent, RandomAgent
from environment import CARDS, KuhnPoker, paired_match, play_hand

PATHS = {'': (), 'p': ('check',), 'b': ('bet',), 'pb': ('check', 'bet')}


def make_agent(seed=0, money=10, space=None):
    return Agent(Strategy.random(space, random.Random(seed)), money=money)


# ------------------------------------------------------------------ estado / espacio
def test_actions_match_environment():
    for history, path in PATHS.items():
        game = KuhnPoker(('J', 'Q'))
        for a in path:
            game.step(a)
        assert game.history == history
        assert game.legal_actions() == ACTIONS_BY_HISTORY[history]


def test_state_space_sizes_and_grouping():
    assert len(StateSpace('fine').states()) == 3 * len(HISTORIES)
    coarse = StateSpace('coarse')
    assert len(coarse.states()) == 2 * len(HISTORIES)
    g_j, g_q = KuhnPoker(('J', 'K')), KuhnPoker(('Q', 'K'))
    assert coarse.state_of(g_j.observe(0)) == coarse.state_of(g_q.observe(0))
    fine = StateSpace('fine')
    assert fine.state_of(g_j.observe(0)) != fine.state_of(g_q.observe(0))


def test_state_hides_rival_card():
    space = StateSpace()
    assert space.state_of(KuhnPoker(('J', 'Q')).observe(0)) == \
        space.state_of(KuhnPoker(('J', 'K')).observe(0))


def test_invalid_buckets():
    with pytest.raises(ValueError):
        StateSpace({'J': 'a', 'Q': 'b'})


# ------------------------------------------------------------------------ estrategia
@pytest.mark.parametrize('space', [StateSpace('fine'), StateSpace('coarse')])
def test_initial_strategies_are_valid(space):
    Strategy.uniform(space).validate()
    for seed in range(20):
        Strategy.random(space, random.Random(seed)).validate()


def test_random_strategy_reproducible():
    assert Strategy.random(rng=random.Random(5)) == Strategy.random(rng=random.Random(5))
    assert Strategy.random(rng=random.Random(5)) != Strategy.random(rng=random.Random(6))


def test_validate_rejects_bad_strategies():
    space = StateSpace()
    good = Strategy.uniform(space).probs
    bad_sum = {s: dict(d) for s, d in good.items()}
    bad_sum[('J', '')]['bet'] = 0.9
    with pytest.raises(ValueError):
        Strategy(space, bad_sum)
    negative = {s: dict(d) for s, d in good.items()}
    negative[('J', '')] = {'check': 1.5, 'bet': -0.5}
    with pytest.raises(ValueError):
        Strategy(space, negative)
    wrong_actions = {s: dict(d) for s, d in good.items()}
    wrong_actions[('J', '')] = {'fold': 0.5, 'call': 0.5}
    with pytest.raises(ValueError):
        Strategy(space, wrong_actions)
    missing = {s: dict(d) for s, d in good.items() if s != ('K', 'pb')}
    with pytest.raises(ValueError):
        Strategy(space, missing)


# --------------------------------------------------------------------------- mutación
@pytest.mark.parametrize('sigma', [0.0, 0.01, 0.1, 0.5, 5.0])
@pytest.mark.parametrize('min_prob', [0.0, 0.02])
def test_probabilities_valid_after_mutation(sigma, min_prob):
    rng = random.Random(1)
    strat = Strategy.random(rng=rng)
    for _ in range(300):  # mutaciones encadenadas
        strat = strat.mutated(sigma, rng, min_prob=min_prob)
        for dist in strat.probs.values():
            assert abs(sum(dist.values()) - 1) < 1e-9
            assert all(0 <= p <= 1 for p in dist.values())
            if sigma > 0:  # el suelo se aplica en los estados que mutan (rate=1: todos)
                assert all(p >= min_prob - 1e-12 for p in dist.values())
        strat.validate()


def test_mutation_does_not_modify_original_and_zero_sigma_copies():
    rng = random.Random(2)
    strat = Strategy.random(rng=rng)
    snapshot = {s: dict(d) for s, d in strat.probs.items()}
    child = strat.mutated(0.2, rng)
    assert strat.probs == snapshot
    assert child != strat
    assert strat.mutated(0.0, rng) == strat


def test_mutation_size_controls_change():
    base = Strategy.uniform()
    def avg_change(sigma):
        rng = random.Random(3)
        return sum(base.distance(base.mutated(sigma, rng)) for _ in range(200)) / 200
    small, large = avg_change(0.01), avg_change(0.2)
    assert small < 0.05 < large


def test_mutation_rate_zero_is_identity():
    rng = random.Random(4)
    strat = Strategy.random(rng=rng)
    assert strat.mutated(1.0, rng, rate=0.0) == strat


def test_mutation_rejects_bad_parameters():
    rng = random.Random(0)
    strat = Strategy.uniform()
    with pytest.raises(ValueError):
        strat.mutated(-0.1, rng)
    with pytest.raises(ValueError):
        strat.mutated(0.1, rng, rate=1.5)
    with pytest.raises(ValueError):
        strat.mutated(0.1, rng, min_prob=0.5)


# ----------------------------------------------------------------------------- división
@pytest.mark.parametrize('money', [0, 1, 7, 100, 101, 12.5, 0.3])
@pytest.mark.parametrize('split', [0.0, 0.25, 0.5, 0.9, 1.0])
def test_division_conserves_money(money, split):
    agent = make_agent(money=money)
    a, b = agent.divide(random.Random(0), split=split)
    assert a.money + b.money == pytest.approx(money, abs=1e-12)
    assert a.money >= 0 and b.money >= 0
    if isinstance(money, int):
        assert isinstance(a.money, int) and isinstance(b.money, int)
        assert a.money + b.money == money  # exacto
    assert agent.money == 0 and not agent.alive


def test_division_even_split():
    a, b = make_agent(money=10).divide(random.Random(0))
    assert (a.money, b.money) == (5, 5)
    a, b = make_agent(money=11).divide(random.Random(0))
    assert a.money + b.money == 11 and abs(a.money - b.money) == 1


def test_division_strategies_valid_independent_and_close_to_parent():
    agent = make_agent(seed=9)
    parent_strategy = agent.strategy
    a, b = agent.divide(random.Random(1), sigma=0.05)
    a.strategy.validate()
    b.strategy.validate()
    assert a.strategy != b.strategy  # mutaciones independientes
    assert parent_strategy.distance(a.strategy) < 0.2
    assert agent.strategy is parent_strategy  # el padre conserva su estrategia (linaje)


def test_division_errors():
    rng = random.Random(0)
    with pytest.raises(ValueError):
        make_agent(money=-1).divide(rng)
    with pytest.raises(ValueError):
        make_agent().divide(rng, split=1.2)
    agent = make_agent()
    agent.divide(rng)
    with pytest.raises(ValueError):
        agent.divide(rng)


def test_lineage():
    reset_ids()
    root = make_agent(money=8)
    assert root.generation == 0 and root.parent_id is None and root.lineage == ()
    rng = random.Random(0)
    a, b = root.divide(rng)
    assert a.parent_id == b.parent_id == root.id
    assert a.generation == b.generation == 1
    assert a.lineage == (root.id,)
    c, d = a.divide(rng)
    assert c.lineage == (root.id, a.id) and c.parent_id == a.id and c.generation == 2
    ids = {root.id, a.id, b.id, c.id, d.id}
    assert len(ids) == 5  # ids únicos


def test_money_conserved_over_many_generations():
    rng = random.Random(7)
    population = [make_agent(seed=s, money=50) for s in range(4)]
    total = sum(a.money for a in population)
    for _ in range(5):
        population = [c for a in population for c in a.divide(rng)]
        assert sum(a.money for a in population) == total
        assert all(a.alive for a in population)
    assert len(population) == 4 * 2 ** 5


# ----------------------------------------------------------------------------- decisión
def test_decision_respects_legal_actions_in_real_games():
    rng = random.Random(11)
    for space in (StateSpace('fine'), StateSpace('coarse')):
        agents = [make_agent(seed=1, space=space), make_agent(seed=2, space=space)]
        for _ in range(3000):
            game = KuhnPoker.deal(rng)
            while not game.terminal:
                p = game.current_player
                obs = game.observe(p)
                action = agents[p].act(obs, rng)
                assert action in obs.legal_actions
                game.step(action)


@pytest.mark.parametrize('card', CARDS)
@pytest.mark.parametrize('history', HISTORIES)
def test_decision_in_every_state(card, history):
    other = next(c for c in CARDS if c != card)
    seat = {'': 0, 'p': 1, 'b': 1, 'pb': 0}[history]
    game = KuhnPoker((card, other) if seat == 0 else (other, card))
    for a in PATHS[history]:
        game.step(a)
    assert game.current_player == seat
    obs = game.observe(seat)
    assert obs.card == card and obs.history == history
    agent = make_agent(seed=3)
    rng = random.Random(0)
    assert {agent.act(obs, rng) for _ in range(200)} <= set(obs.legal_actions)


def test_sampling_frequencies_match_probabilities():
    space = StateSpace()
    probs = Strategy.uniform(space).probs
    probs = {s: dict(d) for s, d in probs.items()}
    probs[('J', '')] = {'check': 0.7, 'bet': 0.3}
    agent = Agent(Strategy(space, probs))
    obs = KuhnPoker(('J', 'Q')).observe(0)
    rng = random.Random(0)
    n = 20000
    bets = sum(agent.act(obs, rng) == 'bet' for _ in range(n))
    assert abs(bets / n - 0.3) < 0.02


def test_deterministic_strategy_and_extreme_probabilities():
    space = StateSpace()
    probs = {s: dict(d) for s, d in Strategy.uniform(space).probs.items()}
    probs[('K', 'b')] = {'fold': 0.0, 'call': 1.0}
    probs[('J', 'b')] = {'fold': 1.0, 'call': 0.0}
    agent = Agent(Strategy(space, probs))
    rng = random.Random(0)
    g = KuhnPoker(('Q', 'K')); g.step('bet')
    assert all(agent.act(g.observe(1), rng) == 'call' for _ in range(200))
    g = KuhnPoker(('Q', 'J')); g.step('bet')
    assert all(agent.act(g.observe(1), rng) == 'fold' for _ in range(200))


def test_sample_is_restricted_to_legal_actions():
    strat = Strategy.uniform()
    state = ('J', '')
    rng = random.Random(0)
    # restringimos a una sola acción legal: debe elegirla siempre
    assert {strat.sample(state, ('bet',), rng) for _ in range(100)} == {'bet'}
    # acciones que la estrategia no conoce: uniforme entre las legales
    seen = {strat.sample(state, ('fold', 'call'), rng) for _ in range(200)}
    assert seen == {'fold', 'call'}
    with pytest.raises(ValueError):
        strat.sample(state, (), rng)


def test_decision_does_not_depend_on_rival_card():
    agent = make_agent(seed=4)
    o1 = KuhnPoker(('J', 'Q')).observe(0)
    o2 = KuhnPoker(('J', 'K')).observe(0)
    seq = lambda: [agent.act(o, random.Random(5)) for o in (o1, o2)]
    a, b = seq()
    assert a == b


# --------------------------------------------------------------- integración entorno
def test_agent_works_with_environment():
    rng = random.Random(8)
    agents = (make_agent(seed=1), make_agent(seed=2))
    for _ in range(2000):
        gains, game = play_hand(agents, rng=rng)
        assert sum(gains) == 0 and game.terminal
    res = paired_match(make_agent(seed=1), HeuristicAgent(), n_pairs=500, seed=3)
    assert res['total_a'] == -res['total_b']
    res = paired_match(make_agent(seed=1), RandomAgent(), n_pairs=500, seed=3)
    assert res['hands'] == 1000


def test_apply_payoff_tracks_money():
    agent = make_agent(money=10)
    rng = random.Random(0)
    other = make_agent(seed=1, money=10)
    for _ in range(100):
        (ga, gb), _ = play_hand((agent, other), rng=rng)
        agent.apply_payoff(ga)
        other.apply_payoff(gb)
    assert agent.money + other.money == 20
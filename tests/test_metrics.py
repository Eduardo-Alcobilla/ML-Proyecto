import json
import random

import pytest

import metrics
from agent import StateSpace, Strategy
from baselines import CallingStation, HeuristicAgent, RandomAgent, nash_equilibrium
from config import Config
from environment import paired_match
from population import Population


def test_mean_strategy_and_diversity():
    rng = random.Random(0)
    strats = [Strategy.random(None, rng) for _ in range(5)]
    mean = metrics.mean_strategy(strats)
    for s in mean.probs:
        for a in mean.probs[s]:
            assert mean.probs[s][a] == pytest.approx(sum(x.probs[s][a] for x in strats) / 5)
    same = [Strategy.uniform()] * 4
    assert metrics.diversity(same, 100, rng) == 0
    exact = metrics.diversity(strats, 100, rng)
    brute = sum(strats[i].distance(strats[j]) for i in range(5) for j in range(i + 1, 5)) / 10
    assert exact == pytest.approx(brute)
    many = [Strategy.random(None, rng) for _ in range(60)]
    est = metrics.diversity(many, 500, random.Random(1))  # 1770 pares > 500: estimación
    assert est == pytest.approx(metrics.diversity(many, 10**6, rng), rel=0.1)
    assert metrics.diversity(strats[:1], 10, rng) == 0


def test_exploitability_known_values():
    assert metrics.exploitability(Strategy.from_nash()) == pytest.approx(0, abs=1e-12)
    assert metrics.exploitability(Strategy.from_baseline(HeuristicAgent())) == pytest.approx(1 / 6)
    assert metrics.exploitability(Strategy.from_baseline(CallingStation())) == pytest.approx(1 / 3)
    rng = random.Random(3)
    for _ in range(5):
        assert metrics.exploitability(Strategy.random(None, rng)) > 0
    assert metrics.exploitability(Strategy.random(StateSpace('coarse'), rng)) > 0


def test_exploitability_zero_for_whole_nash_family():
    # Familia de equilibrios: el primer jugador apuesta J con alfa, K con 3*alfa, e
    # iguala Q tras check-apuesta con alfa + 1/3. Todos tienen explotabilidad 0.
    nash = Strategy.from_nash()
    for alpha in (0.0, 0.1, 0.2):
        probs = {s: dict(d) for s, d in nash.probs.items()}
        probs[('J', '')] = {'check': 1 - alpha, 'bet': alpha}
        probs[('K', '')] = {'check': 1 - 3 * alpha, 'bet': 3 * alpha}
        probs[('Q', 'pb')] = {'fold': 2 / 3 - alpha, 'call': alpha + 1 / 3}
        s = Strategy(nash.space, probs)
        assert metrics.exploitability(s) == pytest.approx(0, abs=1e-12)
        assert metrics.nash_distance(s) > 0 or alpha == pytest.approx(1 / 3)


def test_exact_value_matches_simulation():
    # El valor exacto del juego para el asiento 0 en equilibrio es -1/18
    p0, p1 = nash_equilibrium()
    pol0 = lambda c, h: p0.probabilities[(c, h)]  # noqa: E731
    pol1 = lambda c, h: p1.probabilities[(c, h)]  # noqa: E731
    v = sum(metrics._ev0(d, (pol0, pol1)) for d in metrics.DEALS) / 6
    assert v == pytest.approx(-1 / 18)


def test_nash_player_plays_both_seats():
    player = metrics.StrategyPlayer(Strategy.from_nash())
    res = paired_match(player, HeuristicAgent(), n_pairs=3000, seed=0)
    assert res['mean_a'] > -0.05  # Nash no pierde (en media) contra nadie


def test_evaluate_uses_own_seed_and_is_deterministic():
    agents = Population(Config(n_agents=6, eval_every=0)).agents
    a = metrics.evaluate_agents(agents, 0, 10, 50)
    b = metrics.evaluate_agents(agents, 0, 10, 50)
    assert a == b and set(a) == set(metrics.EVAL_FIELDS)
    assert metrics.eval_seed(0, 10) != metrics.eval_seed(0, 20)
    assert metrics.evaluate_agents([], 0, 0, 10)['mean_vs_random'] is None


def test_nash_distance_none_on_coarse():
    assert metrics.nash_distance(Strategy.uniform(StateSpace('coarse'))) is None


def test_label_counts():
    pop = Population(Config(n_agents=10, initial_strategy='mezcla',
                            initial_mix={'nash': 0.5, 'heuristico': 0.5}))
    assert json.loads(metrics.label_counts(pop.agents)) == {'heuristico': 5, 'nash': 5}


@pytest.mark.parametrize('sizes, end, expected', [
    ([10, 0], 'extinct', 'extincion'),
    ([10] * 50, 'completed', 'estabilizacion'),
    (list(range(10, 60)), 'completed', 'crecimiento'),
    (list(range(60, 10, -1)), 'completed', 'declive'),
    ([20 + (8 if (i // 3) % 2 else -8) for i in range(60)], 'completed', 'oscilacion'),
    ([10, 20, 600], 'explosion', 'crecimiento'),
    ([10, 11, 10, 9, 10, 11, 10, 10, 9, 10], 'completed', 'estabilizacion'),
])
def test_regime_rule(sizes, end, expected):
    assert metrics.detect_regime(sizes, end, 0.5, 0.2, 0.1, 4, 0.5)[0] == expected


def test_population_rows_have_all_fields_and_periodic_eval():
    pop = Population(Config(n_agents=8, n_rounds=12, eval_every=5, hands_per_review=10)).run()
    for r in pop.history:
        assert tuple(r) == metrics.ROW_FIELDS
    evaluated = [r['round'] for r in pop.history if r['mean_exploit'] is not None]
    assert evaluated == [0, 5, 10, 12]
    regime, _ = pop.regime()
    assert regime in metrics.REGIMES


def test_eval_frequency_does_not_change_dynamics():
    base = Config(n_agents=8, n_rounds=15, hands_per_review=10)
    a = Population(base.replace(eval_every=1)).run()
    b = Population(base.replace(eval_every=0)).run()
    keys = [k for k in metrics.ROW_FIELDS if k not in metrics.EVAL_FIELDS]
    assert [[r[k] for k in keys] for r in a.history] == [[r[k] for k in keys] for r in b.history]


def test_random_baseline_value_against_heuristic_is_negative():
    res = metrics.evaluate_strategy(Strategy.from_baseline(RandomAgent()), 1, 500)
    assert res['vs_heuristic'] < 0 and res['exploit'] > 0.4


def test_nash_selfplay_evaluation_is_unbiased():
    # Nash contra sí mismo vale 0 por simetría: la evaluación con las semillas de
    # evaluación no debe tener sesgo (cada evaluación individual sí tiene ruido).
    nash = metrics.StrategyPlayer(Strategy.from_nash())
    vals = [paired_match(nash, nash, n_pairs=200, seed=metrics.eval_seed(s, 0))['mean_a']
            for s in range(100)]
    assert abs(sum(vals) / len(vals)) < 0.03

from collections import Counter

import pytest

import agent as agent_module
from agent import Agent, Strategy
from config import MAX_LOSS_PER_HAND, Config
from population import (END_COMPLETED, ConservationError, Population, allocate,
                        make_streams)

FAST = dict(n_agents=10, hands_per_review=10, n_rounds=20, eval_every=0)


def small(**kw):
    return Config(**{**FAST, **kw})


# ------------------------------------------------------------------ creación
def test_initial_population():
    pop = Population(small(initial_strategy='heuristico'))
    assert len(pop.agents) == 10
    assert all(a.money == 20 and a.label == 'heuristico' and a.alive for a in pop.agents)
    assert [a.id for a in pop.agents] == list(range(1, 11))
    assert pop.next_id == 11 and pop.round == 0 and pop.bank == 0
    assert pop.history[0]['round'] == 0 and pop.history[0]['size'] == 10


def test_mix_allocation_and_labels():
    assert allocate(10, {'a': 0.5, 'b': 0.25, 'c': 0.25}) == {'a': 5, 'b': 3, 'c': 2}
    assert sum(allocate(7, {'a': 1 / 3, 'b': 1 / 3, 'c': 1 / 3}).values()) == 7
    cfg = small(initial_strategy='mezcla', initial_mix={'nash': 0.3, 'aleatoria': 0.7})
    labels = Counter(a.label for a in Population(cfg).agents)
    assert labels == {'nash': 3, 'aleatoria': 7}


def test_custom_label():
    pop = Population(small(initial_strategy='nash', label='semilla'))
    assert {a.label for a in pop.agents} == {'semilla'}


def test_population_does_not_disturb_other_ids():
    agent_module.reset_ids(1000)
    Population(small())
    assert next(agent_module._id_counter) == 1000


def test_streams_are_independent():
    a, b = make_streams(1), make_streams(1)
    a['mutation'].random()  # consumir un flujo no altera los demás
    assert a['pairing'].random() == b['pairing'].random()
    assert make_streams(1)['cards'].random() != make_streams(2)['cards'].random()


# ------------------------------------------------------------------ jugar
def test_pairing_with_odd_population_rests_one_at_random():
    pop = Population(small(n_agents=9))
    resting = set()
    for _ in range(40):
        pairs, rest = pop.pairings()
        ids = [x.id for p in pairs for x in p] + [rest.id]
        assert sorted(ids) == sorted(a.id for a in pop.agents)  # todos, una sola vez
        resting.add(rest.id)
    assert len(resting) > 3  # no descansa siempre el mismo


def test_even_population_nobody_rests():
    pairs, rest = Population(small()).pairings()
    assert rest is None and len(pairs) == 5


def test_play_round_is_zero_sum_and_counts_hands():
    pop = Population(small(n_agents=9))
    before = pop.living_money()
    info = pop.play_round()
    assert pop.living_money() == before
    assert info['pairs'] == 4 and info['hands'] == 4 * 10 and info['resting_id'] is not None
    rested = next(a for a in pop.agents if a.id == info['resting_id'])
    assert rested.money == 20


def test_match_stops_when_someone_cannot_cover_a_hand():
    pop = Population(small(n_agents=2))
    a, b = pop.agents
    a.money, b.money = MAX_LOSS_PER_HAND, 100
    for _ in range(50):
        hands, stopped = pop.play_match(a, b)
        assert a.money >= 0 and b.money >= 0
        if stopped:
            assert a.money < MAX_LOSS_PER_HAND
            break
    assert a.money + b.money == MAX_LOSS_PER_HAND + 100


def test_step_runs_and_conserves_money():
    pop = Population(small())
    for _ in range(5):
        row = pop.step()
        assert row['total_money'] == pop.initial_total
    assert pop.round == 5


def test_run_until_n_rounds():
    pop = Population(small(n_rounds=7)).run()
    assert pop.round == 7 and pop.end_reason == END_COMPLETED
    assert [r['round'] for r in pop.history] == list(range(8))
    with pytest.raises(RuntimeError):
        pop.step()


def test_conservation_violation_is_detected():
    pop = Population(small())
    pop.agents[0].money += 1  # dinero creado de la nada
    with pytest.raises(ConservationError):
        pop.step()


def test_conservation_check_can_be_disabled():
    pop = Population(small(check_conservation=False))
    pop.agents[0].money += 1
    pop.step()

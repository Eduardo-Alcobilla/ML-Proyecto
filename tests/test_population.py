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


# ------------------------------------------------------------------ selección
from population import END_EXPLOSION, END_EXTINCT, END_SINGLE  # noqa: E402


def set_money(pop, values):
    for a, m in zip(pop.agents, values):
        a.money = m
    # el total cambia a mano en estos tests: se fija el nuevo invariante
    pop.initial_total = pop.total_money()


def test_division_rule_parent_disappears():
    pop = Population(small(n_agents=4))
    set_money(pop, [40, 20, 20, 20])
    parent = pop.agents[0]
    info = pop.review()
    assert info['divisions'] == 1 and info['births'] == 2 and info['deaths'] == 0
    assert not parent.alive and parent.money == 0 and parent not in pop.agents
    kids = [a for a in pop.agents if a.parent_id == parent.id]
    assert len(kids) == 2 and sum(k.money for k in kids) == 40
    assert all(k.generation == 1 and k.label == parent.label for k in kids)
    assert [k.id for k in kids] == [5, 6] and pop.next_id == 7
    assert all(pop.birth_round[k.id] == pop.round for k in kids)
    assert parent.id not in pop.birth_round
    pop.check_conservation()


def test_newborn_with_huge_money_divides_only_once_per_review():
    pop = Population(small(n_agents=2))
    set_money(pop, [400, 20])
    pop.review()
    assert len(pop.agents) == 3 and sorted(a.money for a in pop.agents) == [20, 200, 200]


def test_death_rule_threshold_and_insolvency():
    pop = Population(small(n_agents=5, death_threshold=3, divide_threshold=40))
    set_money(pop, [3, 4, 20, 20, 20])  # 3 <= umbral: muere; 4 sobrevive
    info = pop.review()
    assert info['deaths'] == 1 and len(pop.agents) == 4
    pop2 = Population(small(n_agents=3))
    set_money(pop2, [1, 0, 20])  # 1 < pérdida máxima: insolvente; 0 <= umbral
    assert pop2.review()['deaths'] == 2


def test_dead_money_redistribute_integer_is_exact():
    pop = Population(small(n_agents=4))
    set_money(pop, [1, 10, 10, 10])
    pop.review()
    assert pop.bank == 0 and pop.living_money() == 31
    assert sorted(a.money for a in pop.agents) == [10, 10, 11]
    pop.check_conservation()
    pop = Population(small(n_agents=4, death_threshold=4, divide_threshold=40))
    set_money(pop, [4, 10, 10, 10])  # 4 fichas entre 3: 1 cada uno + 1 al azar
    pop.review()
    assert sorted(a.money for a in pop.agents) == [11, 11, 12]


def test_dead_money_bank_policy():
    pop = Population(small(n_agents=3, dead_money_policy='bank'))
    set_money(pop, [1, 10, 10])
    pop.review()
    assert pop.bank == 1 and pop.living_money() == 20
    pop.check_conservation()


def test_decimal_money_redistribution_conserves_within_tolerance():
    cfg = small(n_agents=4, initial_money=20.0, divide_threshold=40.0, death_threshold=1.5)
    pop = Population(cfg)
    set_money(pop, [1.25, 10.0, 10.0, 10.0])
    pop.review()
    assert pop.living_money() == pytest.approx(31.25)
    pop.check_conservation()
    pop.run()


def test_extinction_is_a_clean_end():
    pop = Population(small(n_agents=2))
    set_money(pop, [1, 1])
    row = pop.step()
    assert pop.end_reason == END_EXTINCT and row['size'] == 0 and row['end_reason'] == 'extinct'
    assert pop.bank == 2  # sin vivos, 'redistribute' manda el dinero al banco
    pop.check_conservation()
    assert pop.run() is pop  # no falla: simplemente ya terminó


def test_single_survivor_ends_cleanly():
    pop = Population(small(n_agents=3))
    set_money(pop, [1, 1, 20])
    pop.step()
    assert pop.end_reason == END_SINGLE and len(pop.agents) == 1


def test_free_population_aborts_on_explosion():
    pop = Population(small(n_agents=4, max_population=5))
    set_money(pop, [40, 40, 20, 20])
    pop.review()  # solo la revisión, para controlar el dinero exacto
    assert pop.end_reason == END_EXPLOSION and len(pop.agents) == 6
    with pytest.raises(RuntimeError):
        pop.step()  # la ejecución abortada no continúa
    pop.check_conservation()


@pytest.mark.parametrize('cap_policy', ['poorest', 'random'])
def test_capped_population(cap_policy):
    pop = Population(small(n_agents=4, max_population=4, population_policy='capped',
                           cap_policy=cap_policy))
    set_money(pop, [40, 40, 20, 10])  # 2 divisiones -> 6 agentes; tope 4 -> 2 eliminados
    info = pop.review()
    assert len(pop.agents) == 4 and info['culled'] == 2 and pop.end_reason is None
    if cap_policy == 'poorest':
        # se eliminan el de 10 y, entre los de 20, el de id menor (el superviviente id 3)
        assert {a.id for a in pop.agents} == {5, 6, 7, 8}
        assert info['released_money'] == 30
    assert pop.living_money() == 110 and pop.bank == 0  # el dinero vuelve a los vivos
    pop.check_conservation()


def test_capped_poorest_tiebreak_by_id_and_bank_policy():
    pop = Population(small(n_agents=4, max_population=4, population_policy='capped',
                           dead_money_policy='bank'))
    set_money(pop, [40, 5, 5, 20])
    a1, a2, a3, a4 = pop.agents
    pop.review()
    assert a2 not in pop.agents and a3 in pop.agents  # empate a 5: cae el id menor
    assert pop.bank == 5 and len(pop.agents) == 4
    pop.check_conservation()


def test_long_runs_conserve_money_every_round():
    for cfg in (small(n_rounds=60), small(n_rounds=60, dead_money_policy='bank'),
                small(n_rounds=60, population_policy='capped', max_population=12),
                small(n_rounds=60, population_policy='capped', max_population=12,
                      cap_policy='random', divide_threshold=30)):
        pop = Population(cfg).run()
        assert all(r['total_money'] == pop.initial_total for r in pop.history)
        assert all(a.money >= 0 for a in pop.agents)
        assert len(pop.agents) <= cfg.max_population
        assert sum(r['births'] for r in pop.history) > 0

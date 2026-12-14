import random

import numpy as np
import pytest

import puente_kuhn as an
import cualitativo
import errores
import evaluacion as ev
from agent import Agent, Strategy
from baselines import CallingStation, HeuristicAgent
import metrics
from config import Config
from control import PoblacionControl
from population import Population


def test_nash_tiene_explotabilidad_cero():
    assert an.explotabilidad(an.nash_agente()) == pytest.approx(0, abs=1e-9)


def test_explotabilidad_de_referencias():
    assert an.explotabilidad(Agent(Strategy.from_baseline(CallingStation()))) == pytest.approx(1 / 3)
    assert an.explotabilidad(Agent(Strategy.from_baseline(HeuristicAgent()))) == pytest.approx(1 / 6)


def test_explotabilidad_por_asiento_suma_la_media():
    ag = Agent(Strategy.random(rng=random.Random(1)))
    a0, a1 = an.explotabilidad_por_asiento(ag)
    assert an.explotabilidad(ag) == pytest.approx((a0 + a1) / 2)
    assert a0 >= -1e-9 and a1 >= -1e-9


def test_ganancia_exacta_conocida_y_antisimetrica():
    h, c, n = HeuristicAgent(), CallingStation(), an.nash_agente()
    assert an.ganancia_exacta(h, c) == pytest.approx(1 / 3)
    assert an.ganancia_exacta(c, h) == pytest.approx(-1 / 3)
    assert an.ganancia_exacta(h, n) == pytest.approx(0, abs=1e-9)
    assert an.ganancia_exacta(n, n) == pytest.approx(0, abs=1e-9)


def test_simulacion_coincide_con_el_valor_exacto():
    h, c = HeuristicAgent(), CallingStation()
    mc = ev.ganancia_duplicada(h, c, an.jugar_mano_pareada, n_pares=3000, semilla=3, pareada=True).mean()
    assert mc == pytest.approx(an.ganancia_exacta(h, c), abs=0.03)


def test_intervalo_de_confianza_contiene_la_media():
    m, lo, hi = ev.intervalo_confianza(np.random.default_rng(0).normal(1, 1, 500))
    assert lo < m < hi


def test_contar_ciclos_piedra_papel_tijera():
    rps = np.array([[0, 1, -1], [-1, 0, 1], [1, -1, 0]], float)
    assert ev.contar_ciclos(rps) == (1, 1, 1.0)


def test_narrar_historiales():
    assert cualitativo.narrar('bp') == 'apuesta, se retira'
    assert cualitativo.narrar('pbb') == 'pasa, apuesta, iguala'


def test_deteccion_de_faroles():
    base = {'asiento_a': 0, 'ganancia_a': 1.0}
    assert cualitativo.tipo_farol({**base, 'cartas': ('J', 'K'), 'historial': 'bp'}) == 'exitoso'
    assert cualitativo.tipo_farol({**base, 'cartas': ('J', 'K'), 'historial': 'bb'}) == 'fallido'
    assert cualitativo.tipo_farol({**base, 'cartas': ('K', 'J'), 'historial': 'bp'}) is None
    assert cualitativo.tipo_farol({'asiento_a': 1, 'ganancia_a': 1.0, 'cartas': ('K', 'J'),
                                   'historial': 'pbp'}) == 'exitoso'
    assert cualitativo.tipo_farol({'asiento_a': 1, 'ganancia_a': 1.0, 'cartas': ('K', 'J'),
                                   'historial': 'pp'}) is None


def test_estadisticas_de_faroles_son_coherentes():
    manos = cualitativo.registrar_manos(an.nash_agente(), HeuristicAgent(), n_pares=400, semilla=1)
    e = cualitativo.estadisticas_faroles(manos)
    assert e['manos'] == 800 and 0 < e['faroles'] < 800 and 0 <= e['exitosos'] <= 1


def test_errores_y_informe(tmp_path):
    pob = Population(Config(n_agents=12, n_rounds=20, seed=2)).run()
    r = errores.analizar(pob, str(tmp_path), nombre=lambda n: str(tmp_path / n))
    assert set(r['diferencias']) == set(an.ESTADOS)
    assert 0 <= r['proporcion_ciclos'] <= 1
    ruta = cualitativo.informe_markdown(pob, str(tmp_path / 'ejemplos.md'), k=1, n_pares=100)
    assert 'Explotabilidad' in open(ruta).read()
    assert (tmp_path / 'errores_diferencias_nash.png').exists()


def test_explotabilidad_coincide_con_la_de_la_parte_3():
    for ag in (an.nash_agente(), Agent(Strategy.random(rng=random.Random(4))),
               Agent(Strategy.from_baseline(HeuristicAgent()))):
        assert an.explotabilidad(ag) == pytest.approx(metrics.exploitability(ag.strategy))


def test_par_de_manos_conserva_la_carta_y_es_suma_cero():
    a, b = Agent(Strategy.random(rng=random.Random(1))), Agent(Strategy.random(rng=random.Random(2)))
    ga, gb = an.jugar_mano_pareada(a, b, 7)
    assert ga + gb == pytest.approx(0)
    assert an.jugar_mano_pareada(a, b, 7) == (ga, gb)          # determinista con la semilla


def test_control_conserva_el_dinero_y_no_mejora_como_la_seleccion():
    cfg = Config(n_agents=20, n_rounds=60, seed=5, population_policy='capped', max_population=60)
    ctrl = PoblacionControl(cfg).run()
    ctrl.check_conservation()
    assert ctrl.living_money() + ctrl.bank == ctrl.initial_total


def test_control_cambia_quien_sobrevive_pero_no_el_dinero_total():
    cfg = Config(n_agents=10, n_rounds=1, seed=3)
    pob, ctrl = Population(cfg), PoblacionControl(cfg)
    pob.step(); ctrl.step()
    assert pob.total_money() == ctrl.total_money()


# --------------------------------------------------------------- métricas adicionales exactas
import metricas_extra as mx


def test_ganancia_por_carta_promedia_la_ganancia_exacta():
    ag = Agent(Strategy.random(rng=random.Random(3)))
    rival = HeuristicAgent()
    por_carta = mx.ganancia_por_carta(ag, rival)
    assert np.mean(list(por_carta.values())) == pytest.approx(an.ganancia_exacta(ag, rival))


def test_ganancia_por_carta_nash_contra_nash_es_cero_en_media():
    n = an.nash_agente()
    por_carta = mx.ganancia_por_carta(n, n)
    assert np.mean(list(por_carta.values())) == pytest.approx(0, abs=1e-9)
    assert por_carta["K"] > 0 > por_carta["J"]


def test_manos_ganadas_suman_uno_y_coinciden_con_simulacion():
    a = Agent(Strategy.random(rng=random.Random(5)))
    b = an.como_agente(CallingStation())
    assert mx.porcentaje_manos_ganadas(a, b) + mx.porcentaje_manos_ganadas(b, a) == pytest.approx(1)
    from environment import CARDS, play_hand
    rng, ganadas, total = random.Random(11), 0, 0
    for _ in range(20000):
        c = tuple(rng.sample(CARDS, 2))
        (ga, _), _ = play_hand((a, b), c, rng)
        (_, ga2), _ = play_hand((b, a), c[::-1], rng)
        ganadas += (ga > 0) + (ga2 > 0)
        total += 2
    assert ganadas / total == pytest.approx(mx.porcentaje_manos_ganadas(a, b), abs=0.02)


def test_tasa_de_farol_de_referencias():
    assert mx.tasa_farol(an.nash_agente()) == pytest.approx((1 / 3, 1 / 3))
    assert mx.tasa_farol(CallingStation()) == pytest.approx((0.0, 0.0))

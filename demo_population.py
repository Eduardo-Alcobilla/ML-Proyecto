"""Demo de la Parte 3: una población mixta evoluciona durante 400 rondas.

Muestra el tamaño, la diversidad, cuántos descendientes de cada origen siguen vivos y
la explotabilidad de la estrategia media (0 = equilibrio de Nash). No escribe archivos;
para un experimento registrado en runs/ usa run_experiments.py.
"""
import json

import metrics
from agent import Strategy
from baselines import HeuristicAgent
from config import Config
from population import Population

if __name__ == '__main__':
    cfg = Config(name='demo', seed=1, n_agents=24, n_rounds=400, eval_every=50,
                 initial_strategy='mezcla',
                 initial_mix={'aleatoria': 1 / 3, 'heuristico': 1 / 3, 'nash': 1 / 3})
    pop = Population(cfg)
    print(f"{'ronda':>5} {'tamaño':>6} {'nac.':>5} {'muertes':>7} {'diversidad':>10} "
          f"{'gen. media':>10} {'explot. media':>13}  descendientes vivos por origen")

    def show(p):
        r = p.history[-1]
        if r['mean_exploit'] is None:
            return
        births = sum(x['births'] for x in p.history[-cfg.eval_every:]) if r['round'] else 0
        deaths = sum(x['deaths'] for x in p.history[-cfg.eval_every:]) if r['round'] else 0
        labels = ', '.join(f'{k} {v}' for k, v in json.loads(r['labels']).items())
        print(f"{r['round']:>5} {r['size']:>6} {births:>5} {deaths:>7} {r['diversity']:>10.3f} "
              f"{r['mean_generation']:>10.1f} {r['mean_exploit']:>13.3f}  {labels}")

    show(pop)
    pop.run(on_round=show)
    print(f'\nFin: {pop.end_reason}; régimen: {pop.regime()[0]}; '
          f'vivos + banco = {pop.total_money()} (al empezar {pop.initial_total})')

    mean = metrics.mean_strategy(a.strategy for a in pop.agents)
    print('\nEstrategia media final:')
    print(mean.table())
    print('\nEquilibrio de Nash de referencia (alfa = 1/3):')
    print(Strategy.from_nash().table())
    print(f'\nDistancia a ese Nash: {metrics.nash_distance(mean):.3f}; '
          f'explotabilidad: {metrics.exploitability(mean):.3f} '
          f'(heurístico {metrics.exploitability(Strategy.from_baseline(HeuristicAgent())):.3f}, Nash 0)')

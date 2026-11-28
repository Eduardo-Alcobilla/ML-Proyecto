# EvoPoker — Entorno y baselines (Kuhn Poker)

Implementación propia, sin dependencias para el motor. Dos jugadores, tres cartas J/Q/K, ante de 1 ficha y una única apuesta fija de 1 ficha. No implementa Texas Hold'em ni Leduc.

## Instalación y ejecución

```bash
python -m pip install -r requirements.txt
python demo.py
python -m pytest -q
```

## API

```python
from environment import play_hand, paired_match
from baselines import RandomAgent, HeuristicAgent

rewards, state = play_hand((RandomAgent(), HeuristicAgent()))
print(rewards, state.history, state.pot)
print(paired_match(RandomAgent(), HeuristicAgent(), n_pairs=5000, seed=42))
```

El método `act(obs, rng)` recibe **solo** la carta propia y el historial público, no la carta del rival. `legal_actions` contiene las opciones legales. El método `step` rechaza movimientos ilegales. `payoff` devuelve ganancias **netas**, de suma cero.

Las manos emparejadas invierten los asientos y también el orden de las cartas, de modo que cada agente conserva su carta al cambiar de asiento. Esto controla parte de la varianza, aunque no garantiza independencia estadística ni elimina todo el azar.

`nash_equilibrium()` devuelve dos agentes distintos: el primero es para asiento 0 y el segundo para asiento 1. No deben intercambiarse sin adaptar sus políticas. Son una estrategia de referencia, no una implementación de CFR.

## Integración con el algoritmo genético

El compañero puede crear `PolicyAgent({(card, history): probability, ...})`, con `card in JQK`, `history in ('','p','b','pb')`. Solo son relevantes las seis claves de cada asiento que se pueden alcanzar en ese asiento; las restantes se ignoran. Para evitar sobreajuste, evaluar también contra rivales y repartos no usados durante el entrenamiento.

## Fuentes

- H. W. Kuhn, *A Simplified Two-Person Poker* (1950/1951): https://sites.math.rutgers.edu/~zeilberg/akherim/PokerPapers/Kuhn1951.pdf
- Google DeepMind, OpenSpiel, implementación Python: https://github.com/google-deepmind/open_spiel/blob/master/open_spiel/python/games/kuhn_poker.py
- OpenSpiel docs: https://openspiel.readthedocs.io/en/latest/

Código de este paquete escrito de forma independiente para el proyecto.

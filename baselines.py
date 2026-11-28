"""Baselines independientes del entorno: no acceden a la carta rival."""
from dataclasses import dataclass

class RandomAgent:
    def act(self, obs, rng):
        return rng.choice(obs.legal_actions)

class CallingStation:
    """Nunca apuesta primero; siempre iguala cuando corresponde."""
    def act(self, obs, rng):
        return 'call' if 'call' in obs.legal_actions else 'check'

class HeuristicAgent:
    """K apuesta/iguala, Q pasa/iguala, J pasa/se retira."""
    def act(self, obs, rng):
        if 'call' in obs.legal_actions:
            return 'fold' if obs.card == 'J' else 'call'
        return 'bet' if obs.card == 'K' else 'check'

@dataclass
class PolicyAgent:
    """Estrategia tabular: probabilidades de 'bet' o 'call' por (carta,historial).
    El historial público puede ser '', 'p', 'b', 'pb'.
    """
    probabilities: dict

    def act(self, obs, rng):
        p = self.probabilities[(obs.card, obs.history)]
        if not 0 <= p <= 1:
            raise ValueError('Probabilidad fuera de [0,1]')
        return ('bet' if rng.random() < p else 'check') if 'bet' in obs.legal_actions else ('call' if rng.random() < p else 'fold')


def nash_equilibrium():
    """Un equilibrio de Nash de Kuhn poker (familia parametrizada, alfa=1/3).
    Política por jugador/asiento, pues el equilibrio es asimétrico.
    Fuente: Kuhn (1950/1951); puede verificarse con best response.
    """
    p0 = {(c, h): 0.0 for c in 'JQK' for h in ('', 'p', 'b', 'pb')}
    p1 = dict(p0)
    # Primer jugador: bet J 1/3, Q 0, K 1; call tras check-bet: J 0, Q 2/3, K 1
    for c, bet, call in [('J', 1/3, 0), ('Q', 0, 2/3), ('K', 1, 1)]:
        p0[(c, '')] = bet
        p0[(c, 'pb')] = call
    # Segundo jugador: ante apuesta del primero: J 0, Q 1/3, K 1
    # Tras check del primero: J 1/3, Q 0, K 1
    for c, bet, call in [('J', 1/3, 0), ('Q', 0, 1/3), ('K', 1, 1)]:
        p1[(c, 'p')] = bet
        p1[(c, 'b')] = call
    return PolicyAgent(p0), PolicyAgent(p1)

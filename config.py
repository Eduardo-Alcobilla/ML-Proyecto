"""Configuración centralizada de una simulación de población (Parte 3).

Todos los hiperparámetros viven en `Config`, un dataclass inmutable que se valida al
construirse, se serializa a JSON sin pérdidas y admite variantes con `replace(...)`.
El resto del código no debe contener números mágicos: si algo es ajustable, está aquí.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from dataclasses import dataclass, field

from agent import StateSpace
from environment import KuhnPoker

# Pérdida máxima de un jugador en una mano: sus aportaciones nunca superan su stack inicial
# (ante 1 + apuesta 1). Se deriva del entorno, no se fija a mano.
MAX_LOSS_PER_HAND = KuhnPoker(('J', 'Q')).initial_stack

INITIAL_STRATEGIES = ('aleatoria', 'uniforme', 'heuristico', 'siempre_iguala', 'nash', 'mezcla')
POPULATION_POLICIES = ('free', 'capped')
CAP_POLICIES = ('poorest', 'random')
DEAD_MONEY_POLICIES = ('redistribute', 'bank')
# Estrategias iniciales que solo existen en el espacio 'fine' (una categoría por carta).
FINE_ONLY = ('heuristico', 'siempre_iguala', 'nash')


class ConfigError(ValueError):
    """Error de validación de la configuración, con un mensaje que nombra el campo."""


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


@dataclass(frozen=True)
class Config:
    # --- identificación y reproducibilidad
    name: str = 'base'
    seed: int = 0

    # --- población inicial
    n_agents: int = 20
    initial_money: int | float = 20  # int -> economía entera exacta; float -> decimal
    initial_strategy: str = 'aleatoria'
    initial_mix: dict = field(default_factory=dict)  # solo con 'mezcla': {estrategia: fracción}
    label: str = ''  # etiqueta de origen; vacía -> nombre de la estrategia inicial
    state_space: str = 'fine'

    # --- selección
    divide_threshold: int | float = 40
    death_threshold: int | float = 0
    dead_money_policy: str = 'redistribute'

    # --- mutación y división (parámetros de Agent.divide)
    sigma: float = 0.05
    rate: float = 1.0
    min_prob: float = 0.0
    split: float = 0.5

    # --- juego
    hands_per_review: int = 20  # manos por pareja entre revisiones; par (manos emparejadas)
    n_rounds: int = 200

    # --- tamaño de población
    population_policy: str = 'free'
    max_population: int = 500  # 'free': aborto controlado al superarlo; 'capped': tope
    cap_policy: str = 'poorest'

    # --- comprobaciones y métricas
    check_conservation: bool = True
    conservation_tol: float = 1e-9  # solo se usa con dinero decimal; el entero es exacto
    diversity_max_pairs: int = 2000  # por encima, la diversidad se estima con pares al azar
    eval_every: int = 10  # 0 -> solo al principio y al final
    eval_pairs: int = 250  # pares de manos por baseline en cada evaluación
    checkpoint_every: int = 50  # 0 -> sin checkpoints intermedios

    # --- detección de régimen (ver metrics.detect_regime)
    regime_window: float = 0.5  # fracción final de la ejecución que se analiza
    regime_growth_tol: float = 0.2  # cambio relativo de tamaño que cuenta como tendencia
    regime_osc_tol: float = 0.1  # coef. de variación de los residuos para oscilación
    regime_min_crossings: int = 4  # cruces de la tendencia exigidos para oscilación
    regime_trend_r2: float = 0.5  # R² mínimo de la recta para hablar de tendencia

    # ------------------------------------------------------------------ validación
    def __post_init__(self):
        if not isinstance(self.initial_mix, dict):
            raise ConfigError('initial_mix debe ser un diccionario {estrategia: fracción}')
        # Normaliza a dict ordenado (y sin alias externos) sin romper la inmutabilidad.
        object.__setattr__(self, 'initial_mix', dict(sorted(self.initial_mix.items())))
        self._validate()

    def _validate(self):
        def need(cond, msg):
            if not cond:
                raise ConfigError(msg)

        need(isinstance(self.name, str) and self.name, 'name debe ser un texto no vacío')
        need(isinstance(self.seed, int) and not isinstance(self.seed, bool),
             'seed debe ser un entero')
        need(isinstance(self.n_agents, int) and self.n_agents >= 2,
             'n_agents debe ser un entero >= 2 (hacen falta parejas)')
        for f in ('initial_money', 'divide_threshold', 'death_threshold'):
            need(_is_number(getattr(self, f)), f'{f} debe ser un número finito')
        need(self.state_space in StateSpace.PRESETS,
             f'state_space debe ser uno de {tuple(StateSpace.PRESETS)}')
        need(self.initial_strategy in INITIAL_STRATEGIES,
             f'initial_strategy debe ser uno de {INITIAL_STRATEGIES}')
        if self.initial_strategy == 'mezcla':
            need(self.initial_mix, "con initial_strategy='mezcla' hay que dar initial_mix")
            for k, v in self.initial_mix.items():
                need(k in INITIAL_STRATEGIES and k != 'mezcla',
                     f'initial_mix: estrategia desconocida {k!r}')
                need(_is_number(v) and v > 0, f'initial_mix[{k!r}] debe ser > 0')
            need(abs(sum(self.initial_mix.values()) - 1) < 1e-9,
                 'las fracciones de initial_mix deben sumar 1')
            need(not self.label, "label no se usa con 'mezcla' (cada parte toma su nombre)")
        else:
            need(not self.initial_mix, "initial_mix solo se usa con initial_strategy='mezcla'")
        used = self.initial_mix if self.initial_strategy == 'mezcla' else [self.initial_strategy]
        if self.state_space != 'fine':
            bad = [s for s in used if s in FINE_ONLY]
            need(not bad, f"las estrategias {bad} requieren state_space='fine'")

        need(isinstance(self.sigma, (int, float)) and self.sigma >= 0, 'sigma debe ser >= 0')
        need(isinstance(self.rate, (int, float)) and 0 <= self.rate <= 1,
             'rate debe estar en [0, 1]')
        need(isinstance(self.min_prob, (int, float)) and 0 <= self.min_prob < 0.5,
             'min_prob debe estar en [0, 0.5) (dos acciones legales por estado)')
        need(isinstance(self.split, (int, float)) and 0 < self.split < 1,
             'split debe estar en (0, 1): con 0 o 1 un hijo nace sin dinero')

        need(isinstance(self.hands_per_review, int) and self.hands_per_review >= 2
             and self.hands_per_review % 2 == 0,
             'hands_per_review debe ser un entero par >= 2 (se juegan manos emparejadas)')
        need(isinstance(self.n_rounds, int) and self.n_rounds >= 1, 'n_rounds debe ser >= 1')

        need(self.population_policy in POPULATION_POLICIES,
             f'population_policy debe ser uno de {POPULATION_POLICIES}')
        need(self.cap_policy in CAP_POLICIES, f'cap_policy debe ser uno de {CAP_POLICIES}')
        need(self.dead_money_policy in DEAD_MONEY_POLICIES,
             f'dead_money_policy debe ser uno de {DEAD_MONEY_POLICIES}')
        need(isinstance(self.max_population, int) and self.max_population >= 2,
             'max_population debe ser un entero >= 2')
        need(self.n_agents <= self.max_population,
             f'n_agents ({self.n_agents}) supera max_population ({self.max_population})')

        for f in ('diversity_max_pairs', 'eval_pairs'):
            need(isinstance(getattr(self, f), int) and getattr(self, f) >= 1, f'{f} debe ser >= 1')
        for f in ('eval_every', 'checkpoint_every', 'regime_min_crossings'):
            need(isinstance(getattr(self, f), int) and getattr(self, f) >= 0, f'{f} debe ser >= 0')
        need(isinstance(self.check_conservation, bool), 'check_conservation debe ser booleano')
        need(_is_number(self.conservation_tol) and self.conservation_tol >= 0,
             'conservation_tol debe ser >= 0')
        need(_is_number(self.regime_window) and 0 < self.regime_window <= 1,
             'regime_window debe estar en (0, 1]')
        need(_is_number(self.regime_trend_r2) and 0 <= self.regime_trend_r2 <= 1,
             'regime_trend_r2 debe estar en [0, 1]')
        for f in ('regime_growth_tol', 'regime_osc_tol'):
            need(_is_number(getattr(self, f)) and getattr(self, f) > 0, f'{f} debe ser > 0')

        # --- coherencia de umbrales y dinero
        need(self.divide_threshold > self.death_threshold,
             f'divide_threshold ({self.divide_threshold}) debe ser mayor que '
             f'death_threshold ({self.death_threshold}); si no, un agente podría '
             'cumplir ambas condiciones a la vez')
        need(self.survives(self.initial_money),
             f'initial_money ({self.initial_money}) haría morir a todos en la primera '
             f'revisión: debe ser > death_threshold y >= {MAX_LOSS_PER_HAND} '
             '(pérdida máxima de una mano)')
        poorest_child = self.poorest_child_at_threshold()
        need(self.survives(poorest_child),
             f'divide_threshold ({self.divide_threshold}) está demasiado cerca de '
             f'death_threshold ({self.death_threshold}): con split={self.split} el hijo '
             f'más pobre recibiría {poorest_child} y moriría en la siguiente revisión')

    # ------------------------------------------------------------------ utilidades
    @property
    def integer_money(self):
        """True si la economía es entera (exacta); lo decide el tipo de initial_money."""
        return isinstance(self.initial_money, int)

    def survives(self, money):
        """Regla de supervivencia de la revisión (sin contar la división)."""
        return money > self.death_threshold and money >= MAX_LOSS_PER_HAND

    def poorest_child_at_threshold(self):
        """Dinero del hijo más pobre si un agente se divide justo al alcanzar el umbral."""
        if self.integer_money:
            m = math.ceil(self.divide_threshold)
            first = math.floor(m * self.split)
            return min(first, m - first)
        m = float(self.divide_threshold)
        return min(m * self.split, m - m * self.split)

    def replace(self, **changes):
        """Variante de la configuración (se vuelve a validar)."""
        unknown = set(changes) - {f.name for f in dataclasses.fields(self)}
        if unknown:
            raise ConfigError(f'campos desconocidos: {sorted(unknown)}')
        return dataclasses.replace(self, **changes)

    def to_dict(self):
        return {f.name: getattr(self, f.name) for f in dataclasses.fields(self)}

    @classmethod
    def from_dict(cls, data):
        unknown = set(data) - {f.name for f in dataclasses.fields(cls)}
        if unknown:
            raise ConfigError(f'campos desconocidos en la configuración: {sorted(unknown)}')
        return cls(**data)

    def to_json(self):
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)

    @classmethod
    def from_json(cls, text):
        return cls.from_dict(json.loads(text))

    def save(self, path):
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(self.to_json() + '\n')

    @classmethod
    def load(cls, path):
        with open(path, encoding='utf-8') as fh:
            return cls.from_json(fh.read())

    def diff(self, base=None):
        """Campos que difieren de `base` (por defecto, de Config())."""
        base = base or Config()
        return {k: v for k, v in self.to_dict().items() if base.to_dict()[k] != v}

    def digest(self, exclude=('name', 'seed')):
        """Hash corto de la configuración (sin nombre ni semilla, para agrupar réplicas)."""
        d = {k: v for k, v in self.to_dict().items() if k not in exclude}
        return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:8]

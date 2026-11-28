"""Parte 4: ejemplos cualitativos (Paso 6 de la guía): manos concretas, faroles y estrategias.

Un farol en Kuhn es apostar con la J (la carta más baja). Aquí solo hay una apuesta de apertura,
así que se identifica directamente a partir del historial:
  * asiento 0 abre con apuesta ('b...') teniendo la J;
  * asiento 1 apuesta tras el paso del asiento 0 ('pb...') teniendo la J.
El farol sale bien si el rival se retira (el historial acaba en 'bp' o 'pbp').
"""
import random

import matplotlib.pyplot as plt
import numpy as np

import puente_kuhn as an
from agent import Agent
from environment import play_hand


def narrar(historial):
    """Traduce un historial ('pbb'...) a palabras: 'pasa, apuesta, iguala'."""
    palabras, apuesta = [], False
    for ch in historial:
        if ch == 'p':
            palabras.append('se retira' if apuesta else 'pasa')
        else:
            palabras.append('iguala' if apuesta else 'apuesta')
            apuesta = True
    return ', '.join(palabras)


def registrar_manos(a, b, n_pares=500, semilla=0):
    """Juega n_pares x 2 manos entre a y b (asientos alternados) y devuelve un registro por
    mano con las cartas, el historial y la ganancia de `a`."""
    rng = random.Random(semilla)
    manos = []
    for _ in range(n_pares):
        for asiento_a in (0, 1):
            pareja = (a, b) if asiento_a == 0 else (b, a)
            ganancias, estado = play_hand(pareja, rng=rng)
            manos.append({'asiento_a': asiento_a, 'cartas': estado.cards,
                          'historial': estado.history, 'ganancia_a': ganancias[asiento_a]})
    return manos


def tipo_farol(m):
    """None si `a` no hizo un farol; 'exitoso' si el rival se retiró y 'fallido' si igualó."""
    s, h, carta = m['asiento_a'], m['historial'], m['cartas'][m['asiento_a']]
    abre = h.startswith('b') if s == 0 else h.startswith('pb')
    if carta != 'J' or not abre:
        return None
    return 'exitoso' if h.endswith('p') else 'fallido'


def estadisticas_faroles(manos):
    """Cuántos faroles hizo `a`, cuántos salieron bien y cuánto ganó de media con ellos."""
    faroles = [m for m in manos if tipo_farol(m)]
    if not faroles:
        return {'manos': len(manos), 'faroles': 0, 'frecuencia': 0.0, 'exitosos': 0.0, 'ganancia_media': 0.0}
    return {'manos': len(manos), 'faroles': len(faroles), 'frecuencia': len(faroles) / len(manos),
            'exitosos': sum(tipo_farol(m) == 'exitoso' for m in faroles) / len(faroles),
            'ganancia_media': float(np.mean([m['ganancia_a'] for m in faroles]))}


def tasas_clave(agente):
    """Probabilidades que definen el estilo de juego: P(apostar con J / Q / K al abrir),
    P(igualar con Q y K ante una apuesta tras pasar)."""
    p = an.estrategia_vectores(agente)
    return {'apuesta con J (farol)': p[('J', '')][1], 'apuesta con Q': p[('Q', '')][1],
            'apuesta con K': p[('K', '')][1], 'iguala con Q tras pasar': p[('Q', 'pb')][1],
            'iguala con J ante apuesta': p[('J', 'b')][1]}


def _ejemplo(manos, condicion):
    return next((m for m in manos if condicion(m)), None)


def _mano_a_texto(m):
    c0, c1 = m['cartas']
    return (f"asiento 0 con {c0}, asiento 1 con {c1}: {narrar(m['historial'])}. "
            f"Resultado para el agente (asiento {m['asiento_a']}): {m['ganancia_a']:+.0f} fichas.")


def informe_markdown(pob, ruta, k=3, n_pares=2000, semilla=0):
    """Escribe un informe con las estrategias de los k agentes más ricos, sus faroles contra
    Nash y el heurístico y manos de ejemplo. Son datos y ejemplos para que los comentéis vosotros."""
    ricos = sorted(pob.agents, key=lambda a: a.money, reverse=True)[:k]
    rivales = {'Nash': an.nash_agente(), 'heurístico': an.como_agente(an.baselines()['heurístico'])}
    nash = an.nash_agente()
    t_nash = tasas_clave(nash)
    lineas = ['# Ejemplos cualitativos', '',
              'Referencia (Nash, alfa = 1/3): ' + ', '.join(f'{k_}: {v:.2f}' for k_, v in t_nash.items()), '']
    for i, ag in enumerate(ricos, 1):
        lineas += [f'## Agente {i}: id {ag.id}, generación {ag.generation}, dinero {ag.money}, '
                   f'origen {ag.label}', '',
                   f'Explotabilidad: {an.explotabilidad(ag):.3f} fichas/mano', '',
                   'Tasas clave: ' + ', '.join(f'{k_}: {v:.2f}' for k_, v in tasas_clave(ag).items()), '',
                   '```', ag.strategy.table(), '```', '']
        for nombre, rival in rivales.items():
            manos = registrar_manos(ag, rival, n_pares, semilla + i)
            e = estadisticas_faroles(manos)
            lineas.append(f"- Contra {nombre}: ganancia media {np.mean([m['ganancia_a'] for m in manos]):+.3f}; "
                          f"faroles en el {100 * e['frecuencia']:.1f}% de las manos, "
                          f"{100 * e['exitosos']:.0f}% con éxito, ganancia media por farol {e['ganancia_media']:+.2f}")
        manos = registrar_manos(ag, rivales['Nash'], 300, semilla + 100 + i)
        lineas += ['', 'Manos de ejemplo contra Nash:']
        for titulo, cond in [('Farol que sale bien', lambda m: tipo_farol(m) == 'exitoso'),
                             ('Farol que sale mal', lambda m: tipo_farol(m) == 'fallido'),
                             ('Apuesta con K que se iguala', lambda m: m['cartas'][m['asiento_a']] == 'K'
                              and m['historial'] in ('bb', 'pbb') and m['ganancia_a'] > 0),
                             ('Se retira con J ante una apuesta', lambda m: m['cartas'][m['asiento_a']] == 'J'
                              and m['historial'] in ('bp', 'pbp') and m['ganancia_a'] < 0
                              and not tipo_farol(m))]:
            m = _ejemplo(manos, cond)
            lineas.append(f'- {titulo}: ' + (_mano_a_texto(m) if m else 'no ha ocurrido en la muestra.'))
        lineas.append('')
    with open(ruta, 'w') as f:
        f.write('\n'.join(lineas))
    return ruta


ESTADOS_CLAVE = [(('J', ''), 'J, abrir'), (('Q', ''), 'Q, abrir'), (('K', ''), 'K, abrir'),
                 (('Q', 'pb'), 'Q, tras pasar-apostar'), (('Q', 'b'), 'Q, ante apuesta'),
                 (('J', 'b'), 'J, ante apuesta')]


def graficar_trayectoria(trayectoria, ruta):
    """Evolución de la probabilidad agresiva (apostar o igualar) media de la población en los
    estados clave, frente al equilibrio de Nash (líneas discontinuas, alfa = 1/3)."""
    nash = an.estrategia_vectores(an.nash_agente())
    rondas = [r for r, _ in trayectoria]
    fig, axs = plt.subplots(2, 3, figsize=(11, 5.5), sharex=True, sharey=True)
    for ax, (estado, titulo) in zip(axs.flat, ESTADOS_CLAVE):
        ax.plot(rondas, [m[estado][1] for _, m in trayectoria], lw=2)
        ax.axhline(nash[estado][1], color='k', ls='--', lw=1)
        ax.set_title(titulo, fontsize=10)
        ax.set_ylim(-0.02, 1.02)
    for ax in axs[1]:
        ax.set_xlabel('Ronda')
    axs[0, 0].set_ylabel('P(agresivo)')
    axs[1, 0].set_ylabel('P(agresivo)')
    fig.suptitle('Estrategia media de la población frente a Nash (discontinua)')
    fig.tight_layout()
    fig.savefig(ruta, dpi=200)
    plt.close(fig)

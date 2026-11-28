"""Parte 4: análisis de errores y limitaciones (Paso 6 de la guía).

Responde con datos a: ¿en qué estados falla la población?, ¿falla más en un asiento?,
¿hay ciclos piedra-papel-tijera entre estrategias?, ¿cuánto pesa la varianza de las manos?
"""
import matplotlib.pyplot as plt
import numpy as np

import puente_kuhn as an
import evaluacion as ev


def diferencias_con_nash(agentes):
    """Matriz (carta x historial) con P(agresivo) media de la población menos la de Nash."""
    media = ev.estrategia_media(agentes, an.ADAPTADOR)
    nash = an.estrategia_vectores(an.nash_agente())
    return {s: float(media[s][1] - nash[s][1]) for s in an.ESTADOS}


def graficar_diferencias(dif, ruta):
    cartas, hists = ('J', 'Q', 'K'), an.HISTORIALES
    M = np.array([[dif[(c, h)] for h in hists] for c in cartas])
    fig, ax = plt.subplots(figsize=(6, 3.6))
    im = ax.imshow(M, cmap='RdBu_r', vmin=-1, vmax=1)
    ax.set_xticks(range(4), [f"hist '{h}'" for h in hists])
    ax.set_yticks(range(3), cartas)
    for i in range(3):
        for j in range(4):
            ax.text(j, i, f'{M[i, j]:+.2f}', ha='center', va='center', fontsize=9)
    ax.grid(False)
    fig.colorbar(im, ax=ax, label='población − Nash (P agresiva)')
    ax.set_title('¿En qué estados se aleja la población de Nash?')
    fig.tight_layout()
    fig.savefig(ruta, dpi=200)
    plt.close(fig)


def estados_mas_alejados(dif, k=3):
    return sorted(dif.items(), key=lambda kv: -abs(kv[1]))[:k]


def explotabilidad_por_asiento_media(agentes):
    """Media de lo que pierde la población frente a la mejor respuesta, según el asiento del
    rival explotador (asiento 0, asiento 1)."""
    pares = [an.explotabilidad_por_asiento(a) for a in agentes]
    return float(np.mean([p[0] for p in pares])), float(np.mean([p[1] for p in pares]))


def matriz_exacta(agentes):
    """M[i, j] = ganancia esperada exacta (fichas/mano) de i contra j, sin ruido de muestreo."""
    n = len(agentes)
    M = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            M[i, j] = an.ganancia_exacta(agentes[i], agentes[j])
            M[j, i] = -M[i, j]
    return M


def ciclos(agentes, k=12, umbral=1e-3, ruta=None):
    """Busca ciclos piedra-papel-tijera entre los k agentes más ricos, con victorias exactas.
    Devuelve (n_ciclos, n_ternas, proporción)."""
    ricos = sorted(agentes, key=lambda a: a.money, reverse=True)[:k]
    M = matriz_exacta(ricos)
    if ruta:
        ev.graficar_matriz_enfrentamientos(M, [a.id for a in ricos], ruta)
        plt.close('all')
    return ev.contar_ciclos(M, umbral)


def varianza(agente, rival, ruta, n_max=3000):
    """Cuántas manos hacen falta: el intervalo de confianza se estrecha como 1/raíz(n)."""
    res = ev.curva_varianza(agente, rival, an.jugar_mano_pareada, n_max=n_max, ruta=ruta, pareada=True)
    plt.close('all')
    return res


def analizar(pob, carpeta, nombre=lambda n: n):
    """Genera las figuras de errores y devuelve un dict con los números principales."""
    ag = pob.agents
    dif = diferencias_con_nash(ag)
    graficar_diferencias(dif, nombre('errores_diferencias_nash.png'))
    asiento0, asiento1 = explotabilidad_por_asiento_media(ag)
    n_ciclos, n_ternas, prop = ciclos(ag, ruta=nombre('errores_enfrentamientos.png'))
    mejor = min(ag, key=an.explotabilidad)
    tamanos, medias, semi = varianza(mejor, an.como_agente(an.baselines()['heurístico']),
                                     nombre('errores_varianza.png'))
    return {'diferencias': dif, 'mas_alejados': estados_mas_alejados(dif),
            'explotabilidad_asiento0': asiento0, 'explotabilidad_asiento1': asiento1,
            'ciclos': n_ciclos, 'ternas': n_ternas, 'proporcion_ciclos': prop,
            'semiancho_ic_n_max': float(semi[-1]), 'n_max': int(tamanos[-1])}

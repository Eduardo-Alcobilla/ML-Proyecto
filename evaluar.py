"""Punto de entrada de la Parte 4: simula, evalúa y genera todas las gráficas y tablas.

Uso:
    python evaluar.py                          # config configs/evaluacion.json, 5 semillas de control
    python evaluar.py --rondas 100 --semillas 2 --salida resultados_rapido

Todo se guarda en resultados/. La simulación detallada deja un checkpoint en checkpoints/
(se ignora en git). Las evaluaciones usan semillas distintas de las de la simulación.
"""
import argparse
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import cualitativo
import errores
import evaluacion as ev
import metricas_extra as mx
import puente_kuhn as an
from config import Config
from control import PoblacionControl
from population import Population

plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": 0.25, "font.size": 10,
                     "axes.prop_cycle": plt.cycler(color=[
                         "#2a6f97", "#e07a5f", "#3d9970", "#8d5a97",
                         "#d4a017", "#5c6b73", "#c44569", "#17a2b8"])})


def simular(cfg, cada=10, ruta_checkpoint=None):
    """Simulación detallada. Devuelve (población, registro de población, historial vs baselines,
    trayectoria de la estrategia media)."""
    pob = Population(cfg)
    ref = an.estrategia_vectores(an.nash_agente())
    registro = ev.RegistroPoblacion(adaptador=an.ADAPTADOR, referencia=ref, semilla=cfg.seed,
                                    metricas_extra={"explotabilidad": an.explotabilidad_media})
    hist, trayectoria, rivales = ev.HistorialEvaluacion(), [], an.baselines()

    def al_registrar(p):
        if p.round % cada and not p.finished:
            return
        registro.registrar(p.round, p.agents)
        hist.evaluar(p.round, p.agents, rivales, an.jugar_mano_pareada, n_pares=100,
                     max_agentes=15, semilla=an.SEMILLA_EVAL + cfg.seed + p.round,
                     adaptador=an.ADAPTADOR, pareada=True)
        if p.agents:
            trayectoria.append((p.round, ev.estrategia_media(p.agents, an.ADAPTADOR)))

    al_registrar(pob)                      # ronda 0
    pob.run(on_round=al_registrar)
    if ruta_checkpoint:
        os.makedirs(os.path.dirname(ruta_checkpoint) or ".", exist_ok=True)
        pob.save_checkpoint(ruta_checkpoint)
    if not pob.agents:
        print("¡La población se ha extinguido!")
    pob.check_conservation()
    return pob, registro, hist, trayectoria


def evaluacion_final(pob, ruta_csv):
    """Evaluación final con más manos y semillas distintas de las de la simulación.
    Mide a 30 agentes al azar (IC entre agentes) y, de forma exacta, al agente más rico."""
    rivales = an.baselines()
    res = ev.evaluar_contra_baselines(pob.agents, rivales, an.jugar_mano_pareada, n_pares=1000,
                                      max_agentes=30, semilla=an.SEMILLA_EVAL + 10**4,
                                      adaptador=an.ADAPTADOR, pareada=True)
    rico = max(pob.agents, key=lambda a: (a.money, -a.id))
    filas = []
    print("\nEvaluación final (fichas/mano):")
    for nombre, r in res.items():
        exacta = an.ganancia_exacta(rico, rivales[nombre])
        filas.append({"rival": nombre, "media": r["media"], "ic_inf": r["lo"], "ic_sup": r["hi"],
                      "agentes": r["n_agentes"], "exacta_agente_mas_rico": exacta})
        print(f"  vs {nombre:15s} población {r['media']:+.3f} [{r['lo']:+.3f}, {r['hi']:+.3f}]"
              f"   agente más rico (exacto) {exacta:+.3f}")
    with open(ruta_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)


def metricas_extra_final(pob, ruta_csv, ruta_farol):
    """Métricas exactas adicionales de la población final (todos los agentes vivos):
    ganancia por carta, porcentaje de manos ganadas y tasa de farol (ver metricas_extra.py)."""
    rivales = an.baselines()
    filas, farol = mx.resumen_poblacion(pob.agents, rivales)
    nash = mx.tasa_farol(rivales["Nash"])
    print("\nMétricas adicionales (exactas, población final):")
    for f in filas:
        print(f"  vs {f['rival']:15s} ganancia con J {f['gana_J']:+.2f}  Q {f['gana_Q']:+.2f}  K {f['gana_K']:+.2f}"
              f"   manos ganadas {100 * f['manos_ganadas']:.1f}%")
    print(f"  Farol con J: abriendo {farol['abre_con_J']:.2f} (Nash 0-0.33), "
          f"tras pasar el rival {farol['tras_pasar_con_J']:.2f} (Nash {nash[1]:.2f})")
    with open(ruta_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    with open(ruta_farol, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["abre_con_J", "tras_pasar_con_J", "abre_con_J_desv",
                                          "tras_pasar_con_J_desv", "nash_tras_pasar_con_J"])
        w.writeheader()
        w.writerow({**farol, "nash_tras_pasar_con_J": nash[1]})


def serie_explotabilidad(cfg, clase, cada=20):
    """Solo la explotabilidad media de la población en el tiempo (para comparar muchas corridas)."""
    vals, rondas = [], []

    def cb(p):
        if p.round % cada == 0 or p.finished:
            rondas.append(p.round)
            vals.append(an.explotabilidad_media(p.agents) if p.agents else np.nan)

    pob = clase(cfg)
    cb(pob)
    pob.run(on_round=cb)
    return rondas, vals


def comparar_con_control(cfg, n, ruta, ruta_csv):
    """Repite la simulación con varias semillas, con selección por riqueza y con el control
    sin selección (dinero barajado). Si el control no mejora, la mejora se debe a la selección.
    Las semillas empiezan en 100 para no coincidir con la simulación detallada."""
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    print(f"\nComparación con el control, {n} semillas:")
    filas = []
    for clase, etiqueta, color in [(PoblacionControl, "control (sin selección)", "#5c6b73"),
                                   (Population, "selección por riqueza", "#2a6f97")]:
        series, rondas = [], None
        for s in range(100, 100 + n):
            r, v = serie_explotabilidad(cfg.replace(seed=s), clase)
            series.append(v)
            rondas = rondas if rondas and len(rondas) >= len(r) else r
        S = np.full((n, len(rondas)), np.nan)
        for i, v in enumerate(series):
            S[i, :len(v)] = v          # una población extinta deja NaN el resto de la serie
        m, d = np.nanmean(S, 0), np.nanstd(S, 0)
        ax.plot(rondas, m, lw=2.5, color=color, label=etiqueta)
        ax.fill_between(rondas, m - d, m + d, alpha=0.2, color=color)
        final = np.array([v[-1] for v in series])
        print(f"  {etiqueta:26s} explotabilidad {S[:, 0].mean():.3f} -> "
              f"{np.nanmean(final):.3f} ± {np.nanstd(final):.3f}")
        filas.append({"condicion": etiqueta, "inicial": float(S[:, 0].mean()),
                      "final_media": float(np.nanmean(final)), "final_desv": float(np.nanstd(final)),
                      "semillas": n})
    ax.axhline(0, color="k", ls="--", lw=0.8, label="Nash (0)")
    ax.set(xlabel="Ronda", ylabel="Explotabilidad media (fichas/mano)",
           title=f"La mejora viene de la selección (media ± desv., {n} semillas)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(ruta, dpi=200)
    plt.close(fig)
    with open(ruta_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", default="configs/evaluacion.json")
    p.add_argument("--rondas", type=int, default=None, help="sustituye n_rounds de la config")
    p.add_argument("--semillas", type=int, default=5)
    p.add_argument("--salida", default="resultados")
    a = p.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    f = lambda n: os.path.join(a.salida, n)
    cfg = Config.load(a.config)
    if a.rondas:
        cfg = cfg.replace(n_rounds=a.rondas)

    print(f"Simulación detallada ({cfg.name}, semilla {cfg.seed}, {cfg.n_rounds} rondas)...")
    pob, registro, hist, trayectoria = simular(cfg, ruta_checkpoint="checkpoints/evaluacion.json")
    ev.graficar_curva_aprendizaje(hist, f("curva_aprendizaje.png"),
                                  titulo="Ganancia de la población frente a cada baseline")
    ev.graficar_poblacion(registro, f("poblacion.png"), acciones=an.ACCIONES)
    ev.graficar_serie_extra(registro, "explotabilidad", f("explotabilidad.png"),
                            ylabel="fichas por mano", referencia_y=0.0)
    ev.graficar_mapa_estrategia(ev.estrategia_media(pob.agents, an.ADAPTADOR), an.ACCIONES,
                                f("mapa_estrategia_final.png"),
                                titulo="Estrategia media de la población (ponderada por dinero)")
    ev.graficar_mapa_estrategia(an.estrategia_vectores(an.nash_agente()), an.ACCIONES,
                                f("mapa_nash.png"), titulo="Equilibrio de Nash (referencia)")
    cualitativo.graficar_trayectoria(trayectoria, f("trayectoria_estrategia.png"))
    registro.a_csv(f("poblacion.csv"), acciones=an.ACCIONES)
    hist.a_csv(f("evaluacion.csv"))
    plt.close("all")
    print(f"Población final: {len(pob.agents)} agentes ({pob.end_reason}); régimen: {pob.regime()[0]}; "
          f"linajes dominantes: {registro.linajes_dominantes(3)}")
    print(f"Dinero: vivos {pob.living_money()} + banco {pob.bank} = {pob.total_money()} "
          f"(inicial {pob.initial_total})")

    evaluacion_final(pob, f("evaluacion_final.csv"))
    metricas_extra_final(pob, f("metricas_extra.csv"), f("farol.csv"))

    print("\nEjemplos cualitativos...")
    cualitativo.informe_markdown(pob, f("ejemplos_cualitativos.md"))

    print("Análisis de errores...")
    r = errores.analizar(pob, a.salida, nombre=f)
    print("  Estados más alejados de Nash (población − Nash):",
          ", ".join(f"{s}: {v:+.2f}" for s, v in r["mas_alejados"]))
    print(f"  Explotabilidad según asiento del explotador: asiento 0 {r['explotabilidad_asiento0']:.3f}, "
          f"asiento 1 {r['explotabilidad_asiento1']:.3f}")
    print(f"  Ciclos piedra-papel-tijera entre los 12 más ricos: {r['ciclos']} de {r['ternas']} "
          f"ternas ({100 * r['proporcion_ciclos']:.1f}%)")
    print(f"  Varianza: con {r['n_max']} pares de manos el IC al 95% tiene semiancho {r['semiancho_ic_n_max']:.3f}")

    comparar_con_control(cfg, a.semillas, f("explotabilidad_control.png"), f("control.csv"))
    print(f"\nGráficas, CSV e informe guardados en {a.salida}/")


if __name__ == "__main__":
    main()

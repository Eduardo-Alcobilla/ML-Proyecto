"""
evaluacion.py  -  Parte 4: evaluación, análisis y gráficas del póker evolutivo.

Este módulo NO depende del resto del proyecto. Solo necesita que se cumplan dos
contratos mínimos (duck typing), que debéis acordar con las otras partes:

1) AGENTE: un objeto con
       .id          -> identificador único (int)
       .linaje      -> id del ancestro raíz de su línea (int)
       .dinero      -> dinero actual (float)
       .estrategia  -> dict {estado: array de probabilidades sobre las acciones}
                       (mismas claves y mismo orden de acciones en todos los agentes)
   Si vuestros atributos se llaman distinto, pasad un `Adaptador` con otras funciones.

2) ENTORNO: una función  jugar_mano(agente_a, agente_b, semilla) -> (ganancia_a, ganancia_b)
   que juega UNA mano con agente_a en el primer asiento y agente_b en el segundo,
   usando `semilla` para repartir las cartas (misma semilla = mismas cartas).
   Con esto el módulo hace el reparto duplicado (asientos intercambiados) para
   reducir la varianza.

Dependencias: numpy y matplotlib.
"""
from __future__ import annotations

import csv
import os
from collections import Counter
from dataclasses import dataclass
from statistics import NormalDist
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import matplotlib.pyplot as plt
import numpy as np

ACCIONES_POR_DEFECTO = ("fold", "call", "raise", "allin")


# --------------------------------------------------------------------------- #
# Adaptador de atributos
# --------------------------------------------------------------------------- #
@dataclass
class Adaptador:
    """Cómo leer los datos de un agente. Cambiad las lambdas si vuestros
    atributos tienen otros nombres."""
    estrategia: Callable = lambda ag: ag.estrategia
    id: Callable = lambda ag: ag.id
    linaje: Callable = lambda ag: ag.linaje
    dinero: Callable = lambda ag: ag.dinero


# --------------------------------------------------------------------------- #
# 1. Métricas básicas
# --------------------------------------------------------------------------- #
def intervalo_confianza(muestras, nivel=0.95, metodo="normal", n_boot=2000, semilla=0):
    """Devuelve (media, limite_inferior, limite_superior).
    metodo = 'normal' (aprox. gaussiana) o 'bootstrap' (percentiles)."""
    x = np.asarray(muestras, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n == 0:
        return np.nan, np.nan, np.nan
    media = float(x.mean())
    if n < 2:
        return media, media, media
    if metodo == "normal":
        z = NormalDist().inv_cdf((1 + nivel) / 2)
        se = x.std(ddof=1) / np.sqrt(n)
        return media, media - z * se, media + z * se
    if metodo == "bootstrap":
        rng = np.random.default_rng(semilla)
        medias = rng.choice(x, size=(n_boot, n), replace=True).mean(axis=1)
        a = (1 - nivel) / 2
        return media, float(np.quantile(medias, a)), float(np.quantile(medias, 1 - a))
    raise ValueError("metodo debe ser 'normal' o 'bootstrap'")


def ganancia_duplicada(a, b, jugar_mano, n_pares=200, semilla=0, ciega_grande=1.0,
                       pareada=False):
    """Ganancia de `a` contra `b` por mano, con reparto duplicado.
    Cada muestra es el promedio de dos manos con los asientos intercambiados, lo que cancela
    buena parte de la suerte. Devuelve un array de n_pares valores (en ciegas grandes por mano).
      pareada=False: `jugar_mano(a, b, semilla)` juega UNA mano y aquí se repite con los
                     asientos cambiados.
      pareada=True : `jugar_mano` ya juega el par de manos (como `paired_match`: cada agente
                     conserva su carta al cambiar de asiento) y devuelve las ganancias medias."""
    rng = np.random.default_rng(semilla)
    semillas = rng.integers(0, 2**31 - 1, size=n_pares)
    out = np.empty(n_pares)
    for i, s in enumerate(semillas):
        g1, _ = jugar_mano(a, b, int(s))   # a en el primer asiento
        if pareada:
            out[i] = g1 / ciega_grande
        else:
            _, g2 = jugar_mano(b, a, int(s))   # a en el segundo asiento
            out[i] = (g1 + g2) / 2.0 / ciega_grande
    return out


# --------------------------------------------------------------------------- #
# 2. Distancia a una estrategia de referencia (p. ej. Nash)
# --------------------------------------------------------------------------- #
def distancia_estrategias(e1: Dict, e2: Dict, estados: Optional[Sequence] = None,
                          pesos: Optional[Dict] = None) -> float:
    """Distancia de variación total media entre dos estrategias (en [0, 1]).
    `pesos` (opcional) pondera cada estado, p. ej. por su frecuencia de visita.
    OJO: en Kuhn/Leduc el equilibrio de Nash no es único (hay una familia en
    Kuhn), así que esto mide cercanía a UN equilibrio concreto. La medida más
    rigurosa es la explotabilidad (depende del juego, ver abajo)."""
    if estados is None:
        estados = sorted(set(e1) & set(e2), key=repr)
    d = [0.5 * np.abs(np.asarray(e1[s], float) - np.asarray(e2[s], float)).sum()
         for s in estados]
    w = None if pesos is None else [pesos.get(s, 0.0) for s in estados]
    return float(np.average(d, weights=w))


def explotabilidad(estrategia, funcion_mejor_respuesta: Callable) -> float:
    """Gancho para la explotabilidad. Calcularla exige recorrer el árbol del
    juego (mejor respuesta), así que depende de Kuhn/Leduc. Si la Parte 1 la
    implementa, pasadla aquí: funcion_mejor_respuesta(estrategia) -> float."""
    return float(funcion_mejor_respuesta(estrategia))


# --------------------------------------------------------------------------- #
# 3. Evaluación periódica contra baselines
# --------------------------------------------------------------------------- #
def evaluar_contra_baselines(agentes, baselines: Dict[str, object], jugar_mano,
                             n_pares=200, max_agentes=20, criterio="azar",
                             semilla=0, nivel=0.95, ciega_grande=1.0,
                             adaptador: Optional[Adaptador] = None, pareada=False):
    """Enfrenta una muestra de la población a cada baseline.
    Devuelve {nombre_baseline: {media, lo, hi, mejor, n_agentes}} donde el IC
    se calcula sobre la ganancia media de cada agente (variabilidad ENTRE agentes).
    criterio: 'azar' (muestra aleatoria) o 'ricos' (los de más dinero)."""
    ad = adaptador or Adaptador()
    rng = np.random.default_rng(semilla)
    if len(agentes) == 0:
        return {n: dict(media=np.nan, lo=np.nan, hi=np.nan, mejor=np.nan, n_agentes=0)
                for n in baselines}
    if len(agentes) > max_agentes:
        if criterio == "ricos":
            sel = sorted(agentes, key=ad.dinero, reverse=True)[:max_agentes]
        else:
            idx = rng.choice(len(agentes), size=max_agentes, replace=False)
            sel = [agentes[i] for i in idx]
    else:
        sel = list(agentes)

    resultados = {}
    for k, (nombre, base) in enumerate(baselines.items()):
        medias = [ganancia_duplicada(ag, base, jugar_mano, n_pares,
                                     semilla=semilla + 1000 * k + i,
                                     ciega_grande=ciega_grande, pareada=pareada).mean()
                  for i, ag in enumerate(sel)]
        m, lo, hi = intervalo_confianza(medias, nivel)
        resultados[nombre] = dict(media=m, lo=lo, hi=hi,
                                  mejor=float(np.max(medias)), n_agentes=len(sel))
    return resultados


class HistorialEvaluacion:
    """Guarda las evaluaciones contra baselines a lo largo de la simulación."""

    def __init__(self):
        self.pasos: List[int] = []
        self.resultados: Dict[str, List[dict]] = {}

    def evaluar(self, paso, agentes, baselines, jugar_mano, **kwargs):
        res = evaluar_contra_baselines(agentes, baselines, jugar_mano, **kwargs)
        self.pasos.append(paso)
        for nombre, r in res.items():
            self.resultados.setdefault(nombre, []).append(r)
        return res

    def a_csv(self, ruta):
        with open(ruta, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["paso", "baseline", "media", "lo", "hi", "mejor", "n_agentes"])
            for nombre, filas in self.resultados.items():
                for paso, r in zip(self.pasos, filas):
                    w.writerow([paso, nombre, r["media"], r["lo"], r["hi"],
                                r["mejor"], r["n_agentes"]])


# --------------------------------------------------------------------------- #
# 4. Métricas de población
# --------------------------------------------------------------------------- #
def _matriz_estrategias(agentes, ad: Adaptador, estados=None):
    """Array (n_agentes, n_estados, n_acciones) con todas las estrategias."""
    if estados is None:
        estados = sorted(ad.estrategia(agentes[0]).keys(), key=repr)
    X = np.array([[np.asarray(ad.estrategia(a)[s], float) for s in estados]
                  for a in agentes])
    return X, estados


def _diversidad(X, max_n, rng):
    """Distancia media (variación total) entre pares de agentes."""
    n = len(X)
    if n < 2:
        return 0.0
    if n > max_n:
        X = X[rng.choice(n, size=max_n, replace=False)]
        n = max_n
    total = 0.0
    for i in range(n - 1):
        total += (0.5 * np.abs(X[i + 1:] - X[i]).sum(-1).mean(-1)).sum()
    return float(total / (n * (n - 1) / 2))


def estrategia_media(agentes, adaptador: Optional[Adaptador] = None,
                     ponderar_dinero=True) -> Dict:
    """Estrategia promedio de la población (opcionalmente ponderada por dinero)."""
    ad = adaptador or Adaptador()
    X, estados = _matriz_estrategias(agentes, ad)
    w = np.array([max(ad.dinero(a), 0.0) for a in agentes]) if ponderar_dinero \
        else np.ones(len(agentes))
    if w.sum() == 0:
        w = np.ones(len(agentes))
    M = np.tensordot(w / w.sum(), X, axes=1)
    return {s: M[i] for i, s in enumerate(estados)}


class RegistroPoblacion:
    """Llamad a `registrar(paso, agentes)` cada cierto número de pasos.
    Guarda: tamaño, dinero total, diversidad, media de probabilidades por
    acción, reparto por linajes y (si hay referencia) distancia a ella."""

    def __init__(self, adaptador: Optional[Adaptador] = None, referencia: Optional[Dict] = None,
                 max_diversidad=150, semilla=0,
                 metricas_extra: Optional[Dict[str, Callable]] = None):
        """metricas_extra: {nombre: f(agentes) -> float} para registrar cualquier
        otra medida por paso (p. ej. la explotabilidad media en Kuhn)."""
        self.ad = adaptador or Adaptador()
        self.extra = metricas_extra or {}
        self.referencia = referencia
        self.max_div = max_diversidad
        self.rng = np.random.default_rng(semilla)
        self.filas: List[dict] = []

    def registrar(self, paso, agentes):
        ad = self.ad
        n = len(agentes)
        fila = {"paso": paso, "n": n,
                "dinero_total": float(sum(ad.dinero(a) for a in agentes))}
        if n == 0:   # población extinta
            fila.update(diversidad=np.nan, media_por_accion=None,
                        linajes={}, distancia_ref=np.nan,
                        extra={k: np.nan for k in self.extra})
        else:
            X, estados = _matriz_estrategias(agentes, ad)
            fila["media_por_accion"] = X.mean(axis=(0, 1))
            fila["diversidad"] = _diversidad(X, self.max_div, self.rng)
            fila["linajes"] = dict(Counter(ad.linaje(a) for a in agentes))
            if self.referencia is not None:
                ref = np.array([np.asarray(self.referencia[s], float) for s in estados])
                fila["distancia_ref"] = float(0.5 * np.abs(X - ref).sum(-1).mean())
            else:
                fila["distancia_ref"] = np.nan
            fila["extra"] = {k: float(f(agentes)) for k, f in self.extra.items()}
        self.filas.append(fila)
        return fila

    def linajes_dominantes(self, k=3):
        """Los k linajes con más agentes en el último registro."""
        if not self.filas or not self.filas[-1]["linajes"]:
            return []
        return Counter(self.filas[-1]["linajes"]).most_common(k)

    def a_csv(self, ruta, acciones=ACCIONES_POR_DEFECTO):
        with open(ruta, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["paso", "n", "dinero_total", "diversidad", "distancia_ref"]
                       + [f"p_{a}" for a in acciones] + list(self.extra))
            for r in self.filas:
                med = r["media_por_accion"]
                med = [np.nan] * len(acciones) if med is None else list(med)
                w.writerow([r["paso"], r["n"], r["dinero_total"], r["diversidad"],
                            r["distancia_ref"]] + med
                           + [r["extra"].get(k, np.nan) for k in self.extra])


# --------------------------------------------------------------------------- #
# 5. Visualizaciones
# --------------------------------------------------------------------------- #
def _guardar(fig, ruta):
    fig.tight_layout()
    if ruta:
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
        fig.savefig(ruta, dpi=200)
    return fig


def graficar_curva_aprendizaje(hist: HistorialEvaluacion, ruta=None,
                               titulo="Rendimiento frente a baselines"):
    fig, ax = plt.subplots(figsize=(7, 4))
    for nombre, filas in hist.resultados.items():
        m = np.array([f["media"] for f in filas])
        lo = np.array([f["lo"] for f in filas])
        hi = np.array([f["hi"] for f in filas])
        ax.plot(hist.pasos, m, marker="o", ms=3, label=nombre)
        ax.fill_between(hist.pasos, lo, hi, alpha=0.2)
    ax.axhline(0, color="k", lw=0.8, ls="--")
    ax.set_xlabel("Paso de la simulación")
    ax.set_ylabel("Ganancia media por mano (ciegas grandes)")
    ax.set_title(titulo)
    ax.legend()
    return _guardar(fig, ruta)


def graficar_poblacion(registro: RegistroPoblacion, ruta=None,
                       acciones=ACCIONES_POR_DEFECTO, top_linajes=6):
    f = [r for r in registro.filas]
    pasos = [r["paso"] for r in f]
    fig, axs = plt.subplots(2, 2, figsize=(11, 7))

    axs[0, 0].plot(pasos, [r["n"] for r in f])
    axs[0, 0].set_title("Tamaño de la población")

    ax = axs[0, 1]
    ax.plot(pasos, [r["diversidad"] for r in f], label="diversidad")
    if registro.referencia is not None:
        ax.plot(pasos, [r["distancia_ref"] for r in f], label="distancia a referencia")
    ax.set_title("Diversidad y distancia a la referencia")
    ax.legend()

    ax = axs[1, 0]
    validas = [r for r in f if r["media_por_accion"] is not None]
    for j, a in enumerate(acciones):
        ax.plot([r["paso"] for r in validas],
                [r["media_por_accion"][j] for r in validas], label=a)
    ax.set_title("Probabilidad media de cada acción")
    ax.set_xlabel("Paso")
    ax.legend()

    ax = axs[1, 1]
    total = Counter()
    for r in f:
        total.update(r["linajes"])
    top = [l for l, _ in total.most_common(top_linajes)]
    series = [[r["linajes"].get(l, 0) / r["n"] if r["n"] else 0 for r in f] for l in top]
    otros = [1 - sum(s[i] for s in series) if f[i]["n"] else 0 for i in range(len(f))]
    ax.stackplot(pasos, *series, otros, labels=[f"linaje {l}" for l in top] + ["otros"])
    ax.set_ylim(0, 1)
    ax.set_title("Reparto de la población por linajes")
    ax.set_xlabel("Paso")
    ax.legend(fontsize=7, loc="upper left")
    return _guardar(fig, ruta)


def graficar_serie_extra(registro: RegistroPoblacion, nombre: str, ruta=None, ylabel=None,
                         referencia_y=None):
    """Dibuja una métrica registrada con `metricas_extra` a lo largo de los pasos."""
    pasos = [r["paso"] for r in registro.filas]
    vals = [r["extra"].get(nombre, np.nan) for r in registro.filas]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(pasos, vals, marker="o", ms=3)
    if referencia_y is not None:
        ax.axhline(referencia_y, color="k", ls="--", lw=0.8)
    ax.set_xlabel("Paso de la simulación")
    ax.set_ylabel(ylabel or nombre)
    ax.set_title(nombre)
    return _guardar(fig, ruta)


def graficar_mapa_estrategia(estrategia: Dict, acciones=ACCIONES_POR_DEFECTO, ruta=None,
                             titulo="Estrategia (probabilidad de cada acción por estado)"):
    estados = sorted(estrategia.keys(), key=repr)
    M = np.array([np.asarray(estrategia[s], float) for s in estados])
    fig, ax = plt.subplots(figsize=(1.2 * len(acciones) + 3, 0.5 * len(estados) + 2))
    im = ax.imshow(M, vmin=0, vmax=1, cmap="viridis", aspect="auto")
    ax.set_xticks(range(len(acciones)), acciones)
    ax.set_yticks(range(len(estados)), [str(s) for s in estados])
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center",
                    color="w" if M[i, j] < 0.6 else "k", fontsize=8)
    fig.colorbar(im, ax=ax)
    ax.set_title(titulo)
    return _guardar(fig, ruta)


# --------------------------------------------------------------------------- #
# 6. Varianza y ciclos
# --------------------------------------------------------------------------- #
def curva_varianza(a, b, jugar_mano, n_max=2000, tamanos=None, semilla=0, nivel=0.95,
                   ruta=None, pareada=False):
    """Muestra cómo se estrecha el IC al aumentar el nº de manos: sirve para
    justificar cuántas manos hacen falta. Devuelve (tamanos, medias, semianchos)."""
    muestras = ganancia_duplicada(a, b, jugar_mano, n_max, semilla, pareada=pareada)
    if tamanos is None:
        tamanos = np.unique(np.geomspace(10, n_max, 15).astype(int))
    medias, semi = [], []
    for n in tamanos:
        m, lo, hi = intervalo_confianza(muestras[:n], nivel)
        medias.append(m)
        semi.append((hi - lo) / 2)
    fig, axs = plt.subplots(1, 2, figsize=(10, 4))
    axs[0].errorbar(tamanos, medias, yerr=semi, fmt="o-", capsize=3)
    axs[0].set_xscale("log")
    axs[0].set_xlabel("Nº de pares de manos")
    axs[0].set_ylabel("Ganancia media estimada")
    axs[1].loglog(tamanos, semi, "o-", label="semiancho del IC")
    axs[1].loglog(tamanos, semi[0] * np.sqrt(tamanos[0] / np.array(tamanos)), "--",
                  label=r"referencia $1/\sqrt{n}$")
    axs[1].set_xlabel("Nº de pares de manos")
    axs[1].legend()
    _guardar(fig, ruta)
    return np.array(tamanos), np.array(medias), np.array(semi)


def matriz_enfrentamientos(agentes, jugar_mano, n_pares=100, semilla=0, ciega_grande=1.0,
                           pareada=False):
    """M[i, j] = ganancia media por mano de i contra j (antisimétrica, juego de
    suma cero). Útil para detectar ciclos piedra-papel-tijera entre estrategias."""
    n = len(agentes)
    M = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            g = ganancia_duplicada(agentes[i], agentes[j], jugar_mano, n_pares,
                                   semilla + i * n + j, ciega_grande, pareada).mean()
            M[i, j], M[j, i] = g, -g
    return M


def contar_ciclos(M, umbral=0.0):
    """Cuenta ternas (i, j, k) con i>j, j>k, k>i (ciclo) usando solo victorias con
    margen mayor que `umbral`. Devuelve (n_ciclos, n_ternas, proporcion)."""
    n = len(M)
    G = M > umbral
    ciclos, ternas = 0, 0
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                ternas += 1
                if (G[i, j] and G[j, k] and G[k, i]) or (G[j, i] and G[k, j] and G[i, k]):
                    ciclos += 1
    return ciclos, ternas, (ciclos / ternas if ternas else 0.0)


def graficar_matriz_enfrentamientos(M, etiquetas=None, ruta=None,
                                    titulo="Enfrentamientos directos (fila vs columna)"):
    fig, ax = plt.subplots(figsize=(6, 5))
    lim = np.abs(M).max() or 1.0
    im = ax.imshow(M, cmap="RdBu", vmin=-lim, vmax=lim)
    if etiquetas is not None:
        ax.set_xticks(range(len(M)), etiquetas, rotation=90, fontsize=7)
        ax.set_yticks(range(len(M)), etiquetas, fontsize=7)
    fig.colorbar(im, ax=ax, label="ganancia media por mano")
    ax.set_title(titulo)
    return _guardar(fig, ruta)


# --------------------------------------------------------------------------- #
# 7. Ejemplos cualitativos (faroles)
# --------------------------------------------------------------------------- #
def tasa_farol(agentes, es_estado_debil: Callable, idx_acciones_agresivas: Iterable[int],
               adaptador: Optional[Adaptador] = None):
    """Por agente: probabilidad media de jugar de forma agresiva (raise/all-in)
    en estados con mano débil. Un valor alto indica tendencia a farolear.
    es_estado_debil(estado) -> bool lo defines tú según cómo codifiquéis los estados."""
    ad = adaptador or Adaptador()
    idx = list(idx_acciones_agresivas)
    out = []
    for a in agentes:
        ps = [np.asarray(p, float)[idx].sum() for s, p in ad.estrategia(a).items()
              if es_estado_debil(s)]
        out.append(np.mean(ps) if ps else np.nan)
    return np.array(out)


def detectar_faroleos(manos: Sequence[dict], umbral_fuerza=0.3,
                      acciones_agresivas=("raise", "allin")):
    """Busca en un registro de manos las veces que alguien apostó fuerte con mano
    débil. Cada mano es un dict con las claves:
        'fuerzas'   : {jugador: fuerza final de la mano en [0, 1]}
        'acciones'  : [(jugador, accion), ...] en orden
        'showdown'  : bool (True si se enseñaron las cartas)
        'ganancias' : {jugador: ganancia}
    Devuelve una lista de dicts con la mano, el jugador y si el farol funcionó
    (ganó sin llegar al showdown)."""
    out = []
    for m in manos:
        faroleros = {j for j, acc in m["acciones"]
                     if acc in acciones_agresivas and m["fuerzas"][j] < umbral_fuerza}
        for j in faroleros:
            out.append({"mano": m, "jugador": j,
                        "exitoso": (not m["showdown"]) and m["ganancias"][j] > 0})
    return out


def describir_mano(m: dict) -> str:
    """Texto breve de una mano, útil para la memoria o el póster."""
    sec = " -> ".join(f"J{j}:{a}" for j, a in m["acciones"])
    fz = ", ".join(f"J{j}={v:.2f}" for j, v in m["fuerzas"].items())
    gan = ", ".join(f"J{j}={v:+.1f}" for j, v in m["ganancias"].items())
    return f"Secuencia: {sec}\nFuerza de mano: {fz}\nShowdown: {m['showdown']}\nGanancias: {gan}"

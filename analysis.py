"""Gráficas opcionales (Parte 3). Requiere matplotlib; si no está, las funciones
devuelven None y el resto del proyecto sigue funcionando con tablas de texto.
El motor y la simulación nunca importan este módulo."""
from __future__ import annotations

import os


def _plt():
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        return plt
    except ImportError:
        return None


PANELS = (('final.size', 'tamaño final'), ('final.diversity', 'diversidad final'),
          ('final.mean_exploit', 'explotabilidad de la media'),
          ('final.mean_vs_heuristic', 'media vs heurístico (fichas/mano)'))


def plot_sweep(rows, grid, path):
    """Barras con media ± desviación por configuración para las métricas clave."""
    plt = _plt()
    if plt is None:
        return None
    labels = [', '.join(f'{k}={r["params"][k]}' for k in grid) for r in rows]
    fig, axes = plt.subplots(len(PANELS), 1, figsize=(max(6, 0.6 * len(rows) + 2), 3 * len(PANELS)),
                             sharex=True)
    for ax, (key, title) in zip(axes, PANELS):
        means = [r[key][0] if r[key][0] is not None else float('nan') for r in rows]
        sds = [r[key][1] or 0 for r in rows]
        ax.bar(range(len(rows)), means, yerr=sds, capsize=3, color='#4a7ab5')
        ax.set_title(title, fontsize=10)
        ax.grid(axis='y', alpha=0.3)
        if key == 'final.mean_exploit':
            ax.axhline(1 / 6, ls='--', lw=1, color='#b5544a', label='heurístico (1/6)')
            ax.legend(fontsize=8)
    axes[-1].set_xticks(range(len(rows)))
    axes[-1].set_xticklabels(labels, rotation=60, ha='right', fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path


def plot_run(rows, path, title=''):
    """Series temporales de una ejecución: tamaño, diversidad y explotabilidad."""
    plt = _plt()
    if plt is None:
        return None
    rounds = [r['round'] for r in rows]
    ev = [r for r in rows if r.get('mean_exploit') is not None]
    fig, axes = plt.subplots(3, 1, figsize=(7, 7), sharex=True)
    axes[0].plot(rounds, [r['size'] for r in rows])
    axes[0].set_ylabel('tamaño')
    axes[1].plot(rounds, [r['diversity'] for r in rows])
    axes[1].set_ylabel('diversidad')
    axes[2].plot([r['round'] for r in ev], [r['mean_exploit'] for r in ev], marker='.', label='media')
    axes[2].plot([r['round'] for r in ev], [r['richest_exploit'] for r in ev], marker='.', label='más rico')
    axes[2].axhline(0, color='k', lw=0.8)
    axes[2].set_ylabel('explotabilidad')
    axes[2].set_xlabel('ronda')
    axes[2].legend(fontsize=8)
    if title:
        axes[0].set_title(title)
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path

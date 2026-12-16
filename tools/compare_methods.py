"""Contrasta la hipótesis del Capítulo I: sistema propuesto (pose) vs línea base GMM.

  python tools/compare_methods.py pose.csv gmm.csv [--alpha 0.05] [--latex]

Hipótesis (Cap. I): la mediana de FPS del método propuesto es al menos 25 % mayor que la del
método GMM, preservando una sensibilidad >= 95 %. Se contrasta con la prueba de Wilcoxon de
rangos con signo sobre pares (un video = un par), tal como compromete el Resumen.

El script informa el resultado tal cual sale: si la hipótesis no se cumple, lo dice.
"""
import argparse
import csv
import math
import statistics
import sys
from itertools import groupby
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.evaluate_dataset import confusion_metrics   # noqa: E402

SPEED_GAIN_TARGET = 0.25     # +25 %
SENSITIVITY_TARGET = 0.95


# ------------------------------------------------------------------ Wilcoxon
def _average_ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks, ties = [0.0] * len(values), []
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        ties.append(j - i + 1)
        i = j + 1
    return ranks, ties


def wilcoxon_signed_rank(diffs, alternative="two-sided"):
    """Prueba de Wilcoxon de rangos con signo (ceros descartados). Devuelve (W+, p, método).

    Exacta si n <= 50 y no hay empates; aproximación normal con corrección por empates si no
    (mismo criterio que scipy.stats.wilcoxon con method='auto', sin corrección de continuidad).
    """
    d = [x for x in diffs if x != 0]
    n = len(d)
    if n == 0:
        return 0.0, 1.0, "sin diferencias"
    ranks, ties = _average_ranks([abs(x) for x in d])
    w_plus = sum(r for r, x in zip(ranks, d) if x > 0)

    if n <= 50 and max(ties) == 1:
        counts = [0] * (n * (n + 1) // 2 + 1)          # nº de subconjuntos por suma de rangos
        counts[0] = 1
        for r in range(1, n + 1):
            for s in range(len(counts) - 1, r - 1, -1):
                counts[s] += counts[s - r]
        total, w = 2 ** n, int(round(w_plus))
        p_ge = sum(counts[w:]) / total                 # P(W+ >= w)
        p_le = sum(counts[:w + 1]) / total             # P(W+ <= w)
        if alternative == "greater":
            p = p_ge
        elif alternative == "less":
            p = p_le
        else:
            p = min(1.0, 2 * min(p_ge, p_le))
        return w_plus, p, "exacta"

    mean = n * (n + 1) / 4.0
    var = n * (n + 1) * (2 * n + 1) / 24.0 - sum(t ** 3 - t for t in ties) / 48.0
    if var <= 0:
        return w_plus, 1.0, "aproximación normal"
    z = (w_plus - mean) / math.sqrt(var)
    cdf = lambda x: 0.5 * math.erfc(-x / math.sqrt(2))
    if alternative == "greater":
        p = 1 - cdf(z)
    elif alternative == "less":
        p = cdf(z)
    else:
        p = 2 * min(cdf(z), 1 - cdf(z))
    return w_plus, min(1.0, p), "aproximación normal"


# ------------------------------------------------------------------ datos
def load(path):
    with open(path, newline="", encoding="utf-8") as f:
        return {(r["video"], r["clase"]): r for r in csv.DictReader(f)}


def counts_of(rows):
    c = {"TP": 0, "FN": 0, "FP": 0, "TN": 0}
    for r in rows:
        c[r["resultado"]] += 1
    return c


def fmt(x, nd=1):
    return "n/d" if x != x else f"{x:.{nd}f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pose_csv")
    ap.add_argument("gmm_csv")
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--latex", action="store_true", help="imprime filas de tabla en LaTeX")
    args = ap.parse_args()

    pose, gmm = load(args.pose_csv), load(args.gmm_csv)
    keys = sorted(set(pose) & set(gmm))
    if set(pose) != set(gmm):
        print(f"AVISO: solo {len(keys)} videos están en ambos CSV "
              f"(pose={len(pose)}, gmm={len(gmm)}); se comparan los comunes.\n")
    if not keys:
        sys.exit("No hay videos en común entre los dos CSV.")

    pf = [float(pose[k]["fps"]) for k in keys]
    gf = [float(gmm[k]["fps"]) for k in keys]
    n = len(keys)

    # --- exactitud
    mp = confusion_metrics(counts_of([pose[k] for k in keys]))
    mg = confusion_metrics(counts_of([gmm[k] for k in keys]))
    print(f"Videos comparados: {n}\n")
    print(f"{'Métrica':<16}{'Pose (propuesto)':>18}{'GMM (base)':>14}")
    for name, key in (("Sensibilidad", "sensibilidad"), ("Especificidad", "especificidad"),
                      ("Precisión", "precision"), ("F1", "f1")):
        print(f"{name:<16}{fmt(mp[key] * 100):>17}%{fmt(mg[key] * 100):>13}%")

    # --- velocidad
    med_p, med_g = statistics.median(pf), statistics.median(gf)
    gain = med_p / med_g - 1.0
    print(f"\nFPS mediana: pose={med_p:.1f}  gmm={med_g:.1f}  -> variación de la mediana: {gain * 100:+.1f} %")

    d_two = [a - b for a, b in zip(pf, gf)]
    _, p_two, how_two = wilcoxon_signed_rank(d_two, "two-sided")
    d_margin = [a - (1 + SPEED_GAIN_TARGET) * b for a, b in zip(pf, gf)]
    _, p_gain, how_gain = wilcoxon_signed_rank(d_margin, "greater")
    print(f"Wilcoxon pareado (pose vs gmm, bilateral):      p = {p_two:.4f}  [{how_two}]")
    print(f"Wilcoxon H1: FPS_pose > {1 + SPEED_GAIN_TARGET:.2f} x FPS_gmm (unilateral): p = {p_gain:.4f}  [{how_gain}]")
    if n < 6:
        print(f"AVISO: con n={n} pares la prueba de Wilcoxon no puede alcanzar p < 0,05; amplía la muestra.")

    # --- veredicto
    speed_ok = gain >= SPEED_GAIN_TARGET and p_gain < args.alpha
    sens_ok = mp["sensibilidad"] >= SENSITIVITY_TARGET
    print("\n=== Veredicto sobre la hipótesis ===")
    print(f"Velocidad (+{SPEED_GAIN_TARGET * 100:.0f} % y p < {args.alpha}): "
          f"{'SE CUMPLE' if speed_ok else 'NO SE CUMPLE'}")
    print(f"Sensibilidad >= {SENSITIVITY_TARGET * 100:.0f} %: "
          f"{'SE CUMPLE' if sens_ok else 'NO SE CUMPLE'} ({fmt(mp['sensibilidad'] * 100)} %)")
    print("Hipótesis completa: " + ("CONFIRMADA" if speed_ok and sens_ok else "NO CONFIRMADA"))
    if gain < 0:
        print("Nota: el método GMM resultó más rápido. Es un resultado legítimo y debe reportarse "
              "como tal en el Capítulo VII (p.ej. discutiendo que GMM es más barato pero menos "
              "robusto frente a oclusión, personas inmóviles absorbidas por el fondo y cambios de luz).")

    if args.latex:
        print("\n% --- filas LaTeX ---")
        for name, key in (("Sensibilidad", "sensibilidad"), ("Especificidad", "especificidad")):
            print(f"{name} & {fmt(mp[key] * 100)}\\,\\% & {fmt(mg[key] * 100)}\\,\\% \\\\")
        print(f"FPS (mediana) & {med_p:.1f} & {med_g:.1f} \\\\")
        print(f"Wilcoxon bilateral ($n={n}$) & \\multicolumn{{2}}{{c}}{{$p = {p_two:.4f}$}} \\\\")


if __name__ == "__main__":
    main()

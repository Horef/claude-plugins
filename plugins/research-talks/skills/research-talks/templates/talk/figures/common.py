"""Shared by the picture scripts: a figure drawn at its size on the slide, saved as a vector PDF beside the script.

    from common import figure, save, ACCENT, CONTRAST
    fig, ax = figure(74, 52)            # mm; \\plot{name} then shows it 1:1, so 8 pt here is 8 pt on the slide
    ...
    save(fig, "name")                   # figures/name.pdf

num("name") is a value from numbers.tex, so that a result drawn in a picture is not typed a second time. A script that computes results
writes them as \\defnum lines to its own <x>_numbers.tex, which talk.tex reads with \\input. A picture holds data, axes, units and labels. The title and the sentences are in talk.tex."""
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

INK, INK2, MUTED, ACCENT, CONTRAST = "#1f1f1f", "#555555", "#8a8a8a", "#005288", "#b34e00"      # as in beamerthemetalk.sty
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica", "Arial", "TeX Gyre Heros", "DejaVu Sans"], "font.size": 8,
    "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "text.color": INK, "axes.labelcolor": INK,
    "lines.linewidth": 1.6, "pdf.fonttype": 42, "legend.frameon": False})


def num(name):
    text = (Path(__file__).resolve().parent.parent / "numbers.tex").read_text(encoding="utf-8")
    values = dict(re.findall(r"(?m)^\s*\\defnum\{(.*?)\}\{(.*?)\}", text))
    if name not in values:
        raise SystemExit(f"no number '{name}' in numbers.tex")
    return float(values[name].replace(",", ""))


def figure(width_mm, height_mm, **kw):
    return plt.subplots(figsize=(width_mm / 25.4, height_mm / 25.4), layout="constrained", **kw)


def save(fig, name):
    fig.savefig(Path(__file__).resolve().parent / f"{name}.pdf")
    plt.close(fig)

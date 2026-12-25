"""One circuit in several states (small multiples): boxes and signed connections drawn by N.nuclei, the same nodes
and edges twice, with another `activity` and a dead nucleus; line width carries the activity, silent
connections stay as dashed gray lines, and the figure says that it is a schematic.

Origin: the direct/indirect pathway model of the basal ganglia (Albin et al. 1989; DeLong 1990)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sciencefig import Canvas, style as S, neuro as N

NODES = {"Cortex": (1.05, 0, {"w": 272}), "D2 cells": (0, 1.3, {"hue": S.PURPLE}), "D1 cells": (1, 1.3, {"hue": S.GREEN}),
         "SNc": (0.5, 2.35, {"w": 48, "hue": S.ORANGE}), "GPe": (0, 2.9), "STN": (0, 3.9), "GPi": (1, 4.8), "Thalamus": (2.05, 2.9)}
EDGES = [("Cortex", "D2 cells", "exc"), ("Cortex", "D1 cells", "exc"), ("D2 cells", "GPe", "inh"), ("GPe", "STN", "inh"),
         ("STN", "GPi", "exc"), ("D1 cells", "GPi", "inh"), ("GPi", "Thalamus", "inh", "hv"), ("Thalamus", "Cortex", "exc"),
         ("SNc", "D2 cells", "inh", "diag"), ("SNc", "D1 cells", "exc", "diag")]
LOSS = {("D2 cells", "GPe"): 2.2, ("GPe", "STN"): 0.4, ("STN", "GPi"): 2.0, ("D1 cells", "GPi"): 0.4,
        ("GPi", "Thalamus"): 2.4, ("Thalamus", "Cortex"): 0.4}


def draw():
    c = Canvas(640, 372, "nuclei-circuit")
    for x0, title, state in ((62, "Healthy", {}), (382, "Without dopamine", dict(activity=LOSS, off=("SNc",)))):
        c.text(x0 + 103, 18, title, anchor="middle", bold=True)
        N.nuclei(c, x0, 44, NODES, EDGES, dx=98, **state)
    c.source_tag("Schematic")
    return c


if __name__ == "__main__":
    print("\n".join(draw().lint()) or "lint clean")

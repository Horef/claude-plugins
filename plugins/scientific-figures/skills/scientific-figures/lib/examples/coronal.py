"""Anatomy component: the brain in coronal section, neutral tissue with only the structures the figure is about in
colour, labelled with callout_column so that leaders never cross.

Origin: general anatomy (Kandel et al., Fig. 38-1 shows the same level)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sciencefig import Canvas, style as S, anatomy as An


def draw():
    c = Canvas(660, 344, "coronal")
    hue = {"gpe": S.INH, "gpi": S.INH, "stn": S.EXC, "substantia_nigra": S.ORANGE}
    An.coronal_section(c, 214, 18, h=290, side="left")
    a = An.coronal_section(c, 214, 18, h=290, highlight=hue)
    c.callout_column([(a["cortex"], "Cortex"), (a["caudate"], "Caudate nucleus"), (a["internal_capsule"], "Internal capsule"),
                      (a["putamen"], "Putamen"), (a["gpe"], "Globus pallidus, external"), (a["gpi"], "Globus pallidus, internal"),
                      (a["thalamus"], "Thalamus"), (a["stn"], "Subthalamic nucleus"), (a["substantia_nigra"], "Substantia nigra")],
                     462, 30, 318)
    c.source_tag("Schematic, not to scale")
    return c


if __name__ == "__main__":
    print("\n".join(draw().lint()) or "lint clean")

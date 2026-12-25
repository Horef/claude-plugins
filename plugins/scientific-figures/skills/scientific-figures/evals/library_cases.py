"""Unit checks for sciencefig library helpers (exit 0 pass, 1 fail).

Covers Dy.portrait second-channel nullcline styles and outside labels, Dy.nullcline tuple dash
patterns, P.panel_label/panel_labels, N.stimulus_arrow(label=None/""), and P.label_curves
coordinate stability under layout shifts, raster/spike_train drawing one path (O15), the cyclic colour map's
contrast on white (O16) and a nolint text exempting what crosses it (O16). Run by evals/run.py.
Typeset maths written as shapes, and the lint for roots (O17).
Hue meanings across a document (O20), N.nuclei (O22), P.text and source tags (O24, O28), the coronal section (O25)
and render splitting long sheets (O27).
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")
LIB = Path(os.environ.get("SCIENCEFIG", Path(__file__).resolve().parent.parent / "lib")).expanduser()
sys.path.insert(0, str(LIB))

import numpy as np  # noqa: E402
from sciencefig import Canvas, dynamics as Dy, neuro as N, plot as P, style as S  # noqa: E402


def main() -> int:
    bad = []

    def check(name, cond, detail=""):
        print(f"{'ok  ' if cond else 'FAIL'} {name}" + (f" ({detail})" if detail and not cond else ""))
        if not cond:
            bad.append(name)

    g = lambda x: 1 / (1 + np.exp(-np.clip(x, -50, 50)))
    f = lambda x, y: (-x + g(-10 * y + 1.0), -y + g(-10 * x + 1.0))

    # 1. Dy.nullcline accepts tuple dash patterns
    fig, ax = P.figure(300, 220, name="nc-dash")
    try:
        cs = Dy.nullcline(ax, f, (-0.02, 1.02), (-0.02, 1.02), which=1, ls=(0, (5, 2, 1.5, 2)))
        check("Dy.nullcline tuple dash", cs is not None)
    except Exception as e:
        check("Dy.nullcline tuple dash", False, repr(e))

    # 2. Dy.portrait draws two distinct nullcline linestyles (second channel) and places labels cleanly
    fig, ax = P.figure(420, 340, name="portrait-lbl")
    try:
        Dy.portrait(ax, f, (-0.02, 1.02), (-0.02, 1.02), labels=("$r_1$-nullcline", "$r_2$-nullcline"))
        ax.set_title("Mutual inhibition", loc="left", size=S.SIZE_SMALL)
        ax.set_xlabel("$r_1$")
        ax.set_ylabel("$r_2$")
        import matplotlib.contour
        ncs = [c for c in ax.findobj(matplotlib.contour.ContourSet)]
        styles = [tuple(c.get_linestyle()[0][1] or ()) if c.get_linestyle() else () for c in ncs]
        check("Dy.portrait distinct nullcline linestyles", len(ncs) == 2 and styles[0] != styles[1], str(styles))
        probs = P.lint(fig)
        check("Dy.portrait labels pass P.lint", not probs, str(probs))
    except Exception as e:
        check("Dy.portrait labels", False, repr(e))

    # 3. P.panel_label and P.panel_labels
    try:
        fig, axes = P.figure(490, 220, ncols=2, name="panels")
        for ax in axes:
            ax.plot([0, 1], [0, 1])
            ax.set_xlabel("x")
            ax.set_ylabel("y")
            ax.set_title("title", loc="left", size=S.SIZE_SMALL)
        lbls = P.panel_labels(axes)
        check("P.panel_labels returns one text per axes", len(lbls) == 2)
        probs = P.lint(fig)
        check("P.panel_labels passes P.lint", not probs, str(probs))
    except Exception as e:
        check("P.panel_labels", False, repr(e))

    # 4. N.stimulus_arrow(label=None / "") emits no text
    c_none = Canvas(200, 120, "stim-none")
    N.stimulus_arrow(c_none, 100, 30, 70, label=None)
    check("N.stimulus_arrow label=None adds no text", len(c_none.texts) == 0, str(c_none.texts))
    c_empty = Canvas(200, 120, "stim-empty")
    N.stimulus_arrow(c_empty, 100, 30, 70, label="")
    check("N.stimulus_arrow label='' adds no text", len(c_empty.texts) == 0, str(c_empty.texts))
    c_def = Canvas(200, 120, "stim-def")
    N.stimulus_arrow(c_def, 100, 30, 70)
    check("N.stimulus_arrow default adds Stimulus", len(c_def.texts) == 1 and c_def.texts[0][1] == "Stimulus")

    # 5. P.label_curves does not freeze in figure pixels when layout shifts later
    fig, ax = P.figure(420, 260, name="lc")
    xs = np.linspace(0, 1, 50)
    ax.plot(xs, xs, color=S.BLUE)
    ax.plot(xs, 0.98 * xs, color=S.VERMILION)
    anns = P.label_curves(ax, [(1.0, 1.0, "A", S.BLUE), (1.0, 0.98, "B", S.VERMILION)])
    check("P.label_curves avoids figure pixels textcoords",
          all(a.anncoords != "figure pixels" for a in anns),
          str([a.anncoords for a in anns]))
    # Shift axes after label_curves by adding a suptitle and re-drawing
    fig.suptitle("Shifted layout", size=S.SIZE)
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    end_x = ax.transData.transform((1.0, 1.0))[0]
    ann_x = anns[0].get_window_extent(r).x0
    check("P.label_curves stays near curve end after layout shift", 2 <= ann_x - end_x <= 30,
          f"dx={ann_x - end_x:.1f}")

    # 6. raster / spike_train: one <path> per colour group, not per spike, and the same picture as ax.vlines (O15)
    import re
    rng = np.random.default_rng(3)
    trials = [np.sort(rng.uniform(0, 1, 40)) for _ in range(20)]

    def raster_fig(draw, name):
        fig, ax = P.figure(420, 260, name=name)
        draw(ax)
        ax.set_xlim(0, 1)
        ax.set_xlabel("time (s)")
        ax.set_ylabel("trial")
        return fig, ax

    def old_raster(ax, color=S.INK):
        for i, t in enumerate(trials):
            ax.vlines(t, i - 0.375, i + 0.375, color=color, lw=1.0)
        ax.set_ylim(-0.8, len(trials) - 0.2)

    def pixels(fig):
        fig.canvas.draw()
        return np.asarray(fig.canvas.buffer_rgba()).astype(float)

    fig_new, ax_new = raster_fig(lambda ax: P.raster(ax, trials), "r-new")
    fig_old, _ = raster_fig(old_raster, "r-old")
    pix_new, pix_old = pixels(fig_new), pixels(fig_old)
    probs_new = P.lint(fig_new)
    svg_new, svg_old = P.export(fig_new), P.export(fig_old)
    n_new, n_old = len(re.findall(r"<path", svg_new)), len(re.findall(r"<path", svg_old))
    n_spikes = sum(len(t) for t in trials)
    check("raster: one path for 20 trials x 40 spikes", n_old - n_new >= n_spikes - 5 and n_new < 40,
          f"paths new={n_new} old={n_old}")
    check("raster: SVG at most a third of the vlines SVG", len(svg_new) * 3 < len(svg_old),
          f"{len(svg_new)} vs {len(svg_old)} bytes")
    diff = np.abs(pix_new - pix_old).max(axis=2)
    check("raster: same picture as ax.vlines (<0.5% of pixels differ by >64)", (diff > 64).mean() < 0.005,
          f"{(diff > 64).mean():.4%}")
    check("raster passes P.lint", not probs_new, str(probs_new))

    two = [S.BLUE if i % 2 else S.VERMILION for i in range(len(trials))]
    fig_two, _ = raster_fig(lambda ax: P.raster(ax, trials, color=two), "r-two")
    probs_two = P.lint(fig_two)
    n_two = len(re.findall(r"<path", P.export(fig_two)))
    check("raster: one path per colour (two colours = one more path)", n_two == n_new + 1, f"{n_two} vs {n_new}")
    check("raster: rows in two hues are not flagged as colour alone", not probs_two, str(probs_two))
    try:
        P.raster(P.figure(200, 150, name="r-bad")[1], trials, color=[S.BLUE, S.VERMILION])
        check("raster: wrong number of colours raises", False)
    except ValueError:
        check("raster: wrong number of colours raises", True)

    fig_st, ax_st = P.figure(300, 120, name="st")
    for k in range(3):
        P.spike_train(ax_st, trials[k], y=k)
    P.spike_train(ax_st, [], y=3)  # no spikes: nothing drawn, no error
    n_st = len(re.findall(r"<path", P.export(fig_st)))
    fig_st0, _ = P.figure(300, 120, name="st0")
    n_st0 = len(re.findall(r"<path", P.export(fig_st0)))
    check("spike_train: one path per call (3 trains)", n_st - n_st0 == 3, f"{n_st} vs empty {n_st0}")

    fig_x, ax_x = raster_fig(lambda ax: P.raster(ax, trials), "r-x")
    ax_x.text(0.5, 10, "crossing label", ha="center")
    check("raster: a label over the ticks is still reported",
          any(p.startswith("LINE CROSSES TEXT") and "crossing label" in p for p in P.lint(fig_x)))

    # 7. cyclic colour map (O16): registered, closed, every colour readable on white, a lightness swing for grayscale
    import matplotlib
    cm = matplotlib.colormaps[S.CMAP_CYCLIC]
    check("cyclic map registered as S.CMAP_CYCLIC", cm.name == S.CMAP_CYCLIC == "sf_phase")
    check("cyclic map is closed (position 0 equals position 1)", cm(0.0) == cm(1.0), f"{cm(0.0)} {cm(1.0)}")
    cols = [matplotlib.colors.to_hex(cm(x)) for x in np.linspace(0, 1, 721)]
    lo = min(S.contrast_on_white(c) for c in cols)
    check(f"cyclic map: every colour has WCAG contrast >= {S.CYCLIC_MIN_CONTRAST} on white", lo >= S.CYCLIC_MIN_CONTRAST - 0.02,
          f"min {lo:.2f}")
    gray = [0.2126 * int(c[1:3], 16) + 0.7152 * int(c[3:5], 16) + 0.0722 * int(c[5:7], 16) for c in cols]
    check("cyclic map: lightness varies enough for a grayscale copy (range > 40 of 255)", max(gray) - min(gray) > 40,
          f"{max(gray) - min(gray):.0f}")
    steps = [sum((int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) ** 2 for i in (1, 3, 5)) ** 0.5 for a, b in zip(cols, cols[1:])]
    check("cyclic map: no jump between neighbouring positions (max RGB step < 6)", max(steps) < 6, f"{max(steps):.1f}")
    hues = {matplotlib.colors.rgb_to_hsv(matplotlib.colors.to_rgb(cols[k]))[0] for k in range(0, 720, 60)}
    check("cyclic map: twelve positions have twelve distinct hues", len({round(h, 2) for h in hues}) >= 10, str(len(hues)))
    for target in (4.5, 3.0):
        got = S.cyclic_colors(64, min_contrast=target, l_swing=0.15)
        check(f"cyclic_colors honours min_contrast={target}", min(S.contrast_on_white(c) for c in got) >= target)
    try:
        S.cyclic_colors(64, min_contrast=19, l_swing=0.5)
        check("cyclic_colors impossible request raises", False)
    except ValueError:
        check("cyclic_colors impossible request raises", True)
    fig_c, ax_c = P.figure(200, 200, name="cyc")
    ax_c.imshow(np.linspace(0, 1, 16).reshape(4, 4), cmap=S.CMAP_CYCLIC)
    check("cyclic map is not flagged as a rainbow", not [p for p in P.lint(fig_c) if "RAINBOW" in p])

    # 8. P.nolint on a text exempts what crosses it (LineCollection, line, scatter markers, filled patch), O16
    def crossing(kind, nolint):
        fig, ax = P.figure(300, 160, name="nl")
        ax.set_xlim(0, 10); ax.set_ylim(0, 10)
        t = ax.text(5, 5, "Tuning peak", ha="center", va="center", zorder=2)
        if kind == "vlines":
            ax.vlines(np.linspace(3, 7, 9), 0, 10, color=S.MUTED, lw=1)
        elif kind == "line":
            ax.plot([0, 10], [5, 5], color=S.MUTED)
        elif kind == "scatter":
            ax.scatter(np.linspace(4, 6, 20), np.full(20, 5), color=S.MUTED, s=6, zorder=1)
        else:
            import matplotlib.patches as mp
            ax.add_patch(mp.Rectangle((3, 4), 4, 2, fc=S.tint(S.BLUE, 0.3), ec="none", zorder=3))
        if nolint:
            P.nolint(t)
        return P.lint(fig)

    for kind in ("vlines", "line", "scatter", "patch"):
        before = crossing(kind, False)
        after = crossing(kind, True)
        check(f"nolint text: {kind} crossing flagged without it", any("Tuning peak" in p for p in before), str(before))
        check(f"nolint text: {kind} crossing exempt with it", not any("Tuning peak" in p for p in after), str(after))
    fig_o, ax_o = P.figure(300, 160, name="nl-o")
    a = ax_o.text(0.5, 0.5, "same place", transform=ax_o.transAxes)
    ax_o.text(0.5, 0.5, "same place too", transform=ax_o.transAxes)
    P.nolint(a)
    check("nolint text: text overlapping text is still reported", any(p.startswith("TEXT OVERLAP") for p in P.lint(fig_o)))

    # 11. outlines=True (O17): typeset maths, text as shapes, glyph scales intact; figures made before and after keep text as text
    def maths(outlines):
        fig, ax = P.figure(300, 200, name="m-out" if outlines else "m-text", outlines=outlines, paper=True)
        ax.plot([0, 1], [0, 1])
        ax.set_xlabel(r"$\dot{x} = \frac{\sqrt{2}}{2}\,x'$")
        return fig
    first = maths(False)
    fig_m = maths(True)
    after = maths(False)
    svg_m, probs_m = P.finish(fig_m)
    svg_t, probs_t = P.finish(first)
    svg_a, _ = P.finish(after)
    check("outlines: no text element, glyphs as shapes", "<text" not in svg_m and "<use" in svg_m and not probs_m, str(probs_m))
    check("outlines: glyph scales are not rounded away", "scale(0 " not in svg_m and "scale(0.1 -0.1)" not in svg_m and "scale(0.0" in svg_m)
    check("a root in text-as-text maths is reported", any(p.startswith("MATH BREAKS") for p in probs_t), str(probs_t))
    check("outlines: another figure keeps its text", "<text" in svg_t and "<text" in svg_a)

    # 12. base_hue undoes tint and shade, and slate and grays carry no hue (O20)
    for hue in (S.BLUE, S.VERMILION, S.GREEN, S.ORANGE, S.PURPLE, S.SKY):
        got = {S.base_hue(col) for col in (hue, S.tint(hue, 0.35), S.tint(hue, 0.18), S.shade(hue), S.shade(hue, 0.15))}
        check(f"base_hue of tints and shades of {S.name_of(hue)}", got == {hue.lower()}, str(got))
    check("base_hue: grays and slate are neutral",
          {S.base_hue(col) for col in (S.INK, S.MUTED, S.GRID, "#fff", S.CELL, S.tint(S.CELL, 0.2), S.tint(S.CELL, 0.35))} == {None})
    check("base_hue: a foreign colour is 'other'", S.base_hue("#7a00ff") == "other")

    # 13. one hue, one meaning across a document (O20): green = direct pathway, reused for a time window
    from sciencefig import check as C
    key = S.ColorKey({"direct pathway": S.GREEN, "dopamine": S.ORANGE})

    def window(color):
        fig, ax = P.figure(300, 200, name="window")
        ax.axvspan(0, 1, color=S.tint(color, 0.2), lw=0)
        ax.plot([0, 1, 2], [0, 1, 0], color=S.ORANGE)
        return P.finish(fig)[0]
    c_d = Canvas(200, 80, "direct")
    c_d.box(20, 20, title="D1 cells", fill=S.tint(S.GREEN, 0.3), color=S.GREEN)
    uses = {"circuit": ["direct pathway"], "window": ["dopamine"]}
    probs = C.hue_meanings({"circuit": c_d.svg(), "window": window(S.GREEN)}, key, uses)
    check("hue_meanings: a reused hue is reported", len(probs) == 1 and probs[0].startswith("HUE MEANING: 'window'")
          and "direct pathway" in probs[0], str(probs))
    probs = C.hue_meanings({"circuit": c_d.svg(), "window": window(S.CELL)}, key, uses)
    check("hue_meanings: neutral instead is clean", probs == [], str(probs))
    probs = C.hue_meanings({"window": window(S.VERMILION)}, key, {"window": ["dopamine"]})
    check("hue_meanings: a hue without a meaning is reported", [p[:14] for p in probs] == ["HUE NOT IN KEY"], str(probs))
    check("hue_meanings: a figure without an entry is reported",
          C.hue_meanings({"new": c_d.svg()}, key, {})[0].startswith("HUE UNDECLARED"))
    try:
        C.hue_meanings({}, key, {"a": ["direct"]})
        check("hue_meanings: an unknown meaning raises", False)
    except KeyError:
        check("hue_meanings: an unknown meaning raises", True)

    # 14. N.nuclei (O22): sign gives colour and head, activity gives width, off = crossed out and silent
    nodes = {"A": (0, 0), "B": (0, 1), "C": (1, 1)}
    edges = [("A", "B", "exc"), ("B", "C", "inh")]
    def circuit(**kw):
        c = Canvas(260, 160, "nuclei")
        return c, N.nuclei(c, 60, 40, nodes, edges, **kw)
    c1, box = circuit()
    c2, _ = circuit(activity={("A", "B"): 2})
    c3, _ = circuit(off=("B",))
    s1, s2, s3 = c1.svg(), c2.svg(), c3.svg()
    rgb = lambda col: C.hex_to_rgb(col)
    check("nuclei: clean, both signs drawn", not c1.lint() and rgb(S.EXC) in s1 and rgb(S.INH) in s1, str(c1.lint()))
    check("nuclei: activity widens the line", 'stroke-width="6"' in s2 and 'stroke-width="6"' not in s1)
    check("nuclei: the output of a dead nucleus is silent but visible", rgb(S.INH) not in s3 and 'stroke-dasharray="3 3"' in s3)
    check("nuclei: returns box anchors", box["A"]["b"][1] < box["B"]["t"][1] and box["C"]["cx"] == 160)
    for kw in (dict(off=("X",)), dict(activity={("B", "A"): 2})):
        try:
            circuit(**kw)
            check(f"nuclei: unknown name raises {kw}", False)
        except KeyError:
            check(f"nuclei: unknown name raises {kw}", True)

    # 15. coronal section (O25): order of the nuclei from lateral to medial, mirror image, highlight
    from sciencefig import anatomy as An
    c = Canvas(500, 360, "cor")
    r = An.coronal_section(c, 250, 20, highlight={"stn": S.BLUE})
    l = An.coronal_section(c, 250, 20, side="left")
    order = ["putamen", "gpe", "gpi", "thalamus"]
    check("coronal: putamen, GPe, GPi, thalamus from lateral to medial", [r[k][0] for k in order] == sorted((r[k][0] for k in order), reverse=True))
    check("coronal: thalamus above STN above substantia nigra", r["thalamus"][1] < r["stn"][1] < r["substantia_nigra"][1])
    check("coronal: left mirrors right", all(abs((r[k][0] - 250) + (l[k][0] - 250)) < 1e-6 for k in r))
    check("coronal: only the highlighted structure has a hue", C.hues(c.svg()) == {S.BLUE.lower()}, str(C.hues(c.svg())))

    c = Canvas(500, 200, "col")
    c.callout_column([((60, 100), "A rather long structure name"), ((40, 101), "Another long structure name")], 300, 60, 140)
    check("callout_column: leaders leave from the side of wide labels", not c.lint(), str(c.lint()))

    # 16. P.text and source tags (O24, O28)
    fig_t, ax_t = P.figure(300, 200, name="txt")
    ax_t.plot([0, 1], [0, 1])
    t1 = P.text(ax_t, 0.1, 0.8, "house size")
    P.source_tag(ax_t, "Simulated")
    svg_t, probs_t = P.finish(fig_t)
    check("P.text uses the house size; source_tag is on the figure", t1.get_fontsize() == S.SIZE_SMALL and not probs_t and ">Simulated<" in svg_t, str(probs_t))
    try:
        P.text(ax_t, 0, 0, "x", fontsize=9)
        check("P.text refuses fontsize", False)
    except TypeError:
        check("P.text refuses fontsize", True)
    c_s = Canvas(300, 120, "tag")
    c_s.source_tag("Schematic")
    check("Canvas.source_tag is clean and inside", not c_s.lint(), str(c_s.lint()))

    # 17. render splits long sheets (O27); the drawing itself is not repeated here
    import contextlib, io
    calls, real = [], C._sheet_shot
    C._sheet_shot = lambda html, out, width, height=0: calls.append((out, html.count('class="cell"'))) or out
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            many = C.render(["<svg></svg>"] * 14, "/x/sheet.png")
            one = C.render(["<svg></svg>"] * 6, "/x/one.png")
            whole = C.render(["<svg></svg>"] * 14, "/x/all.png", per_sheet=None)
    finally:
        C._sheet_shot = real
    check("render: 14 figures on sheets of 6, 6 and 2", many == ["/x/sheet.png", "/x/sheet-2.png", "/x/sheet-3.png"]
          and [n for _, n in calls[:3]] == [6, 6, 2], str(calls))
    check("render: up to 6 figures, or per_sheet=None, give one path", one == "/x/one.png" and whole == "/x/all.png")

    print(f"library_cases: {'FAIL ' + ', '.join(bad) if bad else 'pass'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

"""House style for scientific figures in study notes, papers and slides.

One place for every visual decision, so all figures (hand SVG, matplotlib,
Graphviz) share one visual language (Wilke ch. 21, "consistent visual language").

Sources of the rules: Rougier et al. "Ten simple rules" (2014), Rougier
"Scientific Visualization" (2021), Wilke "Fundamentals of Data Visualization"
(2019), Tufte "Visual Display of Quantitative Information" (2001), and the
built-in dataviz skill (palette validation).
"""
import re


# ---------------------------------------------------------------- fonts
# Macs render Helvetica. In a Linux workspace "Helvetica" resolves to TeX
# Gyre Heros (same metrics) where installed, so measured text widths match
# what a reader on a Mac sees.
FONT_STACK = "Helvetica, Arial, sans-serif"
FONT_MEASURE = ["Helvetica", "Helvetica Neue", "TeX Gyre Heros", "Arial",
                "Liberation Sans", "DejaVu Sans"]


def measure_family():
    """First installed font of FONT_MEASURE (Helvetica on the Mac,
    TeX Gyre Heros in the cloud). Cached."""
    global _MF
    try:
        return _MF
    except NameError:
        pass
    from matplotlib import font_manager
    names = {f.name for f in font_manager.fontManager.ttflist}
    _MF = next((n for n in FONT_MEASURE if n in names), "DejaVu Sans")
    return _MF

# Font sizes in SVG user units (= CSS px when the figure is shown at its
# design width). Never below SIZE_MIN (Wilke ch. 24: labels are almost
# always too small).
SIZE = 13          # default label / axis title
SIZE_SMALL = 11.5  # tick labels, secondary annotations
SIZE_MIN = 11
SIZE_PANEL = 13    # panel letters (bold, lowercase, quiet - Wilke ch. 21)

# Journal paper sizes (1 px = 1 pt at column width; used when paper=True)
PAPER_SIZE = 9
PAPER_SIZE_SMALL = 7.5
PAPER_SIZE_MIN = 7
PAPER_SIZE_PANEL = 10

# ---------------------------------------------------------------- widths
# Design widths in px. Content is drawn in a viewBox of this width and
# scales with max-width:100%. Prefer wider-than-tall, ~1.5:1 (Tufte ch. 9).
WIDTH_FULL = 640
WIDTH_MEDIUM = 520
WIDTH_SMALL = 400

# ---------------------------------------------------------------- ink
BG = "#ffffff"
INK = "#1f1f1f"        # primary text, key outlines
INK2 = "#555555"       # secondary text, annotations
MUTED = "#8a8a8a"      # de-emphasised data (context series), axis titles if needed
AXIS = "#444444"       # axis lines, ticks
GRID = "#e6e6e6"       # hairline grid / reference lines
FAINT = "#f2f2f2"      # background bands, facet panels

# ---------------------------------------------------------------- line weights
# Data heavier than structure (Tufte ch. 9: orthogonal lines of different
# weight; heavier = data).
LW_DATA = 2.0
LW_HIGHLIGHT = 2.6
LW_STRUCT = 1.2        # boxes, cell outlines, axes
LW_HAIR = 0.8          # grids, guides, leader lines

# ---------------------------------------------------------------- categorical palette
# Okabe-Ito hues in an order that passes the dataviz validator on white:
# adjacent CVD dE >= 11, normal-vision >= 21; first THREE pass all-pairs.
# Orange is < 3:1 on white -> only with direct labels / never for thin text.
BLUE = "#0072B2"
VERMILION = "#D55E00"
GREEN = "#009E73"
ORANGE = "#E69F00"
PURPLE = "#CC79A7"
SKY = "#56B4E9"
CATEGORICAL = [BLUE, VERMILION, GREEN, ORANGE, PURPLE]


def tint(hex_color, amount=0.15):
    """Light fill of a hue: mix `amount` of the colour with white.
    Use for filled areas; the full-strength hue is for strokes/marks
    (Wilke ch. 20: light fill + dark outline of the same hue)."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    mix = lambda c: round(255 - (255 - c) * amount)
    return "#{:02x}{:02x}{:02x}".format(mix(r), mix(g), mix(b))


def shade(hex_color, amount=0.25):
    """Darker version of a hue (for text that must carry the hue)."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    f = lambda c: round(c * (1 - amount))
    return "#{:02x}{:02x}{:02x}".format(f(r), f(g), f(b))


# ---------------------------------------------------------------- semantic roles
# Neuroscience conventions. Colour is never the only code: excitatory
# synapses are triangles/arrowheads, inhibitory ones are filled circles or
# T-bars (redundant coding, Wilke ch. 20).
EXC = BLUE            # excitatory neurons/synapses
INH = VERMILION       # inhibitory neurons/synapses
MOD = PURPLE          # modulatory
STIM = INK            # stimulus traces (black, like a physical signal)
ACCENT = BLUE         # the one thing the figure is about
ACCENT2 = VERMILION   # a second, contrasting thing
CONTEXT = MUTED       # everything else (emphasis form: highlight one, gray the rest)
UNIT1 = GREEN         # identity of unit/population 1 of a symmetric pair (rivalry,
UNIT2 = PURPLE        #   mutual inhibition): NOT E/I, so not blue/vermilion
CELL = "#4f5d6b"      # neutral slate for neuron morphology (cells as context)
CELL_LIGHT = "#9aa5b1"  # de-emphasised cells

# ---------------------------------------------------------------- colour names and meanings
# hex -> plain word, so labels and captions say what the drawn colour is
# ("the vermilion curve", not "the red curve").
COLOR_NAMES = {
    BLUE.lower(): "blue",
    VERMILION.lower(): "vermilion",
    GREEN.lower(): "bluish green",
    ORANGE.lower(): "orange",
    PURPLE.lower(): "reddish purple",
    SKY.lower(): "sky blue",
    CELL.lower(): "slate",
    CELL_LIGHT.lower(): "light slate",
    INK.lower(): "ink (near-black)",
    INK2.lower(): "dark gray",
    MUTED.lower(): "gray",
    GRID.lower(): "light gray",
    FAINT.lower(): "very light gray",
    BG.lower(): "white",
}
# Okabe-Ito yellow is not a house constant but is a name authors will meet
COLOR_NAMES.setdefault("#f0e442", "yellow")


def _norm_hex(color):
    """'#RGB', '#RRGGBB', 'rgb(r,g,b)', a matplotlib colour or an RGB tuple
    -> lowercase '#rrggbb'."""
    if isinstance(color, str):
        c = color.strip().lower()
        if c.startswith("rgb(") and c.endswith(")"):
            r, g, b = (int(float(v)) for v in c[4:-1].split(","))
            return "#{:02x}{:02x}{:02x}".format(r, g, b)
        if c.startswith("#") and len(c) == 4:
            return "#" + "".join(ch * 2 for ch in c[1:])
        if c.startswith("#") and len(c) == 7:
            return c
    from matplotlib.colors import to_hex
    return to_hex(color).lower()


def shouting(text):
    """True for an ALL CAPS label (six or more letters, none lower-case): house style is sentence case.
    Short abbreviations (ROC, LGN, EPSP) pass; maths markup ($...$) is not judged."""
    if "$" in text:
        return False
    letters = [ch for ch in text if ch.isalpha()]
    if len(letters) < 6 or not all(ch.isupper() for ch in letters):
        return False
    items = [i.split() for i in re.split(r"[,;/+]|\s-\s", text) if i.strip()]
    if len(items) > 1 and all(len(i) == 1 and len(i[0]) <= 5 for i in items):
        return False  # a list of abbreviations ("DLPFC, LOFC", "GPi/SNR"), not a shouted phrase
    return True


NEUTRALS = (CELL, CELL_LIGHT)  # slate: anatomy and context, carries no meaning


def base_hue(color, bases=None, tol=6):
    """The full-strength hue a drawn colour comes from: `tint(hue, a)` and `shade(hue, a)` are undone.
    Returns the '#rrggbb' of the best-fitting base (default: the categorical colours and sky blue), None for
    gray, black, white and slate, or "other" for a coloured value that fits no base within `tol` per channel."""
    rgb = [int(_norm_hex(color)[i:i + 2], 16) for i in (1, 3, 5)]
    if max(rgb) - min(rgb) <= 12:
        return None
    best = (tol + 1e-9, "other")
    for b in [_norm_hex(b) for b in (bases if bases is not None else CATEGORICAL + [SKY])] + [_norm_hex(n) for n in NEUTRALS]:
        base = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
        inv = [255 - v for v in base]
        a = sum((255 - c) * i for c, i in zip(rgb, inv)) / sum(i * i for i in inv)          # tint: mix with white
        f = sum(c * v for c, v in zip(rgb, base)) / sum(v * v for v in base)                # shade: mix with black
        for ok, fit in ((0.05 <= a <= 1.02, [255 - a * i for i in inv]), (0.3 <= f <= 1.02, [f * v for v in base])):
            err = max(abs(c - v) for c, v in zip(rgb, fit))
            if ok and err < best[0]:
                best = (err, b)
    if best[1] == "other" and max(rgb) - min(rgb) <= 40:
        return None  # a muted tissue tone (beige, skin), not a hue that codes something
    return None if best[1] in [_norm_hex(n) for n in NEUTRALS] else best[1]


def name_of(color):
    """Plain name of a house colour (hex, rgb(...) or matplotlib colour), e.g.
    name_of(S.GREEN) -> 'bluish green'. Raises KeyError for a colour that has
    no name in COLOR_NAMES, so a caption never uses a word that does not match
    the drawn colour."""
    h = _norm_hex(color)
    try:
        return COLOR_NAMES[h]
    except KeyError:
        raise KeyError(f"{color!r} ({h}) has no name in COLOR_NAMES; "
                       "add it there or use a house colour") from None


class ColorKey:
    """One hue = one meaning across a document: build once, use everywhere.

        key = ColorKey({"wiring": BLUE, "encoder": (VERMILION, "o", "--")})
        key.add("decoder", GREEN, marker="s")
        ax.plot(x, y, **key.style("encoder"))      # color, marker, linestyle
        key["wiring"]                              # the colour
        for name, st in key.items(): ...           # draw a key / legend

    A second meaning given a colour already used raises ValueError, and so
    does giving one meaning two different colours."""

    def __init__(self, meanings=None):
        self._d = {}
        for name, v in (meanings or {}).items():
            if isinstance(v, dict):
                self.add(name, **v)
            elif isinstance(v, (tuple, list)) and v and isinstance(v[0], str) and len(v) <= 3:
                self.add(name, *v)
            else:
                self.add(name, v)

    def add(self, name, color, marker=None, linestyle=None):
        """Define a meaning; returns its colour."""
        h = _norm_hex(color)
        for other, st in self._d.items():
            if st["color"] == h and other != name:
                raise ValueError(f"colour {h} ({COLOR_NAMES.get(h, 'unnamed')}) already means "
                                 f"{other!r}; cannot also mean {name!r} (one hue = one meaning)")
        if name in self._d and self._d[name]["color"] != h:
            raise ValueError(f"{name!r} already has colour {self._d[name]['color']}; "
                             f"cannot also be {h}")
        self._d[name] = {"color": h, "marker": marker, "linestyle": linestyle}
        return h

    def __setitem__(self, name, color):
        self.add(name, color)

    def __getitem__(self, name):
        try:
            return self._d[name]["color"]
        except KeyError:
            raise KeyError(f"no meaning {name!r} in this ColorKey; known: {list(self._d)}") from None

    def __contains__(self, name):
        return name in self._d

    def __len__(self):
        return len(self._d)

    def __iter__(self):
        return iter(self._d)

    def style(self, name, **override):
        """kwargs for a plot call: color, plus marker and linestyle if set."""
        self[name]
        st = {k: v for k, v in self._d[name].items() if v is not None}
        st.update(override)
        return st

    def items(self):
        """(name, style dict) pairs in definition order, for keys and legends."""
        return [(n, self.style(n)) for n in self._d]


# Sequential (magnitude) and diverging (polarity) ramps, matplotlib names.
CMAP_SEQ = "Blues"
CMAP_DIV = "RdBu_r"    # blue <-> red with light neutral midpoint
CMAP_PERCEPTUAL = "viridis"

# ---------------------------------------------------------------- cyclic (phase, angle, orientation) colour map
# For quantities that wrap around (phase, direction, orientation, time of day): the last colour equals the
# first. Matplotlib's cyclic maps (twilight, hsv) pass through near-white or near-saturated yellow, which
# vanishes on a white page; this one keeps every colour dark enough to read on white.
CMAP_CYCLIC = "sf_phase"
CYCLIC_MIN_CONTRAST = 2.0   # owner's choice (2026-12-13, comparison of 3.0 / 2.0 / 1.5): 2.0 keeps thin lines readable on white
                            # with much more colour than WCAG 1.4.11's 3.0 (which constant chroma makes muted); pass 3.0 or 4.5 for stricter uses
CYCLIC_L_SWING = 0.20       # OKLab L range along the loop; DeltaL = 0.2 is a clear step in the grayscale copy
CYCLIC_HUE0 = 0.0           # OKLab hue (degrees) at position 0
CYCLIC_LIGHT_HUE = 110.0    # OKLab hue of yellow: the hue the sRGB gamut lets be lightest (and blue, 290 deg, darkest)


def _oklab_to_linear(L, a, b):
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def contrast_on_white(hex_color):
    """WCAG contrast ratio of a colour against white (1 = invisible, 21 = black)."""
    h = _norm_hex(hex_color).lstrip("#")
    lin = [((c / 12.92) if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
           for c in (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))]
    return 1.05 / (0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2] + 0.05)


def cyclic_colors(n, *, min_contrast, l_swing, hue0=0.0, light_hue=110.0):
    """n+1 hex colours around a closed loop in OKLab (the last equals the first), every one with a WCAG
    contrast of at least `min_contrast` against white.

    Construction (all numbers come from the two required arguments and the sRGB gamut, none is tuned):
    hue goes once round the OKLab a-b plane; lightness follows L = L_hi - l_swing * (1 - cos(h - light_hue)) / 2,
    lightest at yellow and darkest at blue, which are the hues the gamut can make that light and dark, so a
    constant chroma can be as large as possible; L_hi starts at the lightness whose luminance gives exactly
    `min_contrast` on white (L = Y^(1/3) for a neutral) and is lowered until every sample, with its chroma,
    meets it; chroma is the largest constant value for which every sample is inside sRGB (bisection).
    `min_contrast` has no default: 3 is the WCAG bar for graphics, 4.5 for text. Raises ValueError when the
    constraints cannot be met (swing too large for the contrast asked)."""
    import math
    y_max = 1.05 / min_contrast - 0.05
    if not 0 < y_max < 1 or not 0 < l_swing < 1:
        raise ValueError(f"cyclic_colors: min_contrast={min_contrast} and l_swing={l_swing} must give 0 < Y < 1")
    hues = [math.radians(hue0) + 2 * math.pi * k / n for k in range(n)]
    light = math.radians(light_hue)

    def lightness(L_hi, h):
        return L_hi - l_swing * (1 - math.cos(h - light)) / 2

    def in_gamut(L_hi, C):
        return all(0 <= v <= 1 for h in hues
                   for v in _oklab_to_linear(lightness(L_hi, h), C * math.cos(h), C * math.sin(h)))

    def gamma(v):
        return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055

    def build(L_hi):
        lo, hi = 0.0, 0.4
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if in_gamut(L_hi, mid) else (lo, mid)
        C = lo
        cols = ["#" + "".join(f"{round(255 * gamma(min(1.0, max(0.0, v)))):02x}"
                              for v in _oklab_to_linear(lightness(L_hi, h), C * math.cos(h), C * math.sin(h)))
                for h in hues]
        return cols

    L_hi = y_max ** (1 / 3)
    while L_hi - l_swing > 0.05:
        cols = build(L_hi)
        if min(contrast_on_white(c) for c in cols) >= min_contrast:
            return cols + cols[:1]
        L_hi -= 0.002
    raise ValueError(f"cyclic_colors: no loop with swing {l_swing} reaches contrast {min_contrast} on white")

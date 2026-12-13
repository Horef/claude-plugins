# paper-premark colour profile (shipped default: the owner's iPhone palette)

This file is the default. To use your own colours, copy it to `~/.config/paper-premark/profile.md` and edit: every layer line you keep there replaces the layer of the same name here; a layer you leave out keeps this default. It holds one person's choices, so it stays outside every repository. `python scripts/validate_marks.py --palette` prints the palette in use and where it came from; a malformed profile stops it with an error (exit 2), it never falls back quietly.

One line per layer, `- <layer>: <#RRGGBB>, <highlight|underline>[, limit <N>]` (text after `#` followed by a space is a comment). The layer names are fixed because the marking rules refer to them; the meaning of each layer is in SKILL.md. A `limit` is a hard maximum number of marks of that layer per paper, and `validate_marks.py` fails above it.

- red: #FC8C8C, highlight, limit 8   # must understand
- green: #99FC8C, highlight          # needed to follow the argument
- yellow: #FEE832, highlight         # lowest: supporting, caveat, speculation
- blue: #8CB9FC, highlight           # future directions / project
- ref: #808080, underline            # reference values: numbers, parameters, protocols; never highlight these
- skim: #D3D3D3, highlight           # skim-safe: highlight on the first line of the skippable part

The owner's Mac palette, if his marks use it (read the existing annotation colours with PyMuPDF `annot.colors['stroke']` and reuse them): yellow #FFFF0A, green #6CC056, red #F64376, blue #599EEE.

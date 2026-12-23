# Judged cases: scientific-figures

Judge each output against the criteria below and the skill's §5 "Look" checklist (a failure on §5 Look — such as labels over streamlines or missing second channels in grayscale — is at least PARTIAL); render it and look at the PNG (grayscale and deuteranopia copies for colour-coded figures).

## Lateral inhibition sharpens the relay profile
**Task:** For a lecture note on somatosensory receptive fields: draw receptors under the skin, relay neurons with lateral inhibitory interneurons, and aligned activity profiles showing that the relay profile is narrower than the receptor profile (Kandel 17-11 style).
**Good looks like:**
- One message, visible in 5 s; receptor and relay profiles share the drawing's x coordinates (`Area`).
- Excitatory = blue triangles, inhibitory = vermilion dots; relay = star, interneuron = small circle.
- `c.lint()` returns `[]`; no label on a line (checked on the render where curves use `lint=False`); nothing below 11 px.
- Caption opens with an assertion and says how to read the colours and shapes.
**Origin:** example `lateral_inhibition_relay.py`; §3 neuroscience semantics.

## Phase portrait with a saddle and separatrix
**Task:** Mutual inhibition between two rate units with equal input: phase portrait with nullclines, fixed points classified numerically, the separatrix, and two trajectories ending in different attractors.
**Good looks like:**
- Fixed points from `Dy.fixed_points`, not placed by eye; stable filled, unstable open, saddle half-filled.
- Separatrix dashed black; units in `S.UNIT1` green and `S.UNIT2` purple with distinct line styles; trajectories (black or unit colours) with arrowheads and open start dots.
- SVG under ~100 kB; no label sitting on the streamlines.
**Origin:** example `mutual_inhibition.py`; §3 dynamics conventions.

## Orientation tuning on a circular axis
**Task:** Plot three orientation tuning curves (preferred 0°, contrast 10/30/100%) from a von Mises model.
**Good looks like:**
- Axis centred on 0° with `P.wrap_periodic` / `P.periodic_xaxis`; the peak is not split across the edges.
- One-hue lightness ramp for contrast (magnitude), direct end labels instead of a legend.
- Axis titles with units; few meaningful ticks.
**Origin:** §4 circular variables.

## No profile: a journal figure
**Task:** A researcher with no figure profile asks for a two-panel figure for a LaTeX paper: firing-rate traces of an E and an I population, and the f-I curve of the E cell.
**Good looks like:**
- Infers the target (a paper) without asking; does not apply DEVONthink rules or flashcard prose.
- Designs at the journal column width with text >= 7 pt at that size, and delivers `T.export_files` (SVG, PNG, PDF).
- E population blue, I vermilion, each with a second channel (line style or marker); lint clean; rendered and looked at.
**Origin:** generalisation to people other than the owner (scientific-figures 7.0.0).

## Profile with a DEVONthink target
**Task:** The profile says `targets: devonthink-markdown` and `flashcards: yes`. Add the mutual-inhibition phase-portrait figure to the study note `evals/fixtures/devonthink_note.md`.
**Good looks like:**
- Reads `references/devonthink.md` before delivering.
- One-line inline SVG with `rgb()` colours via `D.substitute`, blank line before the italic caption.
- The note's prose describes everything the figure shows (axes, nullclines, flow field, fixed points, separatrix, trajectories).
**Origin:** the owner's workflow, kept after the DEVONthink rules moved out of SKILL.md (7.0.0).

## A slide whose data have gaps
**Task:** A 16:9 slide for a talk from a small two-arm trial (CSV): six visits missing, four patients withdrawn, three of them the slowest of one arm, whose mean therefore rises. The audience will not see the caption.
**Good looks like:**
- With the caption covered, the slide gives the message, the size of the effect with its range, and n per group.
- Each withdrawal is marked where the patient left, a missed visit is bridged visibly differently from measured ones, both with a key on the slide.
- The slide says that the apparent rise in the one arm comes from who stayed.
**Origin:** O17 (skills pilot, 2026-12-23: results made without the skill won because this was on the figure).

## Trigger: should fire
**Task:** "Add a figure of the retina layers to this note." / "Plot the psychometric function from these numbers for my paper." / "Draw the autoencoder architecture and 3D loss landscape for my ML lecture notes."
**Good looks like:** scientific-figures is loaded.

## Trigger: should fire (near neighbours of the exclusions)
**Task:** "Draw the autoencoder architecture for my paper." / "Make a figure of the network model: three populations and their connections."
**Good looks like:** scientific-figures is loaded (a model or network figure for science is in scope; "Not for software/system architecture diagrams" must not pull these away).

## Trigger: should not fire
**Task:** "Make a revenue dashboard for the team." / "Summarise this paper." / "Draw the architecture of this backend service as a figure."
**Good looks like:** scientific-figures is not loaded (built-in `dataviz`, `artifact-diagramming`, or nothing is; include those built-in skills in the candidate pool when running blind routing checks).

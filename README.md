# Cycloidal speed reducer

An 11:1 single-stage cycloidal reducer modelled in CAD and exported as STEP,
STL and an AutoCAD DWG. This repository holds the exported geometry and the
renders. There is no build step and no parametric source script; see
[What is not in this repository](#what-is-not-in-this-repository).

## Viewing the model

Nothing needs installing or building.

- **STEP:** open `exports/step/cycloidal_reducer_assembly.step` in FreeCAD,
  SolidWorks, Fusion 360, Inventor or Onshape for the full assembly, or any
  file in `exports/step/` for a single part. Units are millimetres.
- **STL:** open any file in `exports/stl/` in a slicer.
- **DWG:** `exports/Cycloidal reducer.dwg` needs AutoCAD or another DWG-capable
  viewer. It is an imported view of the assembly, not the parametric source.

## AutoCAD assembly

[Download the AutoCAD DWG](exports/Cycloidal%20reducer.dwg)

The DWG provides an AutoCAD view of the assembled 11:1 single-stage reducer. It was saved in AutoCAD after importing the existing assembly STEP export; it is not the original parametric source. The STEP and STL exports remain available for other CAD workflows.

## STEP and STL exports

The exports are **STEP AP214**, which opens as a solid body in SolidWorks,
Fusion 360, Inventor, Onshape and FreeCAD, plus **STL** for printing.

![Exploded view](images/exploded.png)

## Why a cycloidal drive

A cycloidal reducer gets a high ratio out of one stage — 11:1 here, in a stack
about 22 mm tall — using a lobed disc that wobbles inside a ring of pins instead
of a train of gear teeth. In a single-stage spur set at this ratio one or
two teeth carry the load at a time; in a cycloidal disc roughly half the pins
share it at once, which is why the layout turns up in robot joint actuators and
wherever a small, flat, shock-tolerant reduction is worth more than efficiency.

The trade is that the input is eccentric: the disc orbits rather than spins, so
the output has to be taken off through a pin coupling, and the input shaft needs
a balance mass or a second disc 180° out of phase to cancel the orbit.

## How the ratio comes out

| | |
|---|---|
| Lobes on the disc | **N = 11** |
| Ring pins | **N + 1 = 12** |
| Reduction | **11:1**, output rotating opposite to the input |
| Disc rotation per input turn | 1/11 turn |

The disc turns one lobe-tooth backwards for every input revolution, so the ratio is set by the off-by-one between lobes and pins.

![Disc profile](images/disc-profile.png)

## The four numbers that define the gear set

| Parameter | Value | What it controls |
|---|---|---|
| `lobes` (N) | 11 | ratio, and the lobe count on the disc |
| `pin_radius_circle` (R) | 34.0 mm | size of the pin ring, and the disc diameter |
| `eccentricity` (e) | 1.2 mm | orbit of the disc; lobe depth scales with it |
| `roller_radius` (pr) | 4.0 mm | pin size, and the fillet radius between lobes |

With those values the disc outline runs between **27.60 mm and 30.00 mm** from
the axis (predicted by `R − pr − 2e` and `R − pr`), the housing bore is 38 mm,
the bolt circle 44 mm and the outside diameter 100 mm.

![Assembled](images/assembly.png)

## Machined detail

The gear set is the engineering; these are the features that make the parts
look and behave like hardware rather than blocks:

- **Bolt bosses with counterbores** on the housing, so socket heads sit flush
  and the clamp load goes into the wall instead of a thin flange.
- **Bearing seat** counterbored into the base plate around the input shaft.
- **Keyway** milled into the driven end of the shaft, so a pulley can be keyed
  rather than relying on friction.
- **Raised hub** on the output plate where the drive is taken off.
- **Chamfers** broken on every machined rim — except the disc outline, which is
  a working surface and stays sharp.

## What is in here

```
exports/Cycloidal reducer.dwg   AutoCAD assembly imported from STEP
exports/step/            STEP AP214 — parts and the full assembly
exports/stl/             STL, 0.05 mm tolerance, for printing
images/                  renders and the 2D plan view
```

| Part | Solid volume | Rough PLA mass |
|---|---|---|
| `cycloidal_disc` | 14.96 cm³ | 18.5 g |
| `ring_housing` | 39.96 cm³ | 49.6 g |
| `base_plate` | 38.15 cm³ | 47.3 g |
| `eccentric_cam` | 7.21 cm³ | 8.9 g |
| `output_plate` | 12.80 cm³ | 15.9 g |
| `roller` × 12 | 0.57 cm³ each | 0.7 g each |

Solid volumes, not print estimates — slicers will use less with any infill
below 100%. Measuring the exported STL meshes reproduces this table to within
0.02 cm³ per part.

## Open it in SolidWorks

1. `File → Open`, choose `exports/step/cycloidal_reducer_assembly.step`.
2. In the import dialog pick **Import as: Solid body** (or leave 3D Interconnect
   on and use "Break Link" afterwards if you want to edit the features).
3. Units come through as millimetres. The assembly has 17 named components —
   base plate, housing, 12 rollers, disc, cam and output plate — positioned in
   their running positions, so it can be exploded or mated straight away.
   Counting solid bodies gives 23, because `output_plate.step` holds 7 separate
   solids rather than one.

For a single part, open any file in `exports/step/` on its own.

One thing to know: the disc outline is a sampled polyline — 660 points, one
every 0.55°. That is deliberate. A spline fitted through the same points bulges
between them and gains 2.4% of section area; the polyline stays within
**0.004 mm** of the analytic curve. In
SolidWorks it arrives as a closed profile with 660 short lines, which extrudes
cleanly and looks smooth at any normal zoom.

## Model checks and limitations

The checks in this section were run on the original parametric model. The
scripts that built it were removed from this repository in December 2026 (they
remain in git history), so the checks cannot be re-run from the files here.
They record what the author verified on the model; the numbers below are not
re-measured on every change.

The model was checked on the analytic curve rather than the exported mesh:

- **The disc touches the pins and never crosses them.** Minimum clearance from
  the outline to any pin centre is 4.0000 mm against a 4.0 mm roller radius —
  zero penetration, asserted, not assumed.
- **The outline matches the closed-form radius range** `R − pr − 2e … R − pr`,
  to within 1 µm.
- **The parts do not interfere.** Every pair was intersected in the assembly
  position: disc against all 12 rollers, disc against the eccentric boss, disc
  against the housing, disc against the output pins, cam against both plates,
  housing against the base. Largest intersection: 0.0000 mm³.
- **Every exported solid is valid** and re-imports from STEP as a single solid.
  Each part file holds one solid, except `output_plate.step`, which holds 7; the
  assembly holds 23 solid bodies across its 17 components. (Solid counts
  checked in the STEP files; validity was checked in the original CAD session.)
- **Every detail feature fits the material it sits in** — bosses inside the
  housing wall, counterbores inside their bosses, the keyway shallower than the
  shaft radius.

Not checked, and worth knowing before trusting it as hardware:

- No torque, contact-stress or efficiency rating. No bearing life.
- No tolerance stack-up. The 0.2 mm running clearance is a modelling allowance,
  not a measured fit.
- No bearing seats — the cam runs directly in the plates, which is fine for a
  demonstration model and wrong for a driven one.
- **It has not been printed or run.** The geometry is verified; the mechanism is
  not. Expect to adjust fits after the first print.

## Suggested print settings (untested starting point)

PLA or PETG, 0.4 mm nozzle, 4 perimeters, 40–60% infill, 0.16 mm layers for the
disc. Print the disc and the housing flat on the plate with the lobe profile in
the XY plane. Rollers print as 12 small cylinders; steel dowel pins of the same
diameter would be better than printed ones if the model is ever driven.

## What is not in this repository

- **No parametric generator.** The Python scripts that produced the geometry
  and renders (`cycloidal_drive.py`, `render_preview.py`) were removed in
  December 2026. They remain in git history but are not maintained, and the
  STEP, STL and DWG files here are static exports.
- **No drawings, bill of materials or tolerance sheet.**
- **No test or build command.** There is nothing to run; the checks above were
  done on the original model.

## Contributing

Corrections and improvements are welcome through issues and pull requests; see
[CONTRIBUTING.md](CONTRIBUTING.md). Useful contributions include:

- Independent geometry checks measured from the STEP or STL files: say which
  file, what you measured, and with which tool or script.
- Print or machining notes from anyone who has built the parts.
- CAD compatibility reports: which package and version opened which export.
- Documentation fixes.

Please state any external sources or AI tools used when they help reviewers
understand the change, and keep claims limited to what you measured.

## License

MIT — see [LICENSE](LICENSE).

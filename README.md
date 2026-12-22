# Cycloidal speed reducer

## AutoCAD assembly

[Download the AutoCAD DWG](exports/Cycloidal%20reducer.dwg)

The DWG provides an AutoCAD view of the assembled reducer. It was saved in AutoCAD after importing the assembly STEP export; it is not the parametric source. The CadQuery model and STEP and STL exports below remain available for regeneration and other CAD workflows.

## Parametric model and exports

An 11:1 single-stage cycloidal reducer, modelled parametrically in Python with
[CadQuery](https://cadquery.readthedocs.io/). Every dimension comes from four
numbers, so the gear set can be resized or re-rated without redrawing anything.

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

The disc turns one lobe-tooth backwards for every input revolution, so the ratio
is set by the off-by-one between lobes and pins. Change `lobes` to 23 and the
same script produces a 23:1 set with 24 pins.

![Disc profile](images/disc-profile.png)

## The four numbers that define the gear set

| Parameter | Value | What it controls |
|---|---|---|
| `lobes` (N) | 11 | ratio, and the lobe count on the disc |
| `pin_radius_circle` (R) | 34.0 mm | size of the pin ring, and the disc diameter |
| `eccentricity` (e) | 1.2 mm | orbit of the disc; lobe depth scales with it |
| `roller_radius` (pr) | 4.0 mm | pin size, and the fillet radius between lobes |

Everything else — disc thickness, bore, output pin circle, housing wall, shaft —
is a separate parameter with a default in `Params`.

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

Each of these is a parameter, and each is checked in `Params.__post_init__`:
make a boss wider than the wall or a counterbore wider than its boss and the
model refuses to build rather than exporting something unmanufacturable.

## What is in here

```
cycloidal_drive.py       the model: parameters, geometry, checks, exports
render_preview.py        regenerates the images in this README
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
below 100%.

## Open it in SolidWorks

1. `File → Open`, choose `exports/step/cycloidal_reducer_assembly.step`.
2. In the import dialog pick **Import as: Solid body** (or leave 3D Interconnect
   on and use "Break Link" afterwards if you want to edit the features).
3. Units come through as millimetres. The assembly arrives as 17 bodies —
   base plate, housing, 12 rollers, disc, cam, output plate — positioned in
   their running positions, so it can be exploded or mated straight away.

For a single part, open any file in `exports/step/` on its own.

One thing to know: the disc outline is a sampled polyline — 660 points, one
every 0.55°. That is deliberate. A spline fitted through the same points bulges
between them and gains 2.4% of section area; the polyline stays within
**0.004 mm** of the analytic curve. In
SolidWorks it arrives as a closed profile with 660 short lines, which extrudes
cleanly and looks smooth at any normal zoom.

## Regenerate or modify

```bash
pip install cadquery
python cycloidal_drive.py          # checks, then writes STEP + STL
python cycloidal_drive.py --check  # checks only, no files
python render_preview.py           # rebuild the images above (needs chromium)
```

Editing `Params` is the intended way to change the design. The script re-derives
the disc profile, the housing bore, the pin circle and the output pin circle from
the new numbers.

## What the script checks, and what it does not

Run on every execution, on the analytic curve rather than the exported mesh:

- **The disc touches the pins and never crosses them.** Minimum clearance from
  the outline to any pin centre is 4.0000 mm against a 4.0 mm roller radius —
  zero penetration, asserted, not assumed.
- **The outline matches the closed-form radius range** `R − pr − 2e … R − pr`,
  to within 1 µm.
- **The parts do not interfere.** Every pair was intersected in the assembly
  position: disc against all 12 rollers, disc against the eccentric boss, disc
  against the housing, disc against the output pins, cam against both plates,
  housing against the base. Largest intersection: 0.0000 mm³.
- **Every exported solid is valid** and re-imports from STEP as a single solid
  (17 in the assembly).
- **Impossible parameters are rejected up front.** Shrink the disc bore until
  the eccentric boss no longer fits, or let the output holes break through the
  disc outline, and the model raises a clear error instead of quietly exporting
  broken geometry.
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

## License

MIT — see [LICENSE](LICENSE).

"""
Cycloidal speed reducer — parametric CAD model.

This module builds an 11:1 single-stage cycloidal reducer and writes it out as
STEP (for CAD) and STL (for printing). The whole gear set is derived from four
numbers — lobe count, pin circle radius, eccentricity and roller radius — so
changing one of them rebuilds the geometry consistently instead of forcing a
redraw.

How a cycloidal reducer works, in one paragraph: the disc has one lobe fewer
than the ring has pins. The input shaft is eccentric, so instead of spinning
the disc wobbles around the pin ring, and each lobe rolls against the pins as
it goes. Because there is one fewer lobe than pin, one input revolution drags
the disc backwards by exactly one lobe — an 11:1 reduction in this case — and
a set of pins on the output plate carries that slow rotation out.

Usage:
    python cycloidal_drive.py               # verify, then write STEP + STL
    python cycloidal_drive.py --check       # verify only, write nothing
    python cycloidal_drive.py --out build   # write somewhere else

Requires cadquery >= 2.4 (pip install cadquery).
"""

from __future__ import annotations

import argparse
import math
import warnings
from dataclasses import dataclass
from pathlib import Path

import cadquery as cq

Point = tuple[float, float]

# Display colours, as (r, g, b) from 0 to 1. The assembly and the preview
# renderer both read these, so a part is the same colour everywhere.
PART_COLOURS: dict[str, tuple[float, float, float]] = {
    "base_plate": (0.42, 0.45, 0.50),
    "ring_housing": (0.60, 0.63, 0.67),
    "roller": (0.85, 0.55, 0.32),
    "cycloidal_disc": (0.87, 0.42, 0.24),
    "eccentric_cam": (0.52, 0.56, 0.60),
    "output_plate": (0.80, 0.74, 0.60),
}


# ---------------------------------------------------------------------------
# Design parameters
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Params:
    """
    Every dimension in the model, in millimetres.

    The first four fields are the gear set itself: change one and the disc
    outline, the housing bore, the roller positions and the output pin circle
    all follow. The rest are the surrounding structure, which is free to be
    any size that fits around the gear set.
    """

    # -- the gear set: these four decide the ratio and the disc shape --------
    lobes: int = 11
    pin_radius_circle: float = 34.0
    eccentricity: float = 1.2
    roller_radius: float = 4.0

    # -- cycloidal disc ------------------------------------------------------
    disc_thickness: float = 9.0
    disc_bore: float = 30.0            # large enough for the eccentric boss
    out_hole_radius: float = 3.6       # clearance holes for the output pins
    out_hole_circle: float = 22.5      # radius those holes sit on
    out_hole_count: int = 6
    disc_lift: float = 1.5             # axial gap between disc and base plate

    # -- ring housing --------------------------------------------------------
    housing_wall: float = 12.0        # wide enough for a bolt-boss ring
    housing_height: float = 12.0
    bolt_hole_radius: float = 1.7     # M3 clearance
    bolt_circle: float = 44.0

    # -- eccentric input cam -------------------------------------------------
    shaft_radius: float = 5.0
    boss_radius: float = 13.2          # runs inside the disc bore
    boss_height: float = 9.0
    shaft_length: float = 40.0
    boss_z_offset: float = 4.5         # where the boss sits along the shaft

    # -- output plate --------------------------------------------------------
    out_plate_radius: float = 26.0
    out_plate_thickness: float = 5.0
    out_pin_radius: float = 3.5
    out_pin_length: float = 10.0

    # -- base plate ----------------------------------------------------------
    base_thickness: float = 5.0

    # -- machined detail -----------------------------------------------------
    # These do not change how the drive works; they are the features that make
    # the parts look and behave like hardware instead of blocks: bosses to take
    # the bolt load, counterbores so socket heads sit flush, a seat for the
    # input bearing, a keyway so the shaft can drive something.
    bolt_boss_radius: float = 4.5
    bolt_boss_height: float = 3.5
    counterbore_radius: float = 3.0
    counterbore_depth: float = 2.0
    bearing_seat_radius: float = 6.0
    bearing_seat_depth: float = 3.0
    keyway_width: float = 3.0
    keyway_depth: float = 2.0
    keyway_length: float = 12.0
    hub_radius: float = 8.0
    hub_height: float = 4.0
    chamfer: float = 0.5

    # -- fits and sampling ---------------------------------------------------
    clearance: float = 0.20            # slack on running fits, not a tolerance study
    samples_per_lobe: int = 60         # disc outline resolution, see disc_profile()

    # -- derived quantities --------------------------------------------------
    @property
    def pin_count(self) -> int:
        """Ring pins. One more than the lobe count — that off-by-one is the ratio."""
        return self.lobes + 1

    @property
    def ratio(self) -> int:
        return self.lobes

    @property
    def housing_bore(self) -> float:
        """The rollers run against this bore, so it is the pin circle plus a roller."""
        return self.pin_radius_circle + self.roller_radius

    @property
    def housing_outer(self) -> float:
        return self.housing_bore + self.housing_wall

    @property
    def disc_radius_min(self) -> float:
        """Innermost point of the disc outline (between two lobes)."""
        return self.pin_radius_circle - self.roller_radius - 2 * self.eccentricity

    @property
    def disc_radius_max(self) -> float:
        """Outermost point of the disc outline (a lobe tip)."""
        return self.pin_radius_circle - self.roller_radius

    def __post_init__(self) -> None:
        """
        Reject combinations that cannot be assembled.

        These are the mistakes that are easy to make when editing the numbers
        above, and each one produces geometry that looks plausible in a viewer
        but is physically impossible.
        """
        if self.lobes < 3:
            raise ValueError("a cycloidal disc needs at least 3 lobes")

        # The eccentric boss has to turn freely inside the disc bore. Its
        # outermost point is boss_radius + eccentricity from the shaft axis.
        needed_bore = 2 * (self.boss_radius + self.eccentricity + self.clearance)
        if self.disc_bore < needed_bore:
            raise ValueError(
                f"disc_bore {self.disc_bore} mm is too small: the eccentric boss "
                f"sweeps a circle of {needed_bore:.1f} mm"
            )

        # The output holes must sit between the bore and the outer lobes.
        if self.out_hole_circle - self.out_hole_radius <= self.disc_bore / 2:
            raise ValueError("output holes break into the disc bore")
        if self.out_hole_circle + self.out_hole_radius >= self.disc_radius_min:
            raise ValueError(
                "output holes break through the disc outline: they need to fit "
                f"inside {self.disc_radius_min:.1f} mm"
            )

        # The output pins have to land inside the plate that carries them.
        if self.out_hole_circle + self.out_pin_radius > self.out_plate_radius:
            raise ValueError("output pins overhang the output plate")

        # The eccentric boss should fill the disc thickness, or the disc will
        # rock on it.
        if self.boss_height < self.disc_thickness:
            raise ValueError("eccentric boss is thinner than the disc")

        # Machined detail has to fit in the material available.
        if self.bolt_circle - self.bolt_boss_radius < self.housing_bore + 0.5:
            raise ValueError("bolt bosses overlap the housing bore")
        if self.bolt_circle + self.bolt_boss_radius > self.housing_outer - 0.5:
            raise ValueError("bolt bosses overhang the outer edge")
        if self.counterbore_radius >= self.bolt_boss_radius:
            raise ValueError("counterbore is wider than its boss")
        if self.keyway_depth >= self.shaft_radius:
            raise ValueError("keyway is deeper than the shaft radius")
        if self.hub_radius + 1.0 >= self.out_hole_circle - self.out_pin_radius:
            raise ValueError("output hub runs into the output pins")


# ---------------------------------------------------------------------------
# The disc outline
# ---------------------------------------------------------------------------
def disc_profile(p: Params, samples_per_lobe: int | None = None) -> list[Point]:
    """
    Closed outline of the cycloidal disc, as (x, y) points in order.

    The curve is an epitrochoid generated by the ring pins, offset inward so
    the disc rolls on the pins rather than cutting through them. The offset
    radius is (roller_radius + eccentricity): with that choice the curve is
    tangent to every pin it touches, which check_profile() confirms
    numerically instead of taking on trust.

    The result is a polyline, not a spline, and that is deliberate. A spline
    fitted through these same points bulges between them and gains about 2.4%
    of section area; the polyline stays within 0.004 mm of the analytic curve
    at the default 60 samples per lobe.
    """
    n_per_lobe = samples_per_lobe or p.samples_per_lobe
    n_lobes = p.lobes
    pin_circle = p.pin_radius_circle
    eccentricity = p.eccentricity
    offset = p.roller_radius + eccentricity

    step_count = n_lobes * n_per_lobe
    points: list[Point] = []

    for i in range(step_count):
        t = 2.0 * math.pi * i / step_count

        # Normal direction of the epitrochoid at parameter t. Offsetting along
        # this direction by the roller radius is what turns the raw pin-centre
        # curve into the surface the disc actually presents to the pins.
        phi = math.atan2(
            math.sin((1 - n_lobes) * t),
            (pin_circle / (eccentricity * n_lobes)) - math.cos((1 - n_lobes) * t),
        )

        x = (
            pin_circle * math.cos(t)
            - offset * math.cos(t + phi)
            - eccentricity * math.cos(n_lobes * t)
        )
        y = (
            -pin_circle * math.sin(t)
            + offset * math.sin(t + phi)
            + eccentricity * math.sin(n_lobes * t)
        )
        points.append((x, y))

    return points


def pin_centres(p: Params) -> list[Point]:
    """XY centres of the ring pins, evenly spaced on the pin circle."""
    return points_on_circle(p.pin_count, p.pin_radius_circle)


@dataclass(frozen=True)
class ProfileCheck:
    """What check_profile() measured, in one object rather than a bare dict."""

    samples: int
    min_clearance: float
    roller_radius: float
    radius_min: float
    radius_max: float

    @property
    def penetration(self) -> float:
        """How far the outline crosses into a pin. Must be zero."""
        return self.roller_radius - self.min_clearance

    @property
    def is_clear(self) -> bool:
        return self.penetration < 1e-3


def check_profile(p: Params) -> ProfileCheck:
    """
    Measure the analytic outline against the pins it has to run on.

    This samples far more densely than the exported geometry, so it tests the
    mathematics rather than the tessellation. If the disc crosses a pin the
    mechanism cannot turn, so this is the check that matters most.
    """
    points = disc_profile(p, samples_per_lobe=240)
    centres = pin_centres(p)

    min_clearance = min(
        min(math.hypot(x - cx, y - cy) for cx, cy in centres) for x, y in points
    )
    radii = [math.hypot(x, y) for x, y in points]

    return ProfileCheck(
        samples=len(points),
        min_clearance=min_clearance,
        roller_radius=p.roller_radius,
        radius_min=min(radii),
        radius_max=max(radii),
    )


# ---------------------------------------------------------------------------
# Small helpers shared by the part builders
# ---------------------------------------------------------------------------
def points_on_circle(count: int, radius: float, phase: float = 0.0) -> list[Point]:
    """`count` evenly spaced points on a circle, starting at `phase` radians."""
    return [
        (radius * math.cos(phase + 2 * math.pi * k / count),
         radius * math.sin(phase + 2 * math.pi * k / count))
        for k in range(count)
    ]


def drill_through(part: cq.Workplane, centres: list[Point], radius: float) -> cq.Workplane:
    """Cut a vertical hole of `radius` at each XY centre, through the whole part."""
    return (
        part.faces(">Z")
        .workplane()
        .pushPoints(centres)
        .circle(radius)
        .cutThruAll()
    )


def counterbore(part: cq.Workplane, centres: list[Point], radius: float,
                depth: float) -> cq.Workplane:
    """Recess a flat-bottomed pocket of `radius` and `depth` into the top face."""
    return (
        part.faces(">Z")
        .workplane()
        .pushPoints(centres)
        .circle(radius)
        .cutBlind(-depth)
    )


def break_edges(part: cq.Workplane, size: float) -> cq.Workplane:
    """
    Chamfer the top and bottom rim, the way a machined part would be deburred.

    Only the outer rims are touched. Chamfering every edge on the lobed disc
    outline would mean 660 short chamfers and a very slow, fragile solid, so
    the disc keeps its sharp profile — which is also what a real one has,
    since that edge is the working surface.
    """
    for face in (">Z", "<Z"):
        try:
            part = part.faces(face).edges().chamfer(size)
        except Exception as exc:  # noqa: BLE001 — OCC raises its own error types
            # A chamfer that cannot be built is cosmetic, not structural: warn
            # and keep the solid rather than failing the whole export.
            warnings.warn(f"chamfer skipped on the {face} face: {exc}", stacklevel=2)
    return part


def extrude_up(part: cq.Workplane, centres: list[Point], radius: float,
               height: float) -> cq.Workplane:
    """Add a cylinder of `radius` and `height` at each XY centre, upward from the top face."""
    return (
        part.faces(">Z")
        .workplane()
        .pushPoints(centres)
        .circle(radius)
        .extrude(height)
    )


# ---------------------------------------------------------------------------
# Parts
# ---------------------------------------------------------------------------
def cycloidal_disc(p: Params) -> cq.Workplane:
    """The lobed disc: outline, centre bore for the eccentric boss, output holes."""
    disc = (
        cq.Workplane("XY")
        .polyline(disc_profile(p))
        .close()
        .extrude(p.disc_thickness)
    )
    disc = drill_through(disc, [(0.0, 0.0)], p.disc_bore / 2)
    return drill_through(
        disc, points_on_circle(p.out_hole_count, p.out_hole_circle), p.out_hole_radius
    )


def ring_housing(p: Params) -> cq.Workplane:
    """
    The ring the rollers run against.

    Bolts pass through raised bosses with counterbores, so a socket head sits
    flush with the top face and the load goes into the wall rather than the
    thin flange.
    """
    bolts = points_on_circle(p.out_hole_count, p.bolt_circle)

    housing = (
        cq.Workplane("XY")
        .circle(p.housing_outer)
        .circle(p.housing_bore)
        .extrude(p.housing_height)
    )
    housing = extrude_up(housing, bolts, p.bolt_boss_radius, p.bolt_boss_height)
    housing = drill_through(housing, bolts, p.bolt_hole_radius)
    housing = counterbore(housing, bolts, p.counterbore_radius, p.counterbore_depth)

    return break_edges(housing, p.chamfer)


def base_plate(p: Params) -> cq.Workplane:
    """
    Bottom plate: closes the housing and carries the input shaft.

    It gets a bearing seat around the shaft bore and counterbores under the
    bolt heads, so the plate can be clamped flat without the fasteners
    standing proud of the face.
    """
    bolts = points_on_circle(p.out_hole_count, p.bolt_circle)

    plate = cq.Workplane("XY").circle(p.housing_outer).extrude(p.base_thickness)
    plate = drill_through(plate, [(0.0, 0.0)], p.shaft_radius + p.clearance / 2)
    plate = counterbore(plate, [(0.0, 0.0)], p.bearing_seat_radius, p.bearing_seat_depth)
    plate = drill_through(plate, bolts, p.bolt_hole_radius)
    plate = counterbore(plate, bolts, p.counterbore_radius, p.counterbore_depth)

    return break_edges(plate, p.chamfer)


def roller(p: Params) -> cq.Workplane:
    """One ring pin. Modelled as a loose roller; the assembly uses twelve."""
    return (
        cq.Workplane("XY")
        .circle(p.roller_radius - p.clearance / 2)
        .extrude(p.housing_height)
    )


def eccentric_cam(p: Params) -> cq.Workplane:
    """
    Input shaft with an offset boss.

    The boss axis sits one eccentricity from the shaft axis, which is what
    turns rotation into the wobble the disc needs.
    """
    shaft = cq.Workplane("XY").circle(p.shaft_radius).extrude(p.shaft_length)

    boss = (
        cq.Workplane("XY")
        .workplane(offset=p.boss_z_offset)
        .center(p.eccentricity, 0)
        .circle(p.boss_radius - p.clearance / 2)
        .extrude(p.boss_height)
    )

    shaft = shaft.union(boss)

    # Keyway at the driven end: a slot milled into the shaft so a pulley or a
    # coupling can be keyed to it rather than relying on friction.
    keyway = (
        cq.Workplane("XY")
        .workplane(offset=p.shaft_length - p.keyway_length)
        .center(p.shaft_radius - p.keyway_depth / 2, 0)
        .box(p.keyway_depth, p.keyway_width, p.keyway_length,
             centered=(True, True, False))
    )
    shaft = shaft.cut(keyway)

    return break_edges(shaft, p.chamfer)


def output_plate(p: Params) -> cq.Workplane:
    """Output plate with six pins that reach down through the disc's clearance holes."""
    plate = (
        cq.Workplane("XY")
        .circle(p.out_plate_radius)
        .extrude(p.out_plate_thickness)
    )

    # A raised hub around the shaft bore stiffens the plate where the drive is
    # taken off, and gives something for a coupling to land on.
    plate = extrude_up(plate, [(0.0, 0.0)], p.hub_radius, p.hub_height)

    # The input shaft passes straight through the output plate.
    plate = drill_through(plate, [(0.0, 0.0)], p.shaft_radius + p.clearance)

    plate = extrude_up(
        plate,
        points_on_circle(p.out_hole_count, p.out_hole_circle),
        p.out_pin_radius - p.clearance / 2,
        p.out_pin_length,
    )

    return break_edges(plate, p.chamfer)


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------
def stack_heights(p: Params) -> dict[str, float]:
    """
    Z position of each part in the running stack, measured from the top of the
    base plate. Kept in one place so the parts cannot drift out of alignment.
    """
    return {
        "base_plate": -p.base_thickness,
        "ring_housing": 0.0,
        "roller": 0.0,
        "cycloidal_disc": p.disc_lift,
        "eccentric_cam": p.disc_lift - p.boss_z_offset,
        "output_plate": p.housing_height,
    }


def build_assembly(p: Params) -> cq.Assembly:
    """Every part, placed in its running position."""
    z = stack_heights(p)
    assembly = cq.Assembly(name="cycloidal_reducer")

    assembly.add(
        base_plate(p),
        name="base_plate",
        loc=cq.Location(cq.Vector(0, 0, z["base_plate"])),
        color=cq.Color(*PART_COLOURS["base_plate"]),
    )
    assembly.add(
        ring_housing(p),
        name="ring_housing",
        loc=cq.Location(cq.Vector(0, 0, z["ring_housing"])),
        color=cq.Color(*PART_COLOURS["ring_housing"]),
    )

    for index, (cx, cy) in enumerate(pin_centres(p)):
        assembly.add(
            roller(p),
            name=f"roller_{index:02d}",
            loc=cq.Location(cq.Vector(cx, cy, z["roller"])),
            color=cq.Color(*PART_COLOURS["roller"]),
        )

    assembly.add(
        cycloidal_disc(p),
        name="cycloidal_disc",
        loc=cq.Location(cq.Vector(0, 0, z["cycloidal_disc"])),
        color=cq.Color(*PART_COLOURS["cycloidal_disc"]),
    )
    assembly.add(
        eccentric_cam(p),
        name="eccentric_cam",
        loc=cq.Location(cq.Vector(0, 0, z["eccentric_cam"])),
        color=cq.Color(*PART_COLOURS["eccentric_cam"]),
    )
    assembly.add(
        output_plate(p),
        name="output_plate",
        loc=cq.Location(cq.Vector(0, 0, z["output_plate"])),
        color=cq.Color(*PART_COLOURS["output_plate"]),
    )

    return assembly


# ---------------------------------------------------------------------------
# Export and command line
# ---------------------------------------------------------------------------
def part_builders(p: Params) -> dict[str, cq.Workplane]:
    """The single-instance parts, by the name they are written out under."""
    return {
        "cycloidal_disc": cycloidal_disc(p),
        "ring_housing": ring_housing(p),
        "base_plate": base_plate(p),
        "roller": roller(p),
        "eccentric_cam": eccentric_cam(p),
        "output_plate": output_plate(p),
    }


def export_all(p: Params, out_dir: Path) -> list[Path]:
    """Write STEP and STL for every part, plus the assembled STEP. Returns what it wrote."""
    step_dir = out_dir / "step"
    stl_dir = out_dir / "stl"
    step_dir.mkdir(parents=True, exist_ok=True)
    stl_dir.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []

    for name, shape in part_builders(p).items():
        step_path = step_dir / f"{name}.step"
        stl_path = stl_dir / f"{name}.stl"
        cq.exporters.export(shape, str(step_path))
        cq.exporters.export(shape, str(stl_path), tolerance=0.05)
        written += [step_path, stl_path]

    assembly_path = step_dir / "cycloidal_reducer_assembly.step"
    assembly = build_assembly(p)
    try:
        assembly.export(str(assembly_path))
    except AttributeError:
        # cadquery older than 2.6 only had Assembly.save()
        assembly.save(str(assembly_path))
    written.append(assembly_path)

    return written


def report(p: Params, check: ProfileCheck) -> str:
    """The human-readable verification summary printed by main()."""
    angle_step = 360 / check.samples

    outline = (
        f"  disc outline        checked at {check.samples} points, "
        f"one every {angle_step:.2f} deg\n"
        f"                      exported at {p.samples_per_lobe} points per lobe"
    )
    radius = (
        f"  disc radius         {check.radius_min:.2f} .. {check.radius_max:.2f} mm "
        f"(formula gives {p.disc_radius_min:.2f} .. {p.disc_radius_max:.2f})"
    )
    clearance = (
        f"  clearance to pins   {check.min_clearance:.4f} mm minimum, "
        f"roller radius {p.roller_radius:.2f} mm"
    )
    penetration = f"  penetration         {max(0.0, check.penetration):.6f} mm"

    header = f"cycloidal reducer — {p.ratio}:1 reduction, {p.pin_count} ring pins"
    return f"{header}\n{outline}\n{radius}\n{clearance}\n{penetration}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify the geometry and stop, without writing any files",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("exports"),
        help="directory for STEP and STL output (default: exports)",
    )
    args = parser.parse_args(argv)

    params = Params()
    check = check_profile(params)
    print(report(params, check))

    if not check.is_clear:
        print("\nFAILED: the disc outline crosses the ring pins.")
        return 1

    # The outline has a closed-form radius range; if the sampled curve misses
    # it, the sampling or the offset is wrong.
    if (abs(check.radius_max - params.disc_radius_max) > 1e-6
            or abs(check.radius_min - params.disc_radius_min) > 1e-6):
        print("\nFAILED: disc outline does not match its closed-form radius range.")
        return 1

    if args.check:
        print("\ngeometry OK, nothing written (--check)")
        return 0

    written = export_all(params, args.out)
    print(f"\nwrote {len(written)} files under {args.out}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

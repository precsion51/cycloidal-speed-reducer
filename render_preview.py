"""
Preview images for the README.

Draws shaded orthographic views of the assembly straight from the CadQuery
geometry, plus a 2D drawing of the disc outline. No external renderer and no
GPU, so it runs anywhere CadQuery does. Writes into images/.

    python render_preview.py

The shading is deliberately simple: one directional light, lambert falloff,
flat triangle colours. It is there to show the geometry clearly, not to look
like a product photograph.
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")           # write files without needing a display

import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

import cycloidal_drive as model

BACKGROUND = "#f7f4ec"
LIGHT_DIRECTION = np.array([0.42, -0.78, 0.52]) / np.linalg.norm([0.42, -0.78, 0.52])

# Tessellation settings per part: fine on the disc where the lobes carry the
# shape, coarser on the plain cylinders where it makes no visual difference.
FINE = (0.30, 0.45)
MEDIUM = (0.45, 0.40)
COARSE = (0.60, 0.40)

# Vertical offset applied to each part for the exploded view, in millimetres.
EXPLODE_LIFT = {
    "base_plate": 0.0,
    "ring_housing": 0.0,
    "roller": 0.0,
    "cycloidal_disc": 16.0,
    "eccentric_cam": 34.0,
    "output_plate": 52.0,
}

Triangle = np.ndarray            # shape (n, 3, 3): n triangles of 3 points


# ---------------------------------------------------------------------------
# Turning geometry into shaded triangles
# ---------------------------------------------------------------------------
def triangles_of(shape, tolerance: float, angular_tolerance: float) -> Triangle:
    """Tessellate a solid into triangles in world coordinates."""
    vertices, faces = shape.val().tessellate(tolerance, angular_tolerance)
    points = np.array([[v.x, v.y, v.z] for v in vertices])
    return points[np.array(faces)]


def shade(triangles: Triangle, base_colour: tuple[float, float, float]) -> np.ndarray:
    """
    One colour per triangle: the part colour scaled by how squarely the face
    points at the light, plus a small ambient floor so nothing goes black.
    """
    edge_a = triangles[:, 1] - triangles[:, 0]
    edge_b = triangles[:, 2] - triangles[:, 0]
    normals = np.cross(edge_a, edge_b)

    lengths = np.linalg.norm(normals, axis=1)
    lengths[lengths == 0] = 1.0          # degenerate triangles: avoid divide by zero
    normals = normals / lengths[:, None]

    lambert = np.clip(normals @ LIGHT_DIRECTION, 0.0, 1.0)
    brightness = 0.32 + 0.68 * lambert

    colour = np.array(base_colour)[None, :] * brightness[:, None] + 0.05
    return np.clip(colour, 0.0, 1.0)


def build_scene(p: model.Params, exploded: bool) -> tuple[Triangle, np.ndarray]:
    """
    Assemble the whole model as triangles and colours, optionally pulled apart
    along Z so the internal parts are visible.
    """
    z = model.stack_heights(p)
    lift = EXPLODE_LIFT if exploded else dict.fromkeys(EXPLODE_LIFT, 0.0)

    pieces: list[tuple[Triangle, np.ndarray]] = []

    def add(shape, part: str, tessellation) -> None:
        shape = shape.translate((0, 0, lift[part]))
        tris = triangles_of(shape, *tessellation)
        pieces.append((tris, shade(tris, model.PART_COLOURS[part])))

    add(model.base_plate(p).translate((0, 0, z["base_plate"])), "base_plate", COARSE)
    add(model.ring_housing(p).translate((0, 0, z["ring_housing"])), "ring_housing", MEDIUM)

    for cx, cy in model.pin_centres(p):
        add(model.roller(p).translate((cx, cy, z["rollers"])), "roller", FINE)

    add(model.cycloidal_disc(p).translate((0, 0, z["cycloidal_disc"])),
        "cycloidal_disc", FINE)
    add(model.eccentric_cam(p).translate((0, 0, z["eccentric_cam"])),
        "eccentric_cam", FINE)
    add(model.output_plate(p).translate((0, 0, z["output_plate"])),
        "output_plate", MEDIUM)

    triangles = np.concatenate([piece[0] for piece in pieces])
    colours = np.concatenate([piece[1] for piece in pieces])
    return triangles, colours


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------
def render_scene(triangles: Triangle, colours: np.ndarray, out: Path,
                 elevation: float, azimuth: float, size: tuple[float, float]) -> None:
    """Save one orthographic view of a scene."""
    figure = plt.figure(figsize=size, dpi=150)
    axes = figure.add_subplot(111, projection="3d")

    axes.add_collection3d(
        Poly3DCollection(
            triangles,
            facecolors=colours,
            linewidths=0.03,
            edgecolors=(0, 0, 0, 0.05),      # faint seams keep flat faces readable
            antialiased=False,
        )
    )

    # Frame the model: cube limits around its centre, slightly tighter than the
    # bounding box so it fills the image instead of floating in it.
    points = triangles.reshape(-1, 3)
    centre = points.mean(axis=0)
    half_span = (points.max(axis=0) - points.min(axis=0)).max() / 2 * 0.92

    for axis, value in zip(("x", "y", "z"), centre):
        getattr(axes, f"set_{axis}lim")(value - half_span, value + half_span)

    axes.set_box_aspect((1, 1, 1))
    axes.view_init(elev=elevation, azim=azimuth)
    try:
        axes.set_proj_type("ortho")          # engineering view, not a wide-angle one
    except (AttributeError, ValueError):
        pass                                  # older matplotlib: perspective is fine
    axes.set_axis_off()

    figure.patch.set_facecolor(BACKGROUND)
    plt.subplots_adjust(0, 0, 1, 1)
    figure.savefig(out, facecolor=BACKGROUND)
    plt.close(figure)
    print("wrote", out)


def render_disc_profile(p: model.Params, out: Path) -> None:
    """A 2D drawing of the disc outline against the ring pins."""
    outline = np.array(model.disc_profile(p, samples_per_lobe=400))
    centres = np.array(model.pin_centres(p))

    figure, axes = plt.subplots(figsize=(9, 9), dpi=150)
    figure.patch.set_facecolor(BACKGROUND)
    axes.set_facecolor(BACKGROUND)

    # pitch circle the pin centres sit on
    angle = np.linspace(0, 2 * math.pi, 600)
    axes.plot(p.pin_radius_circle * np.cos(angle), p.pin_radius_circle * np.sin(angle),
              "--", linewidth=0.7, color="#a09a8e", zorder=1)

    # construction lines from the axis to each pin
    for cx, cy in centres:
        axes.plot([0, cx], [0, cy], linewidth=0.3, color="#c9c2b4", zorder=0)

    # the pins themselves
    for cx, cy in centres:
        axes.add_patch(plt.Circle((cx, cy), p.roller_radius, fill=False,
                                  linewidth=1.0, edgecolor="#5c7a52", zorder=2))

    # the disc
    closed = np.vstack([outline, outline[0]])
    axes.fill(outline[:, 0], outline[:, 1], color="#c25a35", alpha=0.16, zorder=3)
    axes.plot(closed[:, 0], closed[:, 1], linewidth=1.6, color="#a8431f", zorder=4)

    axes.annotate(
        f"{p.lobes} lobes on the disc  ·  {p.pin_count} ring pins  ·  ratio {p.ratio}:1",
        xy=(0, -(p.pin_radius_circle + p.roller_radius + 7)),
        ha="center", va="top", fontsize=11.5, color="#3d3a33",
    )

    axes.set_aspect("equal")
    axes.set_xlim(-p.housing_bore - 2, p.housing_bore + 2)
    axes.set_ylim(-p.housing_bore - 12, p.housing_bore + 3)
    axes.set_axis_off()

    figure.savefig(out, facecolor=BACKGROUND, bbox_inches="tight", pad_inches=0.25)
    plt.close(figure)
    print("wrote", out)


def main() -> None:
    image_dir = Path("images")
    image_dir.mkdir(exist_ok=True)

    params = model.Params()

    triangles, colours = build_scene(params, exploded=False)
    render_scene(triangles, colours, image_dir / "assembly.png",
                 elevation=24, azimuth=-56, size=(11, 10))

    triangles, colours = build_scene(params, exploded=True)
    render_scene(triangles, colours, image_dir / "exploded.png",
                 elevation=18, azimuth=-52, size=(10, 11))

    render_disc_profile(params, image_dir / "disc-profile.png")


if __name__ == "__main__":
    main()

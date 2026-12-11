"""
Preview renders for the README.

Shaded orthographic views of the assembly, drawn straight from the CadQuery
geometry — no external renderer, no GPU. Writes into images/.

    python render_preview.py
"""

from __future__ import annotations

import math
import os

import cadquery as cq
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

import cycloidal_drive as cd

LIGHT = np.array([0.42, -0.78, 0.52])
LIGHT = LIGHT / np.linalg.norm(LIGHT)
BG = "#f7f4ec"


def _collect(shape, colour, tol, ang, store):
    verts, faces = shape.val().tessellate(tol, ang)
    v = np.array([[p.x, p.y, p.z] for p in verts])
    t = v[np.array(faces)]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    ln = np.linalg.norm(n, axis=1)
    ln[ln == 0] = 1.0
    n = n / ln[:, None]
    shade = 0.32 + 0.68 * np.clip(n @ LIGHT, 0, 1)
    rgb = np.clip(np.array(colour)[None, :] * shade[:, None] + 0.05, 0, 1)
    store.append((t, rgb))


def _scene(p: cd.Params, exploded: bool):
    """Return (triangles, colours) for the whole model, optionally exploded."""
    store: list = []
    lift = (0, 16, 34, 52) if exploded else (0, 0, 0, 0)
    base_lift, disc_lift, cam_lift, plate_lift = lift

    _collect(cd.base_plate(p).translate((0, 0, -p.base_thickness + base_lift)),
             (0.38, 0.41, 0.46), 0.6, 0.4, store)
    _collect(cd.ring_housing(p).translate((0, 0, base_lift)),
             (0.56, 0.60, 0.64), 0.5, 0.35, store)
    for k in range(p.pin_count):
        a = 2 * math.pi * k / p.pin_count
        _collect(
            cd.roller(p).translate((p.pin_radius_circle * math.cos(a),
                                    p.pin_radius_circle * math.sin(a), base_lift)),
            (0.87, 0.57, 0.33), 0.3, 0.5, store)
    _collect(cd.cycloidal_disc(p).translate((0, 0, 1.5 + disc_lift)),
             (0.88, 0.40, 0.22), 0.3, 0.45, store)
    _collect(cd.eccentric_cam(p).translate((0, 0, 1.5 - p.boss_z_offset + cam_lift)),
             (0.50, 0.54, 0.59), 0.3, 0.4, store)
    _collect(cd.output_plate(p).translate((0, 0, p.housing_height + plate_lift)),
             (0.81, 0.75, 0.59), 0.3, 0.4, store)

    tris = np.concatenate([s[0] for s in store])
    cols = np.concatenate([s[1] for s in store])
    return tris, cols


def render(p: cd.Params, exploded: bool, out: str, elev=24, azim=-56, figsize=(11, 10)):
    tris, cols = _scene(p, exploded)
    fig = plt.figure(figsize=figsize, dpi=150)
    ax = fig.add_subplot(111, projection="3d")
    ax.add_collection3d(
        Poly3DCollection(tris, facecolors=cols, linewidths=0.03,
                         edgecolors=(0, 0, 0, 0.05), antialiased=False)
    )
    allv = tris.reshape(-1, 3)
    c = allv.mean(0)
    r = (allv.max(0) - allv.min(0)).max() / 2 * 0.92
    ax.set_xlim(c[0] - r, c[0] + r)
    ax.set_ylim(c[1] - r, c[1] + r)
    ax.set_zlim(c[2] - r, c[2] + r)
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=elev, azim=azim)
    try:
        ax.set_proj_type("ortho")
    except Exception:
        pass
    ax.set_axis_off()
    fig.patch.set_facecolor(BG)
    plt.subplots_adjust(0, 0, 1, 1)
    fig.savefig(out, facecolor=BG)
    plt.close(fig)
    print("wrote", out)


def profile_figure(p: cd.Params, out: str = "images/disc-profile.png"):
    """A 2D drawing of the disc outline against the ring pins."""
    pts = np.array(cd.disc_profile(p, samples_per_lobe=400))
    fig, ax = plt.subplots(figsize=(9, 9), dpi=150)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)

    th = np.linspace(0, 2 * math.pi, 600)
    ax.plot(p.pin_radius_circle * np.cos(th), p.pin_radius_circle * np.sin(th),
            "--", lw=0.7, color="#a09a8e", zorder=1)

    for k in range(p.pin_count):
        a = 2 * math.pi * k / p.pin_count
        ax.add_patch(plt.Circle((p.pin_radius_circle * math.cos(a),
                                 p.pin_radius_circle * math.sin(a)),
                                p.roller_radius, fill=False, lw=1.0,
                                edgecolor="#5c7a52", zorder=2))
        ax.plot([0, p.pin_radius_circle * math.cos(a)],
                [0, p.pin_radius_circle * math.sin(a)], lw=0.3, color="#c9c2b4", zorder=0)

    ax.fill(pts[:, 0], pts[:, 1], color="#c25a35", alpha=0.16, zorder=3)
    ax.plot(np.append(pts[:, 0], pts[0, 0]), np.append(pts[:, 1], pts[0, 1]),
            lw=1.6, color="#a8431f", zorder=4)

    ax.annotate(f"{p.lobes} lobes on the disc  ·  {p.pin_count} ring pins  ·  ratio {p.ratio}:1",
                xy=(0, -(p.pin_radius_circle + p.roller_radius + 7)), ha="center", va="top",
                fontsize=11.5, color="#3d3a33")
    ax.set_aspect("equal")
    ax.set_xlim(-p.housing_bore - 2, p.housing_bore + 2)
    ax.set_ylim(-p.housing_bore - 12, p.housing_bore + 3)
    ax.axis("off")
    fig.savefig(out, facecolor=BG, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    os.makedirs("images", exist_ok=True)
    p = cd.Params()
    render(p, exploded=False, out="images/assembly.png", elev=24, azim=-56)
    render(p, exploded=True, out="images/exploded.png", elev=18, azim=-52, figsize=(10, 11))
    profile_figure(p)

"""
Preview renders for the README, drawn the way a CAD viewport draws them.

The geometry is tessellated out of CadQuery, written into a small three.js
scene, and photographed by a headless Chromium: shaded surfaces with visible
edges, a studio environment so the metal reads as metal, a soft contact shadow
and an axis triad. No CAD licence and no GPU required.

    python render_preview.py

Needs: cadquery, and a chromium/google-chrome binary on PATH (or set CHROME).
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import cadquery as cq
import matplotlib
import numpy as np

matplotlib.use("Agg")

import matplotlib.pyplot as plt

import cycloidal_drive as model

IMAGE_DIR = Path("images")

# One material per part, chosen to read as different steels and castings rather
# than a set of coloured plastic blocks. Values are linear RGB.
MATERIALS = {
    "ring_housing": {"color": [0.62, 0.64, 0.66], "metalness": 0.35, "roughness": 0.52},
    "base_plate":   {"color": [0.48, 0.50, 0.53], "metalness": 0.40, "roughness": 0.48},
    "cycloidal_disc": {"color": [0.72, 0.70, 0.66], "metalness": 0.55, "roughness": 0.34},
    "roller":       {"color": [0.58, 0.56, 0.52], "metalness": 0.70, "roughness": 0.26},
    "eccentric_cam": {"color": [0.66, 0.67, 0.69], "metalness": 0.60, "roughness": 0.30},
    "output_plate": {"color": [0.78, 0.76, 0.71], "metalness": 0.45, "roughness": 0.42},
}

# Vertical offset per part for the exploded view, in millimetres.
EXPLODE = {
    "base_plate": 0.0,
    "ring_housing": 0.0,
    "roller": 0.0,
    "cycloidal_disc": 26.0,
    "eccentric_cam": 56.0,
    "output_plate": 84.0,
}


def find_chrome() -> str:
    """Locate a Chromium-family browser; CHROME overrides the search."""
    override = os.environ.get("CHROME")
    if override:
        return override
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        path = shutil.which(name)
        if path:
            return path
    raise RuntimeError("no chromium binary found; set CHROME=/path/to/chromium")


def part_meshes(p: model.Params, exploded: bool) -> list[dict]:
    """
    Tessellate every part into triangles, in its assembled position.

    Tolerance is deliberately fine on the disc: the lobe profile is the whole
    point of the part, and a coarse mesh would round the working surface.
    """
    z = model.stack_heights(p)
    lift = EXPLODE if exploded else {name: 0.0 for name in EXPLODE}

    parts = []
    for name, shape in model.part_builders(p).items():
        translate_z = z[name] + lift[name]
        solid = shape.val().moved(cq.Location(cq.Vector(0, 0, translate_z)))

        tolerance = 0.08 if name == "cycloidal_disc" else 0.15
        vertices, faces = solid.tessellate(tolerance, 0.25)

        positions = []
        for v in vertices:
            positions.extend((v.x, v.y, v.z))

        indices = []
        for f in faces:
            indices.extend(f)

        material = MATERIALS[name]
        parts.append({
            "name": name,
            "positions": positions,
            "indices": indices,
            "color": material["color"],
            "metalness": material["metalness"],
            "roughness": material["roughness"],
        })

        # One roller mesh stands in for all twelve: same triangles, twelve
        # transforms, which keeps the page a twelfth of the size.
        if name == "roller":
            parts[-1]["instances"] = [
                [p.pin_radius_circle * math.cos(2 * math.pi * k / p.pin_count),
                 p.pin_radius_circle * math.sin(2 * math.pi * k / p.pin_count),
                 0.0]
                for k in range(p.pin_count)
            ]

    return parts


PAGE = """<!doctype html>
<html><head><meta charset="utf-8">
<style>
  html, body { margin: 0; height: 100%; overflow: hidden; background: #ffffff; }
  #stage { position: fixed; inset: 0; }
  /* the axis triad a CAD viewport always has, bottom left */
  #triad { position: fixed; left: 26px; bottom: 24px; width: 74px; height: 74px; }
  #triad text { font: 9px ui-monospace, monospace; fill: #5d6470; }
</style>
</head>
<body>
<div id="stage"></div>
<svg id="triad" viewBox="-40 -40 80 80">
  <line x1="0" y1="0" x2="30" y2="0" stroke="#c1443a" stroke-width="2"/>
  <line x1="0" y1="0" x2="0" y2="-30" stroke="#4a9d5b" stroke-width="2"/>
  <line x1="0" y1="0" x2="-18" y2="18" stroke="#3d6fb5" stroke-width="2"/>
  <text x="33" y="4">X</text><text x="-3" y="-33">Y</text><text x="-26" y="30">Z</text>
</svg>

<script type="importmap">
{ "imports": {
  "three": "https://unpkg.com/three@0.160.0/build/three.module.js",
  "three/addons/": "https://unpkg.com/three@0.160.0/examples/jsm/"
} }
</script>

<script type="module">
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const DATA = __DATA__;
const VIEW = __VIEW__;

const stage = document.getElementById("stage");
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(2);
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
stage.appendChild(renderer.domElement);

const scene = new THREE.Scene();

// Studio environment: this is what makes the steel look like steel instead of
// flat grey plastic. A CAD viewport is lit the same way.
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;

// Background: the pale vertical gradient a CAD viewport uses.
const backdrop = document.createElement("canvas");
backdrop.width = 8;
backdrop.height = 256;
const ctx = backdrop.getContext("2d");
const gradient = ctx.createLinearGradient(0, 0, 0, 256);
gradient.addColorStop(0.0, "#ffffff");
gradient.addColorStop(0.55, "#f2f5f8");
gradient.addColorStop(1.0, "#d9e0e8");
ctx.fillStyle = gradient;
ctx.fillRect(0, 0, 8, 256);
const bgTexture = new THREE.CanvasTexture(backdrop);
bgTexture.colorSpace = THREE.SRGBColorSpace;
scene.background = bgTexture;

const camera = new THREE.PerspectiveCamera(VIEW.fov, window.innerWidth / window.innerHeight, 0.1, 5000);

// Lights: a key light for form, a fill so the shadow side is not black, and a
// soft top light for the edges. Same three-light setup as a default CAD scene.
const key = new THREE.DirectionalLight(0xffffff, 2.1);
key.position.set(VIEW.key.x, VIEW.key.y, VIEW.key.z);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
key.shadow.radius = 4;
key.shadow.bias = -0.0004;
scene.add(key);

const fill = new THREE.DirectionalLight(0xdfe8f5, 0.9);
fill.position.set(-1, 0.6, -1.2);
scene.add(fill);

scene.add(new THREE.HemisphereLight(0xffffff, 0xa9b2bd, 0.55));

// Ground: invisible except for the shadow it catches, which is what grounds a
// CAD render instead of leaving the part floating.
const ground = new THREE.Mesh(
  new THREE.PlaneGeometry(4000, 4000),
  new THREE.ShadowMaterial({ color: 0x4b5563, opacity: 0.28 })
);
ground.rotation.x = -Math.PI / 2;
ground.position.y = VIEW.groundY;
ground.receiveShadow = true;
scene.add(ground);

// Build the geometry. The model is Z-up, as a gearbox drawing would be; the
// scene is Y-up, so the whole assembly is turned once here and lies on the
// ground plane like a part on a bench.
const root = new THREE.Group();
root.rotation.x = -Math.PI / 2;

for (const part of DATA.parts) {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(part.positions, 3));
  geometry.setIndex(part.indices);
  geometry.computeVertexNormals();

  const material = new THREE.MeshStandardMaterial({
    color: new THREE.Color().setRGB(part.color[0], part.color[1], part.color[2], THREE.SRGBColorSpace),
    metalness: part.metalness,
    roughness: part.roughness,
    envMapIntensity: 1.15,
  });

  // "Shaded with edges": the silhouette and the feature lines are what make a
  // CAD image legible, so the edges are drawn over the shaded surface.
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(geometry, 24),
    new THREE.LineBasicMaterial({ color: 0x2f353c, transparent: true, opacity: 0.55 })
  );

  const transforms = part.instances
    ? part.instances.map(([x, y, z]) => [x, y, z])
    : [[0, 0, 0]];

  for (const [x, y, z] of transforms) {
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set(x, y, z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    root.add(mesh);

    const line = edges.clone();
    line.position.set(x, y, z);
    root.add(line);
  }

}

scene.add(root);

// Frame from the world-space bounds, so the rotation above is accounted for.
root.updateMatrixWorld(true);
const box = new THREE.Box3().setFromObject(root);

// Fit the camera to the model, then pull back a little for margin.
box.expandByScalar(4);
const size = new THREE.Vector3();
const centre = new THREE.Vector3();
box.getSize(size);
box.getCenter(centre);

const radius = size.length() * 0.5;
const distance = radius / Math.sin((VIEW.fov * Math.PI) / 360) * VIEW.zoom;

camera.position.set(
  centre.x + distance * VIEW.dir.x,
  centre.y + distance * VIEW.dir.y,
  centre.z + distance * VIEW.dir.z
);
camera.lookAt(centre);

key.target.position.copy(centre);
scene.add(key.target);

renderer.render(scene, camera);

// Signal the screenshot tool that the frame is ready.
document.title = "READY";
</script>
</body></html>
"""


VIEWS = {
    "assembly": {
        "fov": 24,
        "dir": {"x": 0.62, "y": 0.72, "z": 0.55},
        "key": {"x": 320, "y": 520, "z": 260},
        "groundY": -6.0,
        "zoom": 0.86,
    },
    "exploded": {
        "fov": 24,
        "dir": {"x": 0.60, "y": 0.58, "z": 0.62},
        "key": {"x": 340, "y": 560, "z": 220},
        "groundY": -6.0,
        "zoom": 0.92,
    },
}


def shoot(html: str, out: Path, width: int = 1800, height: int = 1400) -> None:
    """Render one HTML page to PNG with a headless browser."""
    chrome = find_chrome()
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "scene.html"
        page.write_text(html, encoding="utf-8")
        subprocess.run(
            [
                chrome, "--headless", "--disable-gpu", "--no-sandbox",
                "--allow-file-access-from-files", "--disable-web-security",
                "--hide-scrollbars", f"--window-size={width},{height}",
                "--virtual-time-budget=12000",
                f"--screenshot={out.resolve()}",
                page.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    print("wrote", out)


def draw_profile(p: model.Params, out: Path) -> None:
    """
    A plan view of the disc on its pin ring, drawn like a drawing sheet: white
    paper, thin black outlines, chain-dotted centrelines, no shading.
    """
    outline = np.array(model.disc_profile(p, samples_per_lobe=400))
    centres = np.array(model.pin_centres(p))

    figure, axes = plt.subplots(figsize=(9, 9), dpi=170)
    figure.patch.set_facecolor("white")
    axes.set_facecolor("white")

    # centrelines: chain-dotted, the way a drawing marks an axis
    axis = np.linspace(-p.housing_bore - 6, p.housing_bore + 6, 800)
    axes.plot(axis, np.zeros_like(axis), linestyle=(0, (9, 3, 1.5, 3)),
              linewidth=0.6, color="#8a2f2a")
    axes.plot(np.zeros_like(axis), axis, linestyle=(0, (9, 3, 1.5, 3)),
              linewidth=0.6, color="#8a2f2a")

    # pin pitch circle
    angle = np.linspace(0, 2 * math.pi, 720)
    axes.plot(p.pin_radius_circle * np.cos(angle), p.pin_radius_circle * np.sin(angle),
              linestyle=(0, (7, 2, 1.5, 2)), linewidth=0.7, color="#6b7280")

    # pins
    for cx, cy in centres:
        axes.add_patch(plt.Circle((cx, cy), p.roller_radius, fill=False,
                                  linewidth=1.0, edgecolor="#2b2f36"))

    # disc
    closed = np.vstack([outline, outline[0]])
    axes.plot(closed[:, 0], closed[:, 1], linewidth=1.6, color="#111418")
    axes.plot(*zip(*(np.vstack([outline, outline[0]]) * 0)), alpha=0)  # keep limits tidy

    # bore and output holes, as they are on the part
    axes.add_patch(plt.Circle((0, 0), p.disc_bore / 2, fill=False, linewidth=1.2, edgecolor="#111418"))
    for cx, cy in np.array([[p.out_hole_circle * math.cos(2 * math.pi * k / p.out_hole_count),
                             p.out_hole_circle * math.sin(2 * math.pi * k / p.out_hole_count)]
                            for k in range(p.out_hole_count)]):
        axes.add_patch(plt.Circle((cx, cy), p.out_hole_radius, fill=False,
                                  linewidth=1.0, edgecolor="#111418"))

    # callouts
    axes.annotate("", xy=(p.disc_radius_max, 0), xytext=(-p.disc_radius_max, 0),
                  arrowprops={"arrowstyle": "<->", "color": "#2b2f36", "lw": 0.7})
    axes.text(0, 1.8, f"\u00d8{2 * p.disc_radius_max:.2f}", ha="center", va="bottom",
              fontsize=10, color="#2b2f36", family="monospace",
              bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5})

    axes.text(0, -p.pin_radius_circle - p.roller_radius - 9,
              f"{p.lobes} lobes  \u00b7  {p.pin_count} pins  \u00b7  {p.ratio}:1",
              ha="center", va="top", fontsize=11, color="#2b2f36", family="monospace")

    axes.set_aspect("equal")
    axes.set_xlim(-p.housing_bore - 4, p.housing_bore + 4)
    axes.set_ylim(-p.housing_bore - 14, p.housing_bore + 4)
    axes.set_axis_off()

    figure.savefig(out, facecolor="white", bbox_inches="tight", pad_inches=0.3)
    plt.close(figure)
    print("wrote", out)


def main() -> None:
    IMAGE_DIR.mkdir(exist_ok=True)
    params = model.Params()

    for name, view in VIEWS.items():
        parts = part_meshes(params, exploded=(name == "exploded"))
        html = PAGE.replace("__DATA__", json.dumps({"parts": parts}))
        html = html.replace("__VIEW__", json.dumps(view))
        shoot(html, IMAGE_DIR / f"{name}.png")

    draw_profile(params, IMAGE_DIR / "disc-profile.png")


if __name__ == "__main__":
    main()

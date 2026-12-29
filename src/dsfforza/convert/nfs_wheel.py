"""The Carbon Motors E7's steering wheel, made from the Maserati GranTurismo S's (Spec.wheel; research/nfs-hp.md, "The E7's cabin").

Hot Pursuit's has 283 triangles. The Maserati's has the same size (37.1 against 37.5 cm) and layout. As on the real E7 its lower button plates and
lower spoke are the silver V; its round buttons, symbols and trident go, the car's own emblem takes the trident's place.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from dsfforza.formats import carbin

SECTION = "steering_wheel"
EMBLEM = "emblem"  # the sheet's
SILVER = (176, 178, 181)
RIM, HUB, PODS, STITCHES = (21, 21, 22), (27, 27, 28), (15, 15, 16), (40, 40, 41)
COLOURS = {
    "bump_leather2": RIM,
    "bump_leather3": RIM,
    "plastic": PODS,
    "bump_stitching": STITCHES,
}  # the others are its buttons, symbols, trident
SPOKE = 0.05  # m to either side of the middle: the lower spoke, inside the rim
RIM_WIDTH = 0.036  # m: what lies nearer to the outer edge is the rim
TRIDENT = 0.03  # m round the hub's middle
EMBLEM_HEIGHT, EMBLEM_LIFT = 0.05, 0.0015  # m


def _frame(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(centre, axes) of a wheel: rows right, up in its plane, and out of it to the driver (Forza's +z)."""
    centre = (points.min(0) + points.max(0)) / 2
    spots = np.unique(points.round(4), axis=0)
    out = np.linalg.svd(spots - spots.mean(0), full_matrices=False)[2][2]
    out *= 1 if out[2] > 0 else -1
    right = np.cross([0.0, 1.0, 0.0], out)
    right /= np.linalg.norm(right)
    return centre, np.array([right, np.cross(out, right), out])


def build(source: Path, name: str, own: carbin.Section, sheet, add) -> carbin.Section:
    """The new wheel in the place of `own`; `add` is nfs_hp._add. The sheet has the emblem as EMBLEM."""
    from dsfforza.convert.cockpit.geometry import load_cockpit

    donor = next(s for s in load_cockpit(source, name) if s.name == SECTION)
    positions, normals = carbin.pool_arrays(donor.lod0_vertices)[:2]
    centre, axes = _frame(positions)
    local = (positions - centre) @ axes.T
    place, turned = _frame(carbin.pool_arrays(own.lod0_vertices)[0])
    world, facing = local @ turned + place, normals @ axes.T @ turned
    outer = np.linalg.norm(local[:, :2], axis=1).max()
    sections: dict[str, carbin.Section] = {}

    def put(triangles, rgb):
        if len(triangles):
            index = triangles.reshape(-1)
            add(
                sections,
                SECTION,
                0,
                "interior",
                world[index],
                facing[index],
                sheet.solid(rgb, len(index)),
                np.arange(len(index)).reshape(-1, 3),
            )

    trident = []
    for sub in donor.subsections:
        triangles = carbin.sub_tri_array(sub)
        if sub.lod or not len(triangles):
            continue
        middle = local[triangles].mean(1)
        radius = np.linalg.norm(middle[:, :2], axis=1)
        if sub.material in ("chrome", "plastic"):
            badge = (np.abs(middle[:, 0]) < TRIDENT) & (radius < 2 * TRIDENT)
            trident.append(local[triangles[badge]].reshape(-1, 3))
            triangles, middle, radius = triangles[~badge], middle[~badge], radius[~badge]
        if sub.material not in COLOURS:
            continue
        colour = COLOURS[sub.material]
        if sub.material == "plastic":  # the button plates: the lower two are the V's arms
            low = middle[:, 1] < -0.02
            put(triangles[low], SILVER)
            put(triangles[~low], colour)
        elif sub.material == "bump_leather2":
            spoke = (np.abs(middle[:, 0]) < SPOKE) & (middle[:, 1] < 0) & (radius < outer - RIM_WIDTH)
            put(triangles[spoke], SILVER)
            put(triangles[~spoke], colour)
        elif sub.material == "bump_leather3":
            hub = radius < outer - 2 * RIM_WIDTH
            put(triangles[hub], HUB)
            put(triangles[~hub], colour)
        else:
            put(triangles, colour)
    trident = np.concatenate(trident)
    middle = (trident.min(0) + trident.max(0)) / 2
    middle[2] = trident[:, 2].max() + EMBLEM_LIFT
    image = sheet.images[EMBLEM].size
    half = np.array([EMBLEM_HEIGHT * image[0] / image[1], EMBLEM_HEIGHT]) / 2
    corners = np.array([[-1, 1], [1, 1], [1, -1], [-1, -1]])
    quad = np.column_stack([middle[:2] + corners * half, np.full(4, middle[2])]) @ turned + place
    uv = sheet.uv(EMBLEM, np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]))
    # cut to the diamond that the emblem is: it fills its picture and the ground round it is not drawn
    diamond = np.array([[0.5, 0.0], [1.0, 0.5], [0.5, 1.0], [0.0, 0.5]])
    points, spots = (q[0] + diamond[:, :1] * (q[1] - q[0]) + diamond[:, 1:] * (q[3] - q[0]) for q in (quad, uv))
    faces = np.array([[0, 1, 2], [0, 2, 3]])
    if np.cross(points[1] - points[0], points[2] - points[0]) @ turned[2] * _winding(world, facing, donor) < 0:
        faces = faces[:, ::-1]
    add(sections, SECTION, 0, "interior", points, np.repeat(turned[2:], 4, 0), spots, faces)
    return sections[SECTION]


def _winding(world, facing, donor) -> float:
    """1 where a triangle's corners turn so that their cross product points along the normals, -1 where against."""
    sub = max((s for s in donor.subsections if s.lod == 0), key=lambda s: len(s.indices))
    t = carbin.sub_tri_array(sub)
    cross = np.cross(world[t[:, 1]] - world[t[:, 0]], world[t[:, 2]] - world[t[:, 0]])
    return float(np.sign((cross * facing[t].mean(1)).sum()))

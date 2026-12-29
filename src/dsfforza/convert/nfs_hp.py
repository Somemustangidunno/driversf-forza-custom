"""Hot Pursuit (2010) cars as the converter's input (formats/nfs_car.py reads them; research/nfs-hp.md).

`read_car` gives what fh4.read_car gives: a ForzaCar with its scene and the texture sheet its UVs are on, in Forza's model space
(x to the right, y up, the front at -z: Hot Pursuit's and DSF's own axes turned by half a circle). Every mesh becomes a subsection of a
section the damage knows (bumperFa, hooda, trunk ...) under the Forza technique its shader comes closest to:

  *_PaintGloss_*          the body paint; with _ColourOverride a second, fixed colour. A livery is a layer over it, left out here
  Glass_*                 a window, or the clear cover of a lamp
  *Emissive*, Rearlights  where the car's lamp map (red brake, yellow indicator, green white light) is lit, the lamp of that colour
  Phong                   the cabin
"""

from __future__ import annotations

import io
import itertools
import math
import shutil
from collections import defaultdict
from dataclasses import dataclass, field, replace
from functools import lru_cache, partial
from pathlib import Path

import numpy as np
from PIL import Image

from dsfforza.convert import nfs_aero, nfs_bumper, nfs_lamps, nfs_wheel, paint, plates, police, police_agency
from dsfforza.convert.forza2dsf.car import CarDims, ForzaCar, PlateLocator, SceneInputs, tyre_centre
from dsfforza.formats import carbin, nfs_animation, nfs_car
from dsfforza.formats import dds as dds_fmt

SIZE = 2048  # the sheet every family (body, lights, wheel) is read from
SOLID_ROWS = 256  # its last rows: one cell a flat colour
CELL = 32
TURN = np.array([-1.0, 1.0, -1.0])
LODS = 6  # Forza's: 0 the driven car's, 1 to 5
WINDOW_BELT = 0.62  # a glass whose middle is above this share of the car's height is a window

BODY_LODS = (
    0,
    0,
    1,
    2,
    3,
    4,
)  # Hot Pursuit's of the body for each of Forza's: 1 is what is drawn close by, from outside
WHEEL_LODS = (0, 0, 0, 0, 2, 2)  # Hot Pursuit's of a wheel for each of Forza's: its second has a picture for the spokes
SECOND = "second"  # its patch for the panels in a two-tone paint's second colour (alpha 1: paint.stripe_slot)
PAINT = "paint"  # the sheet's patch for it: no stripe (alpha 0)
OVERHANG = 0.3  # of the image: how far a triangle may reach past its edge
LIVERY_UV = 2  # the UV set of the livery layer
LENS_SPLITS = 2  # how often a police light's triangle with two colours is cut
LIGHTS_END = 1.4  # m from the middle: built-in lights past it are the front's or the rear's, the others the roof's and the sides'
DASH_CLEAR, DASH_HALF, DASH_DEPTH = (
    0.0,
    0.75,
    0.35,
)  # m: under the windscreen, from the middle, below the windscreen's foot
HEADER = 0.04  # m: the windscreen's top frame reaches this far behind the glass
# m over the door line: no rear headrest of the open cars reaches higher (24 to 27 cm in 13 cabins)
FRAME_REACH, FRAME_SHARE = (
    0.1,
    0.7,
)  # m: how wide the frame round a windscreen is at most; how much of it the dark one takes
TRIM_REACH, TRIM_OVER, MIRROR_REACH = (
    0.2,
    0.1,
    0.1,
)  # m: from the windscreen's edge, over its foot, round the inside mirror's glass
LIP_REACH = 0.24  # m: how far behind the glass the header of an open car ends at most
BACK_DEPTH = 0.004  # m: behind the panel it is the back of
DARK = (14, 14, 15)
GLOSS_BLACK = (27, 27, 27)  # Hot Pursuit's own of the panels beside the R8 Spyder's windscreen (0xc311fc39)
MIRROR_FRAME = 0.02  # m
POINT_UP, SPLINTER, POINTS_OVER = 0.015, 0.02, 3  # m; m across; one held by another
CORNER_OUT, CORNER_UP = (
    0.6,
    0.05,
)  # m from the middle; over the door line: the seal of the closed car behind an outer mirror
DIAL_REACH, DIAL_LIFT = 0.6, 0.001  # m: round the steering wheel; over the panel they are on
FOOT, FRAME_DEPTH = 0.03, 0.02  # m: over the windscreen's foot; behind the glass
HEADREST = 0.26
RAIL_OVER_DOOR, RAIL_OUT = 0.1, 0.45  # m: over the windscreen's foot, from the middle (the head rests are nearer)
ROOF_DEPTH = 0.06  # m: a roof lining hangs no lower than this under the windscreen's top
COCKPIT_FILES = ("nodamage_lod0.xds", "interior_lod0.xds", "lights_lod0.xds", "carattribs.xml")
MIRROR_HALF = 0.25  # m: an inside mirror reaches less far from the middle, a frame's lining further
NOT_BORROWED = ("mirrorl", "mirrorr", "hooda")  # a Forza cockpit's sections of the outside: this car has its own
REPEATED = 1.5  # a pattern's texture is laid over its mesh more than this often
# repeats of the pattern each way on the sheet; the LODs that have it (the coarser are its mean colour)
GRILLE_BLOCK, GRILLE_LODS = 2, 3
GRILLE_HOLE = (8, 8, 9)
UNDER_OVERLAY = 0.008  # m: the paint an overlay lies on is this near under it
SAME_PLACE = 0.006  # m: two layers of one overlay
OVERLAY_LIFT = 0.0015  # m: an emblem over the paint it is drawn on
SMOKED = (20, 20, 22)  # a police light that is off

# Which of a shader's textures is its colour, in the order of the material's imports. Most have the normal map first.
COLOUR_TEXTURE = {
    "Vehicle_Opaque_Textured_Phong": 0,
    "Vehicle_Opaque_Textured": 0,
    "Vehicle_Opaque_Textured_Normalmapped_AO": None,  # shading alone: a flat colour
    "Vehicle_Tyre": 0,
}


@dataclass(frozen=True)
class Spec:
    """One car: Hot Pursuit's id, the name the package gets, and the Forza car its figures are derived from (build/nfs_hp.py)."""

    car: int
    media: str
    make: str
    model: str
    year: int
    base: str
    kw: float
    nm: float
    kg: float
    mph: float
    colours: tuple[
        tuple[int, int, int], ...
    ] = ()  # the paint Hot Pursuit shows it in; the others are in its files (game/nfs_paints.py)
    badge: tuple[float, float, float, float] | None = (
        None  # where the maker's emblem is on the texture of the car's badges (a maker DSF lacks)
    )
    cabin: str = ""  # the Forza car with the same dash and seats: its cockpit is this car's too
    paints_of: str | None = (
        None  # the Forza car whose factory colours are its too: None: `cabin`, else `base`; "": no other colours
    )
    second: frozenset[int] | None = None  # two-tone paints: the paint materials in the second colour
    rear_drive: bool = False  # where `base` drives all four wheels
    open_top: bool = False  # where `cabin` has a roof: its lining is left out
    forza_bumper: bool = False  # its front bumper is the `cabin` car's (convert/nfs_bumper.py)
    wheel: str = (
        ""  # the Forza car whose steering wheel is made into its own (convert/nfs_wheel.py), for a car without `cabin`
    )
    dark_frame: bool = False  # the bright moulding round its windscreen is gloss black
    stripe_paints: bool = False  # each of its paints has a stripe colour of its own
    stripes: bool = False  # its own livery layer is the car's stripes (a police car's is its county's: left out)
    built_in_lights: bool = False  # as a police car it flashes its own red and blue lights, and gets no roof bar
    # a police car's own roof bar: its box (low, high corner in Hot Pursuit's axes), measured on the mesh
    light_bar: tuple[tuple[float, float, float], tuple[float, float, float]] | None = None

    @property
    def display(self) -> str:
        return f"{self.make} {self.model} ({self.year})"


@dataclass
class Sheet:
    """The one texture of the car: its images packed on shelves, flat colours in the cells below."""

    images: dict = field(default_factory=dict)  # key: (image, wanted size)
    places: dict = field(default_factory=dict)  # key: (x, y, w, h)
    cells: dict = field(default_factory=dict)
    raw: bytes = b""

    def want(self, key, image: Image.Image) -> None:
        self.images.setdefault(key, image)

    def pack(self) -> None:
        """Every image at its own size, the largest halved until all fit."""
        size = {k: im.size for k, im in self.images.items()}
        while True:
            self.places, x, y, shelf, fits = {}, 0, 0, 0, True
            for key in sorted(size, key=lambda k: (-size[k][1], -size[k][0])):
                w, h = size[key]
                if x + w > SIZE:
                    x, y, shelf = 0, y + shelf, 0
                if y + h > SIZE - SOLID_ROWS or w > SIZE:
                    fits = False
                    break
                self.places[key] = (x, y, w, h)
                x, shelf = x + w, max(shelf, h)
            if fits:
                return
            big = max(size, key=lambda k: size[k][0] * size[k][1])
            size[big] = (size[big][0] // 2, size[big][1] // 2)

    def uv(self, key, uv: np.ndarray) -> np.ndarray:
        """UVs of 0 to 1 on the image, on the sheet: half a texel from its edges, so nothing of a neighbour is filtered in."""
        x, y, w, h = self.places[key]
        return (np.clip(uv, 0.5 / np.array([w, h]), 1 - 0.5 / np.array([w, h])) * (w, h) + (x, y)) / SIZE

    def solid(self, rgb: tuple[int, int, int], count: int) -> np.ndarray:
        per_row = SIZE // CELL
        i = self.cells.setdefault(tuple(int(c) for c in rgb), len(self.cells))
        if i >= per_row * (SOLID_ROWS // CELL):
            raise ValueError("too many flat colours")
        at = ((i % per_row + 0.5) * CELL, SIZE - SOLID_ROWS + (i // per_row + 0.5) * CELL)
        return np.tile(np.array(at) / SIZE, (count, 1))

    def finish(self) -> None:
        sheet = Image.new("RGBA", (SIZE, SIZE))
        for key, (x, y, w, h) in self.places.items():
            im = self.images[key]
            sheet.paste(im if im.size == (w, h) else im.resize((w, h), Image.Resampling.LANCZOS), (x, y))
        for rgb, i in self.cells.items():
            x, y = i % (SIZE // CELL) * CELL, SIZE - SOLID_ROWS + i // (SIZE // CELL) * CELL
            sheet.paste((*rgb, 255), (x, y, x + CELL, y + CELL))
        self.raw = sheet.tobytes()


@lru_cache(maxsize=1)
def shared_textures(game: Path) -> dict[int, nfs_car.Resource]:
    return {r.id: r for r in nfs_car.read(game / "VEHICLES" / "VEHICLETEX.BIN") if r.type == nfs_car.TEXTURE}


class Source:
    """The car's file with the shared textures, and its materials."""

    def __init__(self, game: Path, car: int) -> None:
        self.car = nfs_car.load(game, car)
        self.shared = shared_textures(Path(game))
        self.decoded: dict[int, Image.Image | None] = {}

    def image(self, texture: int) -> Image.Image | None:
        if texture not in self.decoded:
            r = self.car.resources.get(texture) or self.shared.get(texture)
            image = None
            if r is not None and r.type == nfs_car.TEXTURE:
                fourcc, w, h, data = nfs_car.texture(r)
                if fourcc in ("DXT1", "DXT5"):
                    top = max(w // 4, 1) * max(h // 4, 1) * (8 if fourcc == "DXT1" else 16)
                    dds = dds_fmt.dds_header(w, h, 1, None, fourcc.encode()) + data[:top]
                    image = Image.open(io.BytesIO(dds)).convert("RGBA")
            self.decoded[texture] = image
        return self.decoded[texture]

    def textures(self, material: int) -> list[int]:
        return [i for i, _ in self.car.resources[material].imports[1:]] if material in self.car.resources else []

    def constant(self, material: int) -> tuple[int, int, int] | None:
        """The material's own colour: the last (r, g, b, 1) of its constants, in linear light. Up to four floats of leftovers follow it. A painted
        panel has two, its colour in the light and in the shade; where the second is plain black the first says what it is."""
        r = self.car.resources.get(material)
        if r is None:
            return None
        end = min((at for _, at in r.imports[1:]), default=len(r.blocks[0])) // 4 * 4
        values = np.frombuffer(r.blocks[0][:end], "<f4")

        def colour(at: int) -> np.ndarray | None:
            rgb = values[at : at + 3]
            return rgb if at >= 0 and values[at + 3] == 1 and ((rgb >= 0) & (rgb <= 1)).all() else None

        for at in range(len(values) - 4, max(len(values) - 9, -1), -1):
            rgb = colour(at)
            if rgb is not None and not (rgb > 1e-6).any():
                rgb = colour(at - 4)
            if rgb is not None and (rgb > 1e-6).any():
                return tuple(round(paint.linear_to_srgb(float(c)) * 255) for c in rgb)
        return None

    def weave(self, mesh: nfs_car.Mesh) -> tuple[int, int, int] | None:
        """The colour of a "livery" that is a surface: one of the shared textures with no hole in it, the carbon fibre's."""
        first = next(iter(self.textures(mesh.material)), None) if mesh.shader.endswith("_Livery") else None
        if first not in self.shared or (image := self.image(first)) is None:
            return None
        rgba = np.asarray(image).reshape(-1, 4)
        return tuple(int(c) for c in rgba[:, :3].mean(0)) if rgba[:, 3].min() == 255 else None

    def uv_set(self, mesh: nfs_car.Mesh) -> int:
        """The UV set the mesh's colour texture is laid by: a "_Livery" shader's texture has a set of its own, but for the paint's livery."""
        return (
            LIVERY_UV
            if mesh.shader.endswith("_Livery") and "Paint" not in mesh.shader and mesh.uvs.shape[1] > LIVERY_UV
            else 0
        )

    def pattern(self, mesh: nfs_car.Mesh) -> int | None:
        """The texture of a mesh it is repeated over and that has holes: a grille's."""
        texture = self.colour_texture(mesh) if "Textured" in mesh.shader else None
        if texture is None or not len(mesh.triangles):
            return None
        uv = np.nan_to_num(mesh.uvs[:, self.uv_set(mesh)])[np.unique(mesh.triangles)]
        holes = (np.asarray(self.image(texture))[..., 3] < 128).mean()
        return texture if np.ptp(uv, axis=0).max() > REPEATED and 0.05 < holes < 0.95 else None

    def stripe(self, mesh: nfs_car.Mesh) -> int | None:
        """The livery layer of the car's own on a paint mesh: laid over it by UV set LIVERY_UV, its alpha the mask."""
        first = next(iter(self.textures(mesh.material)), None) if mesh.shader.endswith("_Livery") else None
        own = first is not None and first not in self.shared and "PaintGloss" in mesh.shader
        return first if own and mesh.uvs.shape[1] > LIVERY_UV and self.image(first) is not None else None

    def colour_texture(self, mesh: nfs_car.Mesh) -> int | None:
        textures = self.textures(mesh.material)
        index = COLOUR_TEXTURE.get(mesh.shader, 1 if "ormal" in mesh.shader else None)
        if index is None or index >= len(textures) or self.image(textures[index]) is None:
            return None
        return textures[index]


def _wrapped(uv: np.ndarray, triangles: np.ndarray) -> np.ndarray | None:
    """The corners' UVs in the image's 0 to 1, moved by whole images a triangle: (m, 3, 2). A corner may hang over the edge (the sheet takes
    the edge's texel); None when more than a tenth of the triangles need the image repeated."""
    if not len(triangles):
        return None
    corners = uv[triangles]
    corners = corners - np.floor(corners.mean(1))[:, None]
    over = (corners.min((1, 2)) < -OVERHANG) | (corners.max((1, 2)) > 1 + OVERHANG)
    return corners if over.mean() <= 0.1 else None


LAMPS = {"head": "oldhead", "tail": "tail_light", "reverse": "reverse_light"}


def _pieces(positions: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """The connected piece each triangle is of (vertices at one place are one)."""
    _, same = np.unique(np.round(positions * 1000).astype(int), axis=0, return_inverse=True)
    t = same.reshape(-1)[triangles]
    label = np.arange(int(t.max()) + 1)
    while True:  # every vertex takes the lowest label of its triangles until none changes
        lowest = label[t].min(1)
        new = label.copy()
        np.minimum.at(new, t.reshape(-1), np.repeat(lowest, 3))
        if (new == label).all():
            return label[t[:, 0]]
        label = new[new]


def window_names(positions: np.ndarray, triangles: np.ndarray, split: float) -> np.ndarray:
    """Forza's section for each window triangle: glassF, glassR, glassLF ... (positions in Forza's axes: the front at -z, the left at -x).
    A pane is a connected piece; the ones that look sideways are a front or a rear door's by which side of `split` (z) they are on."""
    out = np.full(len(triangles), "body", dtype="U8")
    corners = positions[triangles]
    facing = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    pieces = _pieces(positions, triangles)
    for piece in np.unique(pieces):
        k = pieces == piece
        area = np.abs(facing[k]).sum(0)
        middle = corners[k].reshape(-1, 3).mean(0)
        if area[0] > max(area[1], area[2]):
            out[k] = "glass" + ("L" if middle[0] < 0 else "R") + ("F" if middle[2] < split else "R")
        elif np.ptp(corners[k][..., 0]) > 0.7 and area[1] < 6 * area[2]:
            out[k] = "glassF" if middle[2] < split else "glassR"
    return out


def part_sections(car: nfs_car.Car) -> dict[int, str]:
    """{hanging part: the section it is}, by where it sits: the numbers are each car's own."""
    points = defaultdict(list)
    for mesh in car.meshes(car.lods(car.models[1])[0]):
        for part in np.unique(mesh.parts):
            points[int(part)].append(mesh.positions[mesh.parts == part])
    out = {}
    for part, chunks in points.items():
        p = np.concatenate(chunks)
        low, high = p.min(0), p.max(0)
        width, middle = high[0] - low[0], (low + high) / 2
        if width < 0.6 and abs(middle[0]) > 0.2 and -0.6 < middle[2] < 1 and high[2] - low[2] < 0.35:
            out[part] = "steering_wheel"
        elif low[2] < 0 < high[2]:
            out[part] = "body"  # a whole shell
        elif width > 1.6 and low[1] < 0.45:
            out[part] = "bumperFa" if middle[2] > 0 else "bumperRa"
        elif middle[1] > 0.5:
            out[part] = "hooda" if middle[2] > 0 else "trunk"
        else:
            out[part] = "body"
    return out


def _add(sections: dict, name: str, lod: int, technique: str, positions, normals, uv, triangles) -> None:
    if not len(triangles):
        return
    used, local = np.unique(triangles, return_inverse=True)
    zero = (0.0, 0.0, 0.0)
    section = sections.setdefault(name, carbin.Section(name, zero, zero, zero))
    pool = section.lod_vertices if lod else section.lod0_vertices
    first = len(pool)
    pool.extend(
        carbin.Vertex(tuple(p), tuple(t), tuple(t), tuple(n))
        for p, t, n in zip(positions[used].tolist(), uv[used].tolist(), normals[used].tolist(), strict=True)
    )
    indices = (local.reshape(-1) + first).tolist()
    section.subsections.append(carbin.SubSection(technique, lod, 4, (0.0, 1.0, 0.0, 1.0) * 2, indices))


def _grille(image: Image.Image) -> Image.Image:
    """GRILLE_BLOCK by GRILLE_BLOCK repeats of a pattern, on black where it has holes."""
    ground = Image.new("RGBA", image.size, (*GRILLE_HOLE, 255))
    ground.alpha_composite(image)
    w, h = image.size
    block = Image.new("RGBA", (w * GRILLE_BLOCK, h * GRILLE_BLOCK))
    for x in range(GRILLE_BLOCK):
        for y in range(GRILLE_BLOCK):
            block.paste(ground, (x * w, y * h))
    return block


def _in_blocks(mesh: nfs_car.Mesh, uv_set: int) -> nfs_car.Mesh:
    """The mesh cut where its pattern's block (_grille) starts again, so each triangle has its place on one block."""
    n, sets = len(mesh.positions), mesh.uvs.shape[1]
    uvs = np.nan_to_num(mesh.uvs.astype(float))
    values = np.concatenate([mesh.positions, mesh.normals, uvs.reshape(n, -1)], 1).astype(float)
    first = mesh.triangles[:, :1].repeat(3, 1)[..., None]  # (what is not blended is the first corner's)
    rest = np.concatenate([values[mesh.triangles], first], 2)
    for axis in (6 + 2 * uv_set, 7 + 2 * uv_set):
        pieces, line = [], np.floor(rest[..., axis].min() / GRILLE_BLOCK) + 1
        while len(rest) and rest[..., axis].max() > line * GRILLE_BLOCK:
            under, rest = _split(rest, axis, line * GRILLE_BLOCK)
            pieces.append(under)
            line += 1
        rest = np.concatenate([*pieces, rest])
    flat = rest.reshape(-1, rest.shape[2])
    source = flat[:, -1].round().astype(int)
    return replace(
        mesh,
        positions=flat[:, :3].astype(mesh.positions.dtype),
        normals=flat[:, 3:6].astype(mesh.normals.dtype),
        uvs=flat[:, 6:-1].reshape(-1, sets, 2),
        bones=mesh.bones[source],
        weights=mesh.weights[source],
        parts=mesh.parts[source],
        looseness=mesh.looseness[source],
        triangles=np.arange(len(flat)).reshape(-1, 3),
    )


def _split_corners(positions, normals, triangles, corners):
    """The mesh with a vertex a corner, where moving UVs by whole images gave one vertex two of them."""
    flat = triangles.reshape(-1)
    return positions[flat], normals[flat], corners.reshape(-1, 2), np.arange(len(flat)).reshape(-1, 3)


def _quartered(mesh: nfs_car.Mesh, which: np.ndarray) -> nfs_car.Mesh:
    """The mesh with the triangles of `which` each cut into four at the middles of their edges."""
    a, b, c = mesh.triangles[which].T
    if not len(a):
        return mesh
    first, n = len(mesh.positions), len(a)
    ends = np.concatenate([np.stack(e, 1) for e in ((a, b), (b, c), (c, a))])
    ab, bc, ca = (first + n * i + np.arange(n) for i in range(3))
    pieces = [np.stack(t, 1) for t in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))]
    grown = {}
    for name in ("positions", "normals", "uvs", "bones", "weights", "parts", "looseness"):
        values = getattr(mesh, name)
        middle = values[ends].mean(1) if values.dtype.kind == "f" else values[ends[:, 0]]
        grown[name] = np.concatenate([values, middle.astype(values.dtype)])
    return replace(mesh, triangles=np.concatenate([mesh.triangles[~which], *pieces]), **grown)


def _within(corners: np.ndarray, axis: int) -> np.ndarray:
    """The triangles (n, 3, values) cut to where the value `axis` is 0 to 1."""
    out = []
    for triangle in corners[(corners[..., axis].max(1) >= 0) & (corners[..., axis].min(1) <= 1)]:
        polygon = list(triangle)
        for bound, sign in ((0.0, 1), (1.0, -1)):
            kept = []
            for a, b in zip(polygon, polygon[1:] + polygon[:1], strict=True):
                da, db = sign * (a[axis] - bound), sign * (b[axis] - bound)
                if da >= 0:
                    kept.append(a)
                if da * db < 0:
                    kept.append(a + (b - a) * da / (da - db))
            polygon = kept
        out += [(polygon[0], polygon[i], polygon[i + 1]) for i in range(1, len(polygon) - 1)]
    return np.array(out).reshape(-1, 3, corners.shape[2])


class Builder:
    def __init__(
        self,
        source: Source,
        sheet: Sheet,
        *,
        police: bool = False,
        light_bar=None,
        built_in_lights=False,
        stripes=False,
        second: frozenset[int] = frozenset(),
        stripe_paints: bool = False,
        bare_front: bool = False,
    ) -> None:
        self.light_bar = light_bar  # Spec.light_bar
        self.built_in_lights = built_in_lights and police
        self.stripes = stripes and not police
        self.beacons = defaultdict(
            lambda: defaultdict(lambda: defaultdict(list))
        )  # {siren lamp: {lod: {lens colour: triangles}}}
        self.source, self.sheet, self.police = source, sheet, police  # police: its own red and blue lights stay
        self.parts = part_sections(source.car)
        self.spoiler = nfs_animation.spoiler(source.car)
        self.resting = nfs_aero.rest(self.spoiler) if self.spoiler else {}
        self.parts.update({bone: nfs_aero.PREFIX + str(bone) for bone in self.resting})
        body = np.concatenate([m.positions for m in source.car.meshes(source.car.lods(source.car.models[0])[0])])
        self.belt = body[:, 1].min() + WINDOW_BELT * (body[:, 1].max() - body[:, 1].min())
        place = {w.name: w.position[2] for w in source.car.wheels}
        self.door_split = (
            -(place["FrontLeft"] + place["RearLeft"]) / 2
        )  # the middle of the wheelbase: where a B-pillar is
        self.plates: list[PlateLocator] = []
        self.second, self.cut_out = second, np.zeros((0, 3))
        self.painted: list = []
        self.solid_paint = np.zeros((0, 3, 3))
        self.stripe_paints, self.bare_front = stripe_paints, bare_front
        finest = [m for model in source.car.models for m in source.car.meshes(source.car.lods(model)[0])]
        self.lamps = nfs_lamps.Lamps(source, finest, self._no_lamp)
        self.sections: dict[str, carbin.Section] = {}
        self.cabin: dict[str, carbin.Section] = {}
        self.dials: list[tuple] = []  # (positions, normals, UVs, triangles) of the lit, textured parts: _dials_inside

    def plan(self) -> None:
        """The images the meshes draw with, before a UV is given out."""
        car = self.source.car
        models = [*car.models, *(m for w in car.wheels for m in w.models)]
        for model in models:
            for lod in car.lods(model)[:LODS]:
                for mesh in car.meshes(lod):
                    texture = self.source.colour_texture(mesh)
                    if texture is None or self.technique(mesh) in ("body_fh4", "window", None):
                        continue
                    if self.source.pattern(mesh) is not None:
                        self.sheet.want((texture, "grille"), _grille(self.source.image(texture)))
                        continue
                    if _wrapped(np.nan_to_num(mesh.uvs[:, self.source.uv_set(mesh)]), mesh.triangles) is not None:
                        self.sheet.want(texture, self.source.image(texture))
        if self.stripes:
            for model in car.models:
                for mesh in car.meshes(car.lods(model)[0]):
                    if (stripe := self.source.stripe(mesh)) is not None:
                        image = self.source.image(stripe)
                        if self.stripe_paints:  # its mask alone: the colour is the paint's (paint.stripe_slot)
                            image = Image.merge("RGBA", (*[Image.new("L", image.size, 255)] * 3, image.getchannel("A")))
                        self.sheet.want(stripe, image)
        for key, image in self.lamps.images.items():
            self.sheet.want(key, image)
        self.sheet.want(PAINT, Image.new("RGBA", (256, 256), (255, 255, 255, 0)))
        if self.second:
            self.sheet.want(SECOND, Image.new("RGBA", (256, 256), (255, 255, 255, 255)))
        self.sheet.pack()

    def technique(self, mesh: nfs_car.Mesh) -> str | None:
        """What the whole mesh is drawn as, before its lamps are taken out. None: not at all."""
        s = mesh.shader
        if "Blur" in s and "Brakedisc" not in s:
            return None  # the turning wheel's picture: the converter makes its own
        if "PaintGloss" in s:
            second = "ColourOverride" in s and self.source.constant(mesh.material) not in (
                None,
                (255, 255, 255),
            )  # white: the paint's own
            return "dsf_trim_gloss" if second or self.source.weave(mesh) is not None else "body_fh4"
        if "Glass" in s:
            return "window" if float(np.median(mesh.positions[:, 1])) > self.belt else "glass"
        if s == "Vehicle_Tyre":
            return "tire"
        if "Wheel" in s:
            return "rim"
        if "Phong" in s:
            return "interior"
        if "LocalEmissive" in s:
            return "dsf_trim_art" if self.police and "Glass" not in s else "dsf_trim_gloss"  # a police light
        if "Reflective" in s and "Textured" not in s:
            return "chrome" if "Emissive" in s else "mirror"
        if "Greyscale" in s or "1Bit" in s:
            return "badge"  # an overlay on the paint, cut out by its alpha: emblems, lettering, meshes
        return "dsf_trim_art"

    def uv(self, mesh: nfs_car.Mesh, technique: str):
        """(positions, normals, UVs on the sheet, triangles)"""
        off = "LocalEmissive" in mesh.shader and not self.police
        texture = None if off else self.source.colour_texture(mesh)
        uv = np.nan_to_num(mesh.uvs[:, self.source.uv_set(mesh)].astype(float))
        if self.source.pattern(mesh) is not None:
            texture, uv = (texture, "grille"), uv / GRILLE_BLOCK
        if technique in (
            "body_fh4",
            "body",
        ):  # spread over a plain patch: paint on one texel would count as a flat trim (forza_materials' swatch)
            low, high = np.percentile(uv, (0, 100), axis=0)
            return (
                mesh.positions,
                mesh.normals,
                self.sheet.uv(PAINT if technique == "body_fh4" else SECOND, (uv - low) / np.maximum(high - low, 1e-6)),
                mesh.triangles,
            )
        if technique not in ("body_fh4", "window") and texture in self.sheet.places:
            corners = _wrapped(uv, mesh.triangles)
            if corners is not None:
                p, n, t, tri = _split_corners(mesh.positions, mesh.normals, mesh.triangles, corners)
                return p, n, self.sheet.uv(texture, t), tri
        rgb = self.source.constant(mesh.material)
        if texture is not None:
            image = self.sheet.images[texture] if isinstance(texture, tuple) else self.source.image(texture)
            rgb = tuple(np.asarray(image)[..., :3].reshape(-1, 3).mean(0).astype(int))
        if off:
            rgb = SMOKED
        if technique in ("window", "glass"):
            rgb = (40, 44, 48)
        elif "PaintGloss" in mesh.shader and (weave := self.source.weave(mesh)) is not None:
            rgb = weave
        elif technique in ("chrome", "mirror"):
            rgb = (200, 200, 202)
        elif technique == "rim":
            rgb = (150, 150, 152)
        return mesh.positions, mesh.normals, self.sheet.solid(rgb or (24, 24, 25), len(mesh.positions)), mesh.triangles

    def _without_beacons(self, mesh: nfs_car.Mesh, lod: int) -> nfs_car.Mesh:
        """The mesh without the police lights' lenses, which go to the siren lamps: the red and the blue texels of its lights, by the end
        of the car they are at. Their tinted covers are not drawn (a siren lamp's lens glows itself)."""
        if "Glass" in mesh.shader:
            return replace(mesh, triangles=mesh.triangles[:0])
        texture = self.source.colour_texture(mesh)
        if texture is None:
            return mesh
        image = np.asarray(self.source.image(texture)).astype(int)

        def lens(uv: np.ndarray) -> np.ndarray:
            """0 none, 1 red, 2 blue"""
            h, w = image.shape[:2]
            r, g, b = np.moveaxis(
                image[(uv[..., 1] % 1 * h).astype(int) % h, (uv[..., 0] % 1 * w).astype(int) % w, :3], -1, 0
            )
            lit = np.maximum(r, b) > police.LENS_MIN
            return np.where(lit & (r > 1.5 * np.maximum(g, b)), 1, np.where(lit & (b > 1.5 * np.maximum(r, g)), 2, 0))

        for _ in range(
            LENS_SPLITS if lod < 2 else 0
        ):  # a triangle across the border of two colours is halved both ways
            uv = np.nan_to_num(mesh.uvs[:, 0])[mesh.triangles]
            middle = uv.mean(1)
            points = lens(np.concatenate([middle[:, None], uv * 0.8 + middle[:, None] * 0.2], 1))
            mesh = _quartered(mesh, (points != points[:, :1]).any(1))
        colour = lens(np.nan_to_num(mesh.uvs[:, 0])[mesh.triangles].mean(1))
        corners = mesh.positions[mesh.triangles] * TURN
        normals = (mesh.normals[mesh.triangles] * TURN).mean(1)
        for i in np.flatnonzero(colour):
            z = corners[i, :, 2].mean()
            ends = (0, 2, 1) if colour[i] == 1 else (5, 3, 4)  # police.OWN_LIGHT_ENDS: roof and sides, front, rear
            lamp = ends[0 if abs(z) < LIGHTS_END else 1 if z < 0 else 2]
            glow = ("siren", police_agency.RED if colour[i] == 1 else police_agency.BLUE)
            self.beacons[lamp][lod][glow].append((tuple(map(tuple, corners[i].tolist())), normals[i]))
        return replace(mesh, triangles=mesh.triangles[colour == 0])

    def _at_rest(self, mesh: nfs_car.Mesh) -> nfs_car.Mesh:
        """The mesh with its spoiler down, where the clips start."""
        positions, normals = mesh.positions, mesh.normals
        for bone, matrix in self.resting.items():
            k = mesh.parts == bone
            if k.any() and not np.allclose(matrix, np.eye(4), atol=1e-4):
                positions, normals = positions.copy(), normals.copy()
                positions[k] = positions[k] @ matrix[:3, :3].T + matrix[:3, 3]
                normals[k] = normals[k] @ matrix[:3, :3].T
        return replace(mesh, positions=positions, normals=normals)

    def _stripe(self, mesh: nfs_car.Mesh, lod: int, texture: int, *, hanging: bool) -> None:
        """The stripe's layer just over the paint, where its image is (the image's edge is not repeated past it)."""
        parts = mesh.parts[mesh.triangles[:, 0]] if hanging else np.zeros(len(mesh.triangles), int)
        values = np.concatenate([mesh.positions, mesh.normals, np.nan_to_num(mesh.uvs[:, LIVERY_UV])], 1).astype(float)
        for number in np.unique(parts):
            cut = _within(values[mesh.triangles[parts == number]], 7)
            cut[..., 6] -= np.floor(cut[..., 6].mean(1))[:, None]
            flat = cut.reshape(-1, 8)
            normals = flat[:, 3:6] / np.maximum(np.linalg.norm(flat[:, 3:6], axis=1), 1e-9)[:, None]
            positions = flat[:, :3] + OVERLAY_LIFT * normals
            uv, index = self.sheet.uv(texture, flat[:, 6:]), np.arange(len(flat)).reshape(-1, 3)
            name = self.parts.get(int(number), "body") if hanging else "body"
            technique = "body" if self.stripe_paints else "badge"
            _add(self.sections, name, lod, technique, positions * TURN, normals * TURN, uv, index)

    def _drawn_cut_out(self, mesh: nfs_car.Mesh) -> np.ndarray:
        """Which triangles of a soft-edged overlay ("Greyscale") Hot Pursuit draws a second time with its edge cut ("1Bit"): an emblem that
        needs nothing under it, on a grille too. The paint patch of the others (a fuel flap's) would show as a box around it."""
        centres = mesh.positions[mesh.triangles].mean(1)
        if not len(self.cut_out) or not len(centres):
            return np.zeros(len(centres), bool)
        return np.linalg.norm(centres[:, None] - self.cut_out[None], axis=2).min(1) < SAME_PLACE

    def _panel_technique(self, panel: nfs_car.Mesh) -> str:
        technique = self.technique(panel)
        return "body" if technique == "body_fh4" and panel.material in self.second else technique

    def _panels_round(self, mesh: nfs_car.Mesh) -> list[tuple[nfs_car.Mesh, np.ndarray]]:
        """The car's painted panels (their colour may be one of their own) next to the triangles of a mesh, and which triangles each is next to."""
        if not len(mesh.triangles) or not self.painted:
            return []
        centres = mesh.positions[mesh.triangles].mean(1)
        away = [np.linalg.norm(centres[:, None] - points[None], axis=2).min(1) for points, _ in self.painted]
        nearest = np.argmin(away, 0)
        return [(self.painted[i][1], nearest == i) for i in np.unique(nearest)]

    def _front_board(self, mesh: nfs_car.Mesh, lod: int, *, hanging: bool) -> None:
        """The board of a front plate that is left out, in the colour of the panel round it: Hot Pursuit has a hole in the bumper behind it (the R8 Spyder)."""
        board = (
            _plate_triangles(mesh) & (mesh.positions[mesh.triangles].mean(1)[:, 2] > 0)
            if self.bare_front
            else np.zeros(0, bool)
        )
        if not board.any():
            return
        triangles = mesh.triangles[board]
        name = self.parts.get(int(mesh.parts[triangles[0, 0]]), "body") if hanging else "body"
        whole = replace(mesh, triangles=triangles)
        for panel, which in self._panels_round(whole):
            piece = replace(whole, triangles=triangles[which], material=panel.material, shader=panel.shader)
            technique = self._panel_technique(panel)
            positions, normals, uv, index = self.uv(piece, technique)
            _add(self.sections, name, lod, technique, positions * TURN, normals * TURN, uv, index)

    def _without_replaced(self, mesh: nfs_car.Mesh, lod: int) -> nfs_car.Mesh:
        """The mesh without what DSF puts its own of: a police car's roof bar, and the licence plates (LOD 0's are kept as places)."""
        if self.police and self.light_bar is not None:
            corners = mesh.positions[mesh.triangles]
            low, high = self.light_bar
            mesh = replace(mesh, triangles=mesh.triangles[~((corners > low) & (corners < high)).all((1, 2))])
        plate = _plate_triangles(mesh)
        if lod == 0:
            used = np.unique(mesh.triangles[plate])
            for end, bone in ((1, "boneBumperF_license"), (-1, "boneTrunk")):  # Forza's front is at -z
                side = used[mesh.positions[used, 2] * end > 0]
                if len(side):
                    p, n = (mesh.positions[side] * TURN).astype(float), (mesh.normals[side] * TURN).astype(float)
                    self.plates.append(PlateLocator(p, n, bone))
        return replace(mesh, triangles=mesh.triangles[~plate])

    def body_mesh(self, mesh: nfs_car.Mesh, lod: int, *, hanging: bool, technique: str | None = None) -> None:
        if self.built_in_lights and "LocalEmissive" in mesh.shader:
            mesh = self._without_beacons(mesh, lod)
        if technique is None:
            mesh = self._lamp_bodies(mesh, lod, hanging=hanging)
            technique = self.technique(mesh)
            if technique == "body_fh4" and mesh.material in self.second:
                technique = "body"
            if self.source.pattern(mesh) is not None:
                technique = "dsf_trim_art"  # as Forza's grille1: the pattern on black, no holes
                if lod < GRILLE_LODS:
                    mesh = _in_blocks(mesh, self.source.uv_set(mesh))
            if technique == "badge" and "Greyscale" in mesh.shader:
                mesh = replace(mesh, triangles=mesh.triangles[~self._drawn_cut_out(mesh)])
                # the paint with the overlay's shading: a handle's recess or a fuel flap is a hole in the body without it
                hole = replace(mesh, triangles=mesh.triangles[~self._on_paint(mesh)])
                for under, which in self._panels_round(hole):
                    self.body_mesh(
                        replace(hole, triangles=hole.triangles[which], material=under.material, shader=under.shader),
                        lod,
                        hanging=hanging,
                        technique=self._panel_technique(under),
                    )
                mesh = replace(mesh, positions=mesh.positions + OVERLAY_LIFT * mesh.normals)
        if technique is None:
            return
        mesh = self._without_replaced(self._at_rest(mesh) if hanging else mesh, lod)
        if not len(mesh.triangles):
            return
        if self.stripes and technique == "body_fh4" and (stripe := self.source.stripe(mesh)) is not None:
            self._stripe(mesh, lod, stripe, hanging=hanging)
        positions, normals, uv, triangles = self.uv(mesh, technique)
        if (
            lod == 0
            and technique == "dsf_trim_art"
            and "Emissive" in mesh.shader
            and self.source.colour_texture(mesh) is not None
        ):
            self.dials.append((positions * TURN, normals * TURN, uv, triangles))
        source_triangles = mesh.triangles
        panes = window_names(positions * TURN, triangles, self.door_split) if technique == "window" else None
        part = mesh.parts[source_triangles[:, 0]] if hanging else np.zeros(len(triangles), int)
        out_p, out_n = positions * TURN, normals * TURN
        if panes is not None and not hanging:
            for name in np.unique(panes):
                _add(self.sections, name, lod, technique, out_p, out_n, uv, triangles[panes == name])
            return
        for number in np.unique(part):
            name = self.parts.get(int(number), "body") if hanging else "body"
            if name == "steering_wheel" or (technique == "interior" and name == "body"):
                name = "steering_wheel" if name == "steering_wheel" else "interior"
            pick = triangles[part == number]
            if technique == "mirror":
                left = out_p[pick].mean(1)[:, 0] < 0
                _add(self.sections, name, lod, "mirrorLeft", out_p, out_n, uv, pick[left])
                _add(self.sections, name, lod, "mirrorRight", out_p, out_n, uv, pick[~left])
                continue
            _add(self.sections, name, lod, technique, out_p, out_n, uv, pick)
            if lod == 0 and name in ("interior", "steering_wheel"):
                _add(self.cabin, name, 0, "interior", out_p, out_n, uv, pick)

    def _no_lamp(self, mesh: nfs_car.Mesh) -> bool:
        return self.source.pattern(mesh) is not None or (self.police and "LocalEmissive" in mesh.shader)

    def _lamp_bodies(self, mesh: nfs_car.Mesh, lod: int, *, hanging: bool) -> nfs_car.Mesh:
        """Draws the mesh's lamps (nfs_lamps); returns what is left of it."""
        kinds, key = self.lamps.kinds(mesh), self.lamps.key(mesh) if self.lamps.is_body(mesh) else None
        for kind in np.unique(kinds[kinds != ""]):
            which = kinds == kind
            lamp = self._at_rest(mesh) if hanging else mesh
            image = key[0] if kind == "indicator" else key  # (its light is not on the maps: the whole of it)
            uv = np.nan_to_num(mesh.uvs[:, self.source.uv_set(mesh)].astype(float))
            corners = _wrapped(uv, mesh.triangles[which]) if image in self.sheet.places else None
            if corners is None:
                kinds[which] = ""
                continue
            p, n, t, triangles = _split_corners(lamp.positions, lamp.normals, mesh.triangles[which], corners)
            p, n, t = p * TURN, n * TURN, self.sheet.uv(image, t)
            part = mesh.parts[mesh.triangles[which][:, 0]] if hanging else np.zeros(len(triangles), int)
            for number in np.unique(part):
                name, pick = self.parts.get(int(number), "body") if hanging else "body", triangles[part == number]
                section = name if name.startswith(nfs_aero.PREFIX) else "body" if kind == "head" else "taillight"
                if kind == "indicator":
                    right = p[pick].mean(1)[:, 0] > 0
                    _add(self.sections, section, lod, "indicator_right", p, n, t, pick[right])
                    _add(self.sections, section, lod, "indicator_left", p, n, t, pick[~right])
                else:
                    _add(self.sections, section, lod, LAMPS[kind], p, n, t, pick)
        return replace(mesh, triangles=mesh.triangles[kinds == ""])

    def _on_paint(self, mesh: nfs_car.Mesh) -> np.ndarray:
        """Which triangles of an overlay have the car's paint right under them. (A second layer of paint there has other normals: a square
        that shows in some lights only.)"""
        corners = mesh.positions[mesh.triangles].astype(float)
        points = np.concatenate(
            [corners.mean(1)[:, None], (corners + corners.mean(1)[:, None]) / 2], 1
        )  # four a triangle, inside it
        a, u, v = (
            self.solid_paint[:, 0],
            self.solid_paint[:, 1] - self.solid_paint[:, 0],
            self.solid_paint[:, 2] - self.solid_paint[:, 0],
        )
        normal = np.cross(u, v)
        area = np.maximum((normal**2).sum(1), 1e-18)
        found = np.zeros(points.shape[:2], bool)
        for index in np.ndindex(found.shape):
            away = points[index] - a
            depth = np.abs((away * normal).sum(1)) / np.sqrt(area)
            s, t = (np.cross(away, v) * normal).sum(1) / area, (np.cross(u, away) * normal).sum(1) / area
            found[index] = ((depth < UNDER_OVERLAY) & (s > -0.02) & (t > -0.02) & (s + t < 1.02)).any()
        return found.sum(1) >= 3

    def body(self) -> None:
        car = self.source.car
        for model, hanging in ((car.models[0], False), (car.models[1], True)):
            lods = car.lods(model)
            for lod in range(LODS):
                meshes = car.meshes(lods[min(BODY_LODS[lod], len(lods) - 1)])
                cut = [m.positions[m.triangles].mean(1) for m in meshes if "1Bit" in m.shader]
                self.cut_out = np.concatenate(cut) if cut else np.zeros((0, 3))
                solid = [m.positions[m.triangles] for m in meshes if "Paint" in m.shader and len(m.triangles)]
                self.solid_paint = np.concatenate(solid).astype(float) if solid else np.zeros((0, 3, 3))
                self.painted = [
                    (m.positions[m.triangles].mean(1), m) for m in meshes if "Paint" in m.shader and len(m.triangles)
                ]
                for mesh in meshes:
                    self.body_mesh(mesh, lod, hanging=hanging)
                    self._front_board(mesh, lod, hanging=hanging)
        for lamp, lods in sorted(self.beacons.items()):
            name = f"police_siren{lamp}"
            self.sections[name] = police._grouped_by_lod(name, lods, list(self.sections.values()))

    def wheel(self, corner: str) -> carbin.Section:
        """The left wheel of an axle, centred on its hub."""
        car = self.source.car
        source = next(w for w in car.wheels if w.name == corner)
        sections: dict[str, carbin.Section] = {}
        for model in source.models:
            lods = car.lods(model)
            for lod in range(LODS):
                for mesh in car.meshes(lods[min(WHEEL_LODS[lod], len(lods) - 1)]):
                    technique = self.technique(mesh)
                    if technique is None or _still(mesh):
                        continue
                    positions, normals, uv, triangles = self.uv(mesh, technique)
                    _add(sections, "wheel", lod, technique, positions * TURN, normals * TURN, uv, triangles)
        return sections["wheel"]


def _plate_triangles(mesh: nfs_car.Mesh) -> np.ndarray:
    """Which triangles are a licence plate: a small upright board across the front or the back. DSF's own goes there instead (one car
    has a European one, the others Hot Pursuit's county)."""
    out = np.zeros(len(mesh.triangles), bool)
    if not (mesh.shader.endswith("_Livery") and "Textured_NormalMapped" in mesh.shader):
        return out
    corners = mesh.positions[mesh.triangles]
    for end in (1, -1):
        there = (corners[..., 2] * end).min(1) > 1.3
        if there.any():
            size = np.ptp(corners[there].reshape(-1, 3), axis=0)
            # (twice as wide as high, or a European one: the Veyron's exhaust pipe is 23 by 17 cm)
            if 0.22 < size[0] < 0.6 and 0.07 < size[1] < min(0.2, size[0] / 1.7) and size[2] < 0.12:
                out |= there
    return out


def _still(mesh: nfs_car.Mesh) -> bool:
    """A brake caliper: on one side of the hub only."""
    p = mesh.positions
    return "1Bit_Alpha" in mesh.shader and abs(p[:, 1:].mean(0)).max() > 0.05


def _tyre(section: carbin.Section) -> tuple[float, float, float]:
    """(radius, width, how far its outer wall is from the hub) of a wheel's tyre."""
    pool = section.lod_vertices
    p = np.array(
        [pool[i].position for s in section.subsections if s.material == "tire" and s.lod == 1 for i in s.indices]
    )
    return float(np.hypot(p[:, 1], p[:, 2]).max()), float(np.ptp(p[:, 0])), float(abs(p[:, 0]).max())


def badge(game: Path, spec: Spec) -> Image.Image | None:
    """The maker's emblem off the car's own badges (Spec.badge)."""
    source = Source(Path(game), spec.car)
    for mesh in source.car.meshes(source.car.lods(source.car.models[0])[0]):
        if spec.badge and "Greyscale" in mesh.shader and (texture := source.colour_texture(mesh)) is not None:
            image = source.image(texture)
            w, h = image.size
            x0, y0, x1, y1 = spec.badge
            image = image.crop((round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h))).convert("RGB")
            pixels = np.asarray(image).astype(int)
            ground = pixels[0, 0]  # the flat colour around it
            alpha = (np.abs(pixels - ground).max(2) > 10).astype(np.uint8) * 255
            for row in alpha:  # nothing inside the outline is a hole
                lit = np.flatnonzero(row)
                if len(lit):
                    row[lit[0] : lit[-1] + 1] = 255
            return Image.merge("RGBA", (*image.split(), Image.fromarray(alpha)))
    return None


def _windscreen(sections) -> tuple[np.ndarray, np.ndarray]:
    """The corners of the windscreen's box."""
    points = []
    for section in sections:
        if section.name.lower() == "glassf":
            for sub in section.subsections:
                if sub.lod == 1 and len(corners := carbin.sub_tri_array(sub)):
                    points.append(carbin.pool_arrays(section.vertices_for(sub))[0][np.unique(corners)])
    if not points:
        raise ValueError("no windscreen")
    points = np.concatenate(points)
    return points.min(0), points.max(0)


def _own_dash_inside(sections: dict[str, carbin.Section]) -> None:
    """The dash's pieces that are not in the cabin's material (gauge faces, vents) from the body to the interior: drawn with the body they
    would stand in front of a Forza cockpit's gauges."""
    body, interior = sections["body"], sections["interior"]
    low, high = _windscreen(list(sections.values()))
    kept = []
    for sub in body.subsections:
        triangles = carbin.sub_tri_array(sub)
        if len(triangles):
            pool = body.vertices_for(sub)
            corners = carbin.pool_arrays(pool)[0][triangles]
            # behind the windscreen's slope (a line from its foot to its top edge) and before the seats
            slope = low[1] + (corners[..., 2] - low[2]) * (high[1] - low[1]) / (high[2] - low[2])
            inside = (corners[..., 1] < slope - DASH_CLEAR) & (np.abs(corners[..., 0]) < DASH_HALF)
            inside &= (corners[..., 2] > low[2]) & (corners[..., 2] < high[2]) & (corners[..., 1] > low[1] - DASH_DEPTH)
            inside = inside.all(1)
            if inside.any():
                first = interior.lod_vertices if sub.lod else interior.lod0_vertices
                used, local = np.unique(triangles[inside], return_inverse=True)
                indices = (local.reshape(-1) + len(first)).tolist()
                first.extend(pool[i] for i in used.tolist())
                interior.subsections.append(replace(sub, index_type=4, indices=indices))
                if inside.all():
                    continue
                sub = replace(sub, index_type=4, indices=triangles[~inside].reshape(-1).tolist())
        kept.append(sub)
    body.subsections[:] = kept


def _split(corners: np.ndarray, axis: int, bound: float) -> tuple[np.ndarray, np.ndarray]:
    """The triangles (n, 3, values) cut at `bound` of the value `axis`: (the parts under it, the parts over it)."""
    sides = []
    for sign in (-1, 1):
        distance = sign * (corners[..., axis] - bound)
        whole, crossing = (distance >= 0).all(1), (distance > 0).any(1) & (distance < 0).any(1)
        out = [corners[whole]]
        for polygon, far in zip(corners[crossing], distance[crossing], strict=True):
            kept = []
            for a, b, da, db in zip(polygon, np.roll(polygon, -1, 0), far, np.roll(far, -1), strict=True):
                if da >= 0:
                    kept.append(a)
                if da * db < 0:
                    kept.append(a + (b - a) * da / (da - db))
            out += [np.array([[kept[0], kept[i], kept[i + 1]]]) for i in range(1, len(kept) - 1)]
        sides.append(np.concatenate(out))
    return sides[0], sides[1]


def _of_mirror(corners: np.ndarray, mirror: np.ndarray) -> np.ndarray:
    """Which triangles are the inside mirror's: by it, in one piece with what is right at its glass (not the console over it)."""
    near = _near(corners.reshape(-1, 3), mirror, MIRROR_REACH).reshape(-1, 3).all(1)
    places = np.unique(corners.reshape(-1, 3).round(4), axis=0, return_inverse=True)[1].reshape(-1, 3)
    held = near & _near(corners.reshape(-1, 3), mirror, MIRROR_FRAME).reshape(-1, 3).any(1)
    while (more := near & ~held & np.isin(places, places[held]).any(1)).any():
        held |= more
    return held


def _roofless(
    section: carbin.Section, top: float, front: float, belt: float, rim: np.ndarray, mirror: np.ndarray
) -> carbin.Section:
    """The section without what is behind the windscreen's top edge (`front`): the lining and what else is over the headrests, and at the
    sides the roof's rails, pillars and window frames over the doors (`belt`). A panel that reaches behind it is cut there:
    the windscreen's own frame stays whole."""
    pool = section.lod0_vertices
    if not pool or section.name.lower().startswith(("seat", "steering")):
        return section
    if section.name.lower().startswith(("a_pillar", "glass")):  # (its windows are up, and the closed car's)
        return replace(section, subsections=[sub for sub in section.subsections if sub.lod != 0])
    top = min(top, belt + HEADREST)
    position, normal, uv0, uv1, _ = carbin.pool_arrays(pool)
    values = np.concatenate([position, normal, uv0, uv1, np.arange(len(position))[:, None]], 1).astype(float)
    vertices, kept = list(pool), []
    for sub in section.subsections:
        if sub.lod == 0 and len(triangles := carbin.sub_tri_array(sub)):
            corners = position[triangles]
            low, side = corners[..., 1].min(1), np.abs(corners[..., 0]).min(1) > RAIL_OUT
            lining = side | (sub.material == "headliner")
            roof = (corners[..., 2].max(1) > front) & ((low > top) | (lining & (low > belt + RAIL_OVER_DOOR)))
            # the windscreen's trim, which has another shape: this car's own is _frame; the mirror stays
            high = corners[..., 1] > belt + TRIM_OVER
            near = _near(corners.reshape(-1, 3), rim, TRIM_REACH).reshape(-1, 3)
            by_rim = near & high
            trim = by_rim.any(1) & ~_of_mirror(corners, mirror) & (corners[..., 2].max(1) <= front + TRIM_REACH)
            # and what it leaves standing at its foot: points up from the dash, of the triangles that held it
            places = np.unique(corners.reshape(-1, 3).round(4), axis=0, return_inverse=True)[1].reshape(-1, 3)
            rise = np.ptp(corners[..., 1], axis=1)
            sides = np.linalg.norm(corners - np.roll(corners, 1, 1), axis=2).max(1)
            across = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
            splinter = (across < SPLINTER * sides) & (
                corners[..., 1].max(1) > belt + POINT_UP
            )  # one from under the dash's edge
            point = near.any(1) & (rise > POINT_UP) & (splinter | (low > belt - POINT_UP))
            for _ in range(POINTS_OVER):
                trim |= np.isin(places, places[trim]).any(1) & point
            # what is left of the closed car's seal between door and pillar: from under the door line up to where the rest of it is gone
            corner = (
                near.any(1)
                & (np.abs(corners[..., 0]).min(1) > CORNER_OUT)
                & (corners[..., 2].max(1) <= front + TRIM_REACH)
            )
            corner &= (corners[..., 1].max(1) > belt + CORNER_UP) & (low < belt + CORNER_UP)
            trim |= corner & np.isin(places, places[trim]).any(1)
            triangles, roof = triangles[~trim], roof[~trim]
            stays, _ = _split(values[triangles[roof]], 2, front)
            flat, first = stays.reshape(-1, values.shape[1]), len(vertices)
            extra = [pool[int(v)].extra for v in flat[:, 10].round()]  # (its baked shade: a corner's)
            vertices += [
                carbin.Vertex(tuple(v[:3]), tuple(v[6:8]), tuple(v[8:10]), tuple(v[3:6]), e)
                for v, e in zip(flat.tolist(), extra, strict=True)
            ]
            indices = [*triangles[~roof].reshape(-1).tolist(), *range(first, len(vertices))]
            if not indices:
                continue
            sub = replace(sub, index_type=4, indices=indices)
        kept.append(sub)
    return replace(section, subsections=kept, lod0_vertices=vertices)


def _glass_edges(sections) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """The edges of the windscreen: (end, end, the way out of the glass) of each."""
    triangles = np.concatenate(
        [
            carbin.pool_arrays(s.vertices_for(sub))[0][carbin.sub_tri_array(sub)]
            for s in sections
            if s.name.lower() == "glassf"
            for sub in s.subsections
            if sub.lod == 1 and len(sub.indices)
        ]
    )
    edges: dict = {}
    for t in triangles:
        for i in range(3):
            a, b, c = t[i], t[(i + 1) % 3], t[(i + 2) % 3]
            key = frozenset(tuple(np.round(p * 1000).astype(int)) for p in (a, b))
            edges.setdefault(key, []).append((a, b, c))
    out = []
    for (a, b, c), *more in edges.values():
        length = np.linalg.norm(b - a)
        if not more and length > 1e-6:
            along = (b - a) / length
            away = (a - c) - along * ((a - c) @ along)
            out.append((a, b, away / max(np.linalg.norm(away), 1e-9)))
    return out


def _outline(sections, foot: float) -> list[tuple[np.ndarray, np.ndarray]]:
    """The edge of the windscreen from one side of its foot over the top to the other: (place, the way out of the glass) of each corner."""
    edges = [(a, b, away) for a, b, away in _glass_edges(sections) if max(a[1], b[1]) > foot]
    places, ways, beside = {}, defaultdict(lambda: np.zeros(3)), defaultdict(set)
    for a, b, away in edges:
        ka, kb = (tuple(np.round(p, 3)) for p in (a, b))
        places[ka], places[kb] = a, b
        ways[ka] += away
        ways[kb] += away
        beside[ka].add(kb)
        beside[kb].add(ka)
    if not places:
        return []
    ends = [k for k, near in beside.items() if len(near) == 1]
    at = min(ends or places, key=lambda k: k[0])
    line, seen = [], set()
    while at is not None:
        seen.add(at)
        line.append((places[at], ways[at] / max(np.linalg.norm(ways[at]), 1e-9)))
        at = min(
            (k for k in beside[at] if k not in seen), key=lambda k: np.linalg.norm(np.subtract(k, at)), default=None
        )
    return line


def _frame(sections: dict[str, carbin.Section]) -> np.ndarray:
    """The inside of the windscreen's frame of an open car, dark: a moulding along the edge of the glass, out to the car's own frame. (The
    trim of the closed car the cockpit is from has another shape, and the sky showed between the two.)"""
    low, high = _windscreen(list(sections.values()))
    line = _outline(sections.values(), low[1] + FOOT)
    solid = np.concatenate(
        [
            carbin.pool_arrays(s.vertices_for(sub))[0][np.unique(carbin.sub_tri_array(sub))]
            for s in sections.values()
            for sub in s.subsections
            if sub.lod == 1
            and len(sub.indices)
            and not s.name.lower().startswith(("glass", "seat", "mirror", "steering"))
            and not sub.material.startswith(("window", "glass"))
        ]
    )
    inside = np.array([0.0, low[1], high[2] + 0.6])
    widths, inwards, lips = [], [], []
    for p, away in line:
        offset = solid - p
        along = offset @ away
        beside = np.linalg.norm(offset - along[:, None] * away, axis=1)
        widths.append(along[(along > 0) & (along < FRAME_REACH) & (beside < 0.04)].max(initial=0.03))
        back = np.flatnonzero((along > 0) & (along < LIP_REACH) & (beside < 0.06) & (abs(away[0]) < 0.7))
        lips.append(
            solid[back[along[back].argmax()]] - p if len(back) else None
        )  # the header's rear edge, over the seats
        inward = (inside - p) - away * ((inside - p) @ away)
        inwards.append(inward / max(np.linalg.norm(inward), 1e-9))
    widths = np.array(widths)
    for _ in range(3):  # (one far corner of the body makes no bump)
        widths = np.convolve(np.pad(widths, 1, mode="edge"), np.ones(3) / 3, "valid")
    header = [i for i, (_, away) in enumerate(line) if abs(away[0]) < 0.7]
    known = [i for i in header if lips[i] is not None]
    for i in header if known else ():
        lips[i] = lips[min(known, key=lambda k: abs(k - i))]
    rings = []
    for (p, away), width, inward, lip in zip(line, FRAME_SHARE * widths, inwards, lips, strict=True):
        profile = ((-0.03, 0.006), (-0.032, 0.03), (0.4 * width, 0.05), (width, 0.02))
        ring = [p + out * away + depth * inward for out, depth in profile]
        rings.append([*ring, ring[-1] if lip is None else p + lip + [0, -0.006, 0]])
    quads = []
    for one, two in itertools.pairwise(rings):
        for k in range(4):
            quads += [(one[k], one[k + 1], two[k + 1]), (one[k], two[k + 1], two[k])]
    front = np.array(quads).reshape(-1, 3, 3)
    front = front[np.linalg.norm(np.cross(front[:, 1] - front[:, 0], front[:, 2] - front[:, 0]), axis=1) > 1e-8]
    return np.concatenate([front, front[:, ::-1]])


def _back_sides(sections: dict[str, carbin.Section], uv: tuple[float, float]) -> None:
    """Hot Pursuit draws the dash from both sides, DSF from the front only: seen through the windscreen it had a gap over the seats."""
    low, high = _windscreen(list(sections.values()))
    interior = sections["interior"]
    for sub in list(interior.subsections):
        triangles = carbin.sub_tri_array(sub)
        if sub.material != "interior" or sub.lod > 2 or not len(triangles):
            continue
        corners = carbin.pool_arrays(interior.vertices_for(sub))[0][triangles]
        middle = corners.mean(1)
        slope = low[1] + (middle[:, 2] - low[2]) * (high[1] - low[1]) / (high[2] - low[2])
        shown = (middle[:, 2] < high[2]) & (middle[:, 2] > low[2] - 0.3)
        shown &= (middle[:, 1] < slope) & (middle[:, 1] > low[1] - DASH_DEPTH)
        if shown.any():
            _panel(interior, sub.lod, corners[shown][:, ::-1], uv, BACK_DEPTH)


def _dark_frame(sections: dict[str, carbin.Section], uv: tuple[float, float]) -> None:
    """The bright moulding round the windscreen in the flat colour at `uv`."""
    line = _outline(sections.values(), _windscreen(list(sections.values()))[0][1])
    rim = np.concatenate([a + (b - a) * np.linspace(0, 1, 12)[:, None] for (a, _), (b, _) in itertools.pairwise(line)])
    body = sections["body"]
    for sub in list(body.subsections):
        triangles = carbin.sub_tri_array(sub)
        if sub.material != "chrome" or not len(triangles):
            continue
        corners = carbin.pool_arrays(body.vertices_for(sub))[0][triangles]
        frame = _near(corners.reshape(-1, 3), rim, TRIM_REACH).reshape(-1, 3).all(1)
        if frame.any():
            _panel(body, sub.lod, corners[frame], uv)
            body.subsections.remove(sub)
            if not frame.all():
                body.subsections.append(replace(sub, index_type=4, indices=triangles[~frame].reshape(-1).tolist()))


def _dials_inside(dials: list, cabin: dict[str, carbin.Section]) -> None:
    """The instruments by the steering wheel into the cockpit, for a car that keeps Hot Pursuit's own: they are lit parts among the bodywork's, which
    has one flat colour from the seat."""
    points = carbin.pool_arrays(cabin["steering_wheel"].lod0_vertices)[0]
    wheel = (points.min(0) + points.max(0)) / 2
    for positions, normals, uv, triangles in dials:
        near = (np.linalg.norm(positions[triangles] - wheel, axis=2) < DIAL_REACH).all(1)
        _add(cabin, "interior", 0, "interior", positions + DIAL_LIFT * normals, normals, uv, triangles[near])


def _frame_lining(sections: dict[str, carbin.Section]) -> None:
    """An open car's own lining of the windscreen's frame, from the interior to the body. The cockpit entry takes the whole interior from the
    closed car's cockpit, whose trim there _roofless cuts away: from the seat there was sky between the pillar and its outer strips."""
    body, interior = sections["body"], sections["interior"]
    line = _outline(sections.values(), _windscreen(list(sections.values()))[0][1] + FOOT)
    if not line:
        return
    rim = np.concatenate([a + (b - a) * np.linspace(0, 1, 12)[:, None] for (a, _), (b, _) in itertools.pairwise(line)])
    belt, kept = _windscreen(list(sections.values()))[0][1], []
    for sub in interior.subsections:
        triangles = carbin.sub_tri_array(sub)
        if len(triangles):
            pool = interior.vertices_for(sub)
            position = carbin.pool_arrays(pool)[0]
            corners = position[triangles]
            near = _near(corners.reshape(-1, 3), rim, TRIM_REACH).reshape(-1, 3)
            lining = (near & (corners[..., 1] > belt + TRIM_OVER)).any(1) & (corners[..., 1].min(1) > belt)
            piece = _pieces(position, triangles)  # the inside mirror hangs alone in the middle: the cockpit has its own
            wide = np.zeros(int(piece.max()) + 1)
            np.maximum.at(wide, piece, np.abs(corners[..., 0]).max(1))
            lining &= wide[piece] > MIRROR_HALF
            if lining.any():
                first = body.lod_vertices if sub.lod else body.lod0_vertices
                used, local = np.unique(triangles[lining], return_inverse=True)
                indices = (local.reshape(-1) + len(first)).tolist()
                first.extend(pool[k] for k in used.tolist())
                body.subsections.append(replace(sub, index_type=4, indices=indices))
                if lining.all():
                    continue
                sub = replace(sub, index_type=4, indices=triangles[~lining].reshape(-1).tolist())
        kept.append(sub)
    interior.subsections[:] = kept


def _panel(section: carbin.Section, lod: int, corners: np.ndarray, uv: tuple[float, float], depth: float = 0.0) -> None:
    """Adds flat triangles to a section, `depth` behind where they are."""
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-9)[:, None]
    flat = (corners - depth * normal[:, None]).reshape(-1, 3).tolist()
    pool = section.lod_vertices if lod else section.lod0_vertices
    first, extra = len(pool), pool[0].extra if len(pool) else b""
    pool.extend(
        carbin.Vertex(tuple(v), uv, uv, tuple(n), extra)
        for v, n in zip(flat, normal.repeat(3, 0).tolist(), strict=True)
    )
    like = next(sub for sub in section.subsections if sub.lod == lod)
    indices = list(range(first, len(pool)))
    section.subsections.append(replace(like, index_type=4, indices=indices, material="dsf_trim_gloss"))


def cabin_shift(source: Path, name: str, body: list) -> np.ndarray:
    """How far the Forza car `name`'s cabin moves to stand under this car's windscreen (Forza's axes)."""
    from dsfforza.convert.forza2dsf.car import load_car

    (low, high), theirs = _windscreen(body), _windscreen(load_car(source, name).body)
    return ((low + high) / 2 - (theirs[0] + theirs[1]) / 2) * (0.0, 1.0, 1.0)


def cabin(source: Path, folder: Path, name: str, body: list, *, open_top: bool) -> list:
    """The cockpit of the Forza car `name` in `source`, under this car's windscreen. Its textures go into `folder`, the converted car's."""
    from dsfforza.convert.cockpit.geometry import load_cockpit
    from dsfforza.convert.cockpit.visibility import transform_section_lod0

    sections = load_cockpit(source, name)
    if not sections:
        raise ValueError(f"{name}: no cockpit")
    low, high = _windscreen(body)
    move = np.eye(4)
    move[:3, 3] = cabin_shift(source, name, body)
    for path in source.iterdir():
        if path.name.lower() in COCKPIT_FILES:
            shutil.copyfile(path, folder / path.name.lower())
    # the body has its own: the other car's mirrors stood beside them, or half in them, seen from the seat, and its bonnet took this one's place
    sections = [transform_section_lod0(s, move) for s in sections if s.name.lower() not in NOT_BORROWED]
    if not open_top:
        return sections
    line = _outline(body, low[1] + FOOT)
    rim = np.concatenate([a + (b - a) * np.linspace(0, 1, 12)[:, None] for (a, _), (b, _) in itertools.pairwise(line)])
    mirror = [np.full((1, 3), 1e3)]
    for section in sections:
        for sub in section.subsections:
            if sub.lod == 0 and sub.material.startswith("mirrorMiddle") and len(sub.indices):
                mirror.append(carbin.pool_arrays(section.lod0_vertices)[0][np.unique(carbin.sub_tri_array(sub))])
    mirror = np.concatenate(mirror)
    sections = [_roofless(s, high[1] - ROOF_DEPTH, high[2] + HEADER, low[1], rim, mirror) for s in sections]
    # _roofless leaves the closed car's windows out; this car's own in their place (windscreen, quarter windows), or none is seen from the seat
    own = [
        replace(s, subsections=[sub for sub in s.subsections if sub.lod == 0], lod_vertices=[])
        for s in body
        if s.name.lower().startswith("glass")
    ]
    names = {s.name.lower() for s in own}
    return [*(s for s in sections if s.name.lower() not in names), *own]


def _near(points: np.ndarray, others: np.ndarray, reach: float) -> np.ndarray:
    if not len(points):
        return np.zeros(0, bool)
    return np.concatenate(
        [
            np.linalg.norm(c[:, None] - others[None], axis=2).min(1) < reach
            for c in np.array_split(points, len(points) // 4000 + 1)
        ]
    )


def read_car(
    game: Path,
    folder: Path,
    spec: Spec,
    *,
    police: bool = False,
    cabin_from: Path | None = None,
    wheel_from: Path | None = None,
    colours: list | None = None,
) -> tuple[ForzaCar, CarDims, Sheet]:
    source, sheet = Source(Path(game), spec.car), Sheet()
    build = Builder(
        source,
        sheet,
        police=police,
        light_bar=spec.light_bar,
        built_in_lights=spec.built_in_lights,
        stripes=spec.stripes,
        stripe_paints=spec.stripe_paints,
        bare_front=plates.has_no_front_plate(spec.media),
        second=frozenset() if police or spec.second is None else spec.second,
    )
    bumper = nfs_bumper.Bumper(cabin_from, spec.cabin) if spec.forza_bumper and cabin_from is not None else None
    if bumper is not None:
        bumper.plan(sheet)
    if wheel_from is not None:
        sheet.want(nfs_wheel.EMBLEM, badge(game, spec))
    build.plan()
    build.body()
    if bumper is not None:
        shift = cabin_shift(cabin_from, spec.cabin, list(build.sections.values()))
        bumper.replace(build.sections, shift, sheet, PAINT, _add)
    dark = tuple(sheet.solid(DARK, 1)[0])
    if spec.dark_frame:
        _dark_frame(build.sections, tuple(sheet.solid(GLOSS_BLACK, 1)[0]))
    _back_sides(build.sections, dark)
    front, rear = build.wheel("FrontLeft"), build.wheel("RearLeft")
    sheet.finish()
    missing = {"body", "interior"} - build.sections.keys()
    if missing:
        raise ValueError(f"{spec.media}: no {sorted(missing)}")
    place = {w.name: w.position for w in source.car.wheels}
    (radius, width, outer), (rear_radius, rear_width, rear_outer) = _tyre(front), _tyre(rear)
    colours = colours or [
        paint.ForzaColour(i, rgb, metallic=True, colour_class="") for i, rgb in enumerate(spec.colours)
    ]
    if cabin_from is None:
        _dials_inside(build.dials, build.cabin)
    if wheel_from is not None:
        build.cabin["steering_wheel"] = nfs_wheel.build(
            wheel_from, spec.wheel, build.cabin["steering_wheel"], sheet, _add
        )
        sheet.finish()
    cockpit = list(build.cabin.values())
    if cabin_from is not None:
        _own_dash_inside(build.sections)
        cockpit = cabin(cabin_from, folder, spec.cabin, list(build.sections.values()), open_top=spec.open_top)
    frame = _frame(build.sections) if spec.open_top and cabin_from is not None else np.zeros((0, 3, 3))
    if len(frame):
        _frame_lining(build.sections)
    for lod in sorted({sub.lod for sub in build.sections["body"].subsections if sub.lod <= 2 and len(frame)}):
        _panel(build.sections["body"], lod, frame, dark)
    scene = SceneInputs(cockpit, {}, colours)
    scene.plate_locators = tuple(build.plates)
    scene.dash_folder = cabin_from
    scene.bare_front = not any("BumperF" in p.bone for p in build.plates)
    if build.spoiler is not None:
        scene.panel_groups = partial(nfs_aero.groups, build.spoiler)
    scene.rear_wheel = [rear]
    scene.tyres = {"front": (2 * radius, width), "rear": (2 * rear_radius, rear_width)}
    body = list(build.sections.values())
    car = ForzaCar(spec.media, folder, [*body, front], body, [front], scene=scene)
    z_front, z_rear = place["FrontLeft"][2], place["RearLeft"][2]
    dims = CarDims(
        z_front - z_rear,
        -(z_front + z_rear) / 2,
        2 * (abs(place["FrontLeft"][0]) + outer),
        radius,
        width,
        "Hot Pursuit's graphics spec",
        radius - place["FrontLeft"][1],
        2 * (abs(place["RearLeft"][0]) + rear_outer),
        tyre_centre([front]),
        None,
        width,
        rear_width,
    )
    if not math.isfinite(dims.wheelbase) or not 1.8 < dims.wheelbase < 3.6:
        raise ValueError(f"{spec.media}: wheelbase {dims.wheelbase}")
    return car, dims, sheet

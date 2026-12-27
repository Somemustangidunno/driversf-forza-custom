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
import math
import shutil
from collections import defaultdict
from dataclasses import dataclass, field, replace
from functools import lru_cache, partial
from pathlib import Path

import numpy as np
from PIL import Image

from dsfforza.convert import nfs_aero, paint, police, police_agency
from dsfforza.convert.forza2dsf.car import CarDims, ForzaCar, PlateLocator, SceneInputs, tyre_centre
from dsfforza.formats import carbin, nfs_animation, nfs_car
from dsfforza.formats import dds as dds_fmt

SIZE = 2048  # the sheet every family (body, lights, wheel) is read from
SOLID_ROWS = 256  # its last rows: one cell a flat colour
CELL = 32
TURN = np.array([-1.0, 1.0, -1.0])
LODS = 6  # Forza's: 0 the driven car's, 1 to 5
LAMP_LIT = 40  # of 255: a lamp map's texel that is one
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
HEADREST = 0.26
RAIL_OVER_DOOR, RAIL_OUT = 0.1, 0.45  # m: over the windscreen's foot, from the middle (the head rests are nearer)
ROOF_DEPTH = 0.06  # m: a roof lining hangs no lower than this under the windscreen's top
COCKPIT_FILES = ("nodamage_lod0.xds", "interior_lod0.xds", "lights_lod0.xds", "carattribs.xml")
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
    colours: tuple[tuple[int, int, int], ...] = ()
    badge: tuple[float, float, float, float] | None = (
        None  # where the maker's emblem is on the texture of the car's badges (a maker DSF lacks)
    )
    cabin: str = ""  # the Forza car with the same dash and seats: its cockpit is this car's too
    rear_drive: bool = False  # where `base` drives all four wheels
    open_top: bool = False  # where `cabin` has a roof: its lining is left out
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
        """The material's own colour: the last (r, g, b, 1) of its constants, in linear light. Up to four floats of leftovers follow it."""
        r = self.car.resources.get(material)
        if r is None:
            return None
        end = min((at for _, at in r.imports[1:]), default=len(r.blocks[0])) // 4 * 4
        values = np.frombuffer(r.blocks[0][:end], "<f4")
        for at in range(len(values) - 4, max(len(values) - 9, -1), -1):
            rgb, one = values[at : at + 3], values[at + 3]
            if one == 1 and ((rgb >= 0) & (rgb <= 1)).all() and (rgb > 1e-6).any():
                return tuple(round(paint.linear_to_srgb(float(c)) * 255) for c in rgb)
        return None

    def weave(self, mesh: nfs_car.Mesh) -> tuple[int, int, int] | None:
        """The colour of a "livery" that is a surface: one of the shared textures with no hole in it, the carbon fibre's."""
        first = next(iter(self.textures(mesh.material)), None) if mesh.shader.endswith("_Livery") else None
        if first not in self.shared or (image := self.image(first)) is None:
            return None
        rgba = np.asarray(image).reshape(-1, 4)
        return tuple(int(c) for c in rgba[:, :3].mean(0)) if rgba[:, 3].min() == 255 else None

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

    @lru_cache(maxsize=1)  # noqa: B019 (one car, read once)
    def lamp_map(self) -> np.ndarray | None:
        """The car's lamp map: of the textures its painted and glass meshes share, the one that is dark but for a few lit spots."""
        votes: dict[int, int] = defaultdict(int)
        for model in self.car.models:
            for mesh in self.car.meshes(self.car.lods(model)[0]):
                if "Glass_Emissive" in mesh.shader or "LightmappedLights" in mesh.shader:
                    for t in self.textures(mesh.material):
                        votes[t] += 1
        best = None
        for t, count in votes.items():
            image = self.image(t)
            if image is None or t in self.shared:
                continue
            rgb = np.asarray(image)[..., :3]
            lit = (rgb.max(2) >= LAMP_LIT).mean()
            if 0.0005 < lit < 0.2 and rgb.mean() < 20 and (best is None or count > best[0]):
                best = (count, rgb)
        return best[1] if best else None


def _wrapped(uv: np.ndarray, triangles: np.ndarray) -> np.ndarray | None:
    """The corners' UVs in the image's 0 to 1, moved by whole images a triangle: (m, 3, 2). A corner may hang over the edge (the sheet takes
    the edge's texel); None when more than a tenth of the triangles need the image repeated."""
    if not len(triangles):
        return None
    corners = uv[triangles]
    corners = corners - np.floor(corners.mean(1))[:, None]
    over = (corners.min((1, 2)) < -OVERHANG) | (corners.max((1, 2)) > 1 + OVERHANG)
    return corners if over.mean() <= 0.1 else None


def lamp_kinds(lamps: np.ndarray, uv: np.ndarray, triangles: np.ndarray, front: np.ndarray) -> np.ndarray:
    """What each triangle is on the lamp map: "" unlit, else indicator, tail, head or reverse. The brightest texel under it decides."""
    h, w = lamps.shape[:2]
    out = np.full(len(triangles), "", dtype="U10")
    corners = np.nan_to_num(uv[triangles])
    steps = [(a / 6, b / 6) for a in range(7) for b in range(7 - a)]
    lit = np.zeros((len(triangles), 3), dtype=int)
    for a, b in steps:
        at = corners[:, 0] * (1 - a - b) + corners[:, 1] * a + corners[:, 2] * b
        texel = lamps[(at[:, 1] % 1 * h).astype(int) % h, (at[:, 0] % 1 * w).astype(int) % w].astype(int)
        lit = np.maximum(lit, texel)
    red, green, _ = lit.T
    on = lit.max(1) >= LAMP_LIT
    out[on & (green > red)] = "head"
    out[on & (green > red) & ~front] = "reverse"
    out[on & (red >= green)] = "tail"
    out[on & (red >= green) & (green > 0.3 * red)] = "indicator"
    return out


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
    ) -> None:
        self.light_bar = light_bar  # Spec.light_bar
        self.built_in_lights = built_in_lights and police
        self.stripes = stripes and not police
        self.beacons = defaultdict(
            lambda: defaultdict(lambda: defaultdict(list))
        )  # {siren lamp: {lod: {lens colour: triangles}}}
        self.source, self.sheet, self.police = source, sheet, police  # police: its own red and blue lights stay
        self.lamps = source.lamp_map()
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
        self.sections: dict[str, carbin.Section] = {}
        self.cabin: dict[str, carbin.Section] = {}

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
                    if _wrapped(np.nan_to_num(mesh.uvs[:, 0]), mesh.triangles) is not None:
                        self.sheet.want(texture, self.source.image(texture))
        if self.stripes:
            for model in car.models:
                for mesh in car.meshes(car.lods(model)[0]):
                    if (stripe := self.source.stripe(mesh)) is not None:
                        self.sheet.want(stripe, self.source.image(stripe))
        self.sheet.want(PAINT, Image.new("RGBA", (256, 256), (255, 255, 255, 0)))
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
        uv = np.nan_to_num(mesh.uvs[:, 0].astype(float))
        if (
            technique == "body_fh4"
        ):  # spread over a plain patch: paint on one texel would count as a flat trim (forza_materials' swatch)
            low, high = np.percentile(uv, (0, 100), axis=0)
            return (
                mesh.positions,
                mesh.normals,
                self.sheet.uv(PAINT, (uv - low) / np.maximum(high - low, 1e-6)),
                mesh.triangles,
            )
        if technique not in ("body_fh4", "window") and texture in self.sheet.places:
            corners = _wrapped(uv, mesh.triangles)
            if corners is not None:
                p, n, t, tri = _split_corners(mesh.positions, mesh.normals, mesh.triangles, corners)
                return p, n, self.sheet.uv(texture, t), tri
        rgb = self.source.constant(mesh.material)
        if texture is not None:
            rgb = tuple(np.asarray(self.source.image(texture))[..., :3].reshape(-1, 3).mean(0).astype(int))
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
            _add(self.sections, name, lod, "badge", positions * TURN, normals * TURN, uv, index)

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

    def _lamps_of(self, mesh: nfs_car.Mesh) -> np.ndarray:
        """Which lamp each triangle is ("" for none; lamp_kinds)."""
        kinds = np.full(len(mesh.triangles), "", dtype="U10")
        lit = "missive" in mesh.shader or "Rearlights" in mesh.shader
        if self.lamps is not None and lit and "Paint" not in mesh.shader:
            middle = mesh.positions[mesh.triangles].mean(1)
            lamp_uv = mesh.uvs[:, min(1, mesh.uvs.shape[1] - 1)]
            outside = np.abs(middle[:, 2]) > 0.9  # not the dash's own lit dials
            kinds = np.where(outside, lamp_kinds(self.lamps, lamp_uv, mesh.triangles, middle[:, 2] > 0), "")
        return np.where(kinds == "", "tail", kinds) if "Rearlights" in mesh.shader else kinds

    def body_mesh(self, mesh: nfs_car.Mesh, lod: int, *, hanging: bool, technique: str | None = None) -> None:
        if self.built_in_lights and "LocalEmissive" in mesh.shader:
            mesh = self._without_beacons(mesh, lod)
        if technique is None:
            technique = self.technique(mesh)
            if technique == "badge" and "Greyscale" in mesh.shader:
                # the paint with the overlay's shading: a handle's recess or a fuel flap is a hole in the body without it
                self.body_mesh(mesh, lod, hanging=hanging, technique="body_fh4")
                mesh = replace(mesh, positions=mesh.positions + OVERLAY_LIFT * mesh.normals)
        if technique is None:
            return
        mesh = self._without_replaced(self._at_rest(mesh) if hanging else mesh, lod)
        if not len(mesh.triangles):
            return
        if self.stripes and technique == "body_fh4" and (stripe := self.source.stripe(mesh)) is not None:
            self._stripe(mesh, lod, stripe, hanging=hanging)
        positions, normals, uv, triangles = self.uv(mesh, technique)
        source_triangles = mesh.triangles
        kinds = self._lamps_of(mesh)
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
            for kind in np.unique(kinds[part == number]):
                pick = triangles[(part == number) & (kinds == kind)]
                if kind == "indicator":
                    side = out_p[pick].mean(1)[:, 0] > 0
                    _add(self.sections, "taillight", lod, "indicator_right", out_p, out_n, uv, pick[side])
                    _add(self.sections, "taillight", lod, "indicator_left", out_p, out_n, uv, pick[~side])
                    continue
                section = (
                    name if not kind or name.startswith(nfs_aero.PREFIX) else "body" if kind == "head" else "taillight"
                )
                if technique == "mirror" and not kind:
                    left = out_p[pick].mean(1)[:, 0] < 0
                    _add(self.sections, section, lod, "mirrorLeft", out_p, out_n, uv, pick[left])
                    _add(self.sections, section, lod, "mirrorRight", out_p, out_n, uv, pick[~left])
                    continue
                _add(self.sections, section, lod, LAMPS.get(kind, technique), out_p, out_n, uv, pick)
                if lod == 0 and section in ("interior", "steering_wheel"):
                    _add(self.cabin, section, 0, "interior", out_p, out_n, uv, pick)

    def body(self) -> None:
        car = self.source.car
        for model, hanging in ((car.models[0], False), (car.models[1], True)):
            lods = car.lods(model)
            for lod in range(LODS):
                for mesh in car.meshes(lods[min(BODY_LODS[lod], len(lods) - 1)]):
                    self.body_mesh(mesh, lod, hanging=hanging)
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
            if 0.22 < size[0] < 0.6 and 0.07 < size[1] < 0.2 and size[2] < 0.12:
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


def _roofless(section: carbin.Section, top: float, front: float, belt: float) -> carbin.Section:
    """The section without what is behind the windscreen's top edge (`front`): the lining and what else is over the headrests, and at the
    sides the roof's rails, pillars and window frames over the doors (`belt`). A panel that reaches behind it is cut there:
    the windscreen's own frame stays whole."""
    pool = section.lod0_vertices
    if not pool or section.name.lower().startswith("seat"):
        return section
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
    sections = [transform_section_lod0(section, move) for section in sections]
    return [_roofless(s, high[1] - ROOF_DEPTH, high[2] + HEADER, low[1]) for s in sections] if open_top else sections


def read_car(
    game: Path, folder: Path, spec: Spec, *, police: bool = False, cabin_from: Path | None = None
) -> tuple[ForzaCar, CarDims, Sheet]:
    source, sheet = Source(Path(game), spec.car), Sheet()
    build = Builder(
        source,
        sheet,
        police=police,
        light_bar=spec.light_bar,
        built_in_lights=spec.built_in_lights,
        stripes=spec.stripes,
    )
    build.plan()
    build.body()
    front, rear = build.wheel("FrontLeft"), build.wheel("RearLeft")
    sheet.finish()
    missing = {"body", "interior"} - build.sections.keys()
    if missing:
        raise ValueError(f"{spec.media}: no {sorted(missing)}")
    place = {w.name: w.position for w in source.car.wheels}
    (radius, width, outer), (rear_radius, rear_width, rear_outer) = _tyre(front), _tyre(rear)
    colours = [paint.ForzaColour(i, rgb, True, "") for i, rgb in enumerate(spec.colours)]
    cockpit = list(build.cabin.values())
    if cabin_from is not None:
        _own_dash_inside(build.sections)
        cockpit = cabin(cabin_from, folder, spec.cabin, list(build.sections.values()), open_top=spec.open_top)
    scene = SceneInputs(cockpit, {}, colours)
    scene.plate_locators = tuple(build.plates)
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

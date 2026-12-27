"""The lamps of a Hot Pursuit (2010) car: what shines, how brightly, and the textures that say so (research/nfs-hp.md).

Hot Pursuit lights a lamp by a lamp map whose channels are lamps: green the running lights, red the brakes (a tail lamp that is both is yellow),
blue the reversing light. A clear cover has one laid by UV set 0: a soft spot over the bulb, which is thrown here on the lamp body behind it. The
`Rearlights` material has its own, with every diode in it. DSF's lamps glow by their texel's alpha, so the light goes there."""

from __future__ import annotations

import numpy as np
from PIL import Image

from dsfforza.formats import nfs_car

LAMPS_FROM = 1.3  # m from the middle: no lamp of the 22 cars is nearer, only the lit dials
LIT = 20  # of 255: a map darker than this at an end of the car lights nothing there
# DSF draws a head lamp with 2 to 10 times the light of Hot Pursuit's: what is round the bulb would be as white as the bulb
FOCUS = 1.8
LEAST = 0.0015  # the mean light (linear, of the brightest) a triangle needs to be a lamp's
GRID, WIDTH, HEIGHT = (
    0.004,
    1.2,
    1.6,
)  # m: the light behind the covers, seen along the car: its step, half its width, its height
REAR_MAP, REAR_COLOUR, REAR_RELIEF = 1, 4, 0  # the textures of a `Rearlights` material
REAR_SIZE = 256


def _linear(value: np.ndarray) -> np.ndarray:
    return np.where(value <= 0.04045, value / 12.92, ((value + 0.055) / 1.055) ** 2.4)


def spread(extent: np.ndarray, most: int = 48):
    """For triangles by their size in steps: (which of them, the weights (n, 3) of points a step apart all over them)."""
    steps = np.clip(np.ceil(extent).astype(int), 2, most)
    for n in np.unique(steps):
        a, b = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
        a, b = a[a + b <= n] / n, b[a + b <= n] / n
        yield np.flatnonzero(steps == n), np.stack([1 - a - b, a, b], 1)


def _edge(corners: np.ndarray) -> np.ndarray:
    return np.linalg.norm(corners - np.roll(corners, 1, 1), axis=2).max(1)


def _texels(image: np.ndarray, uv: np.ndarray) -> np.ndarray:
    h, w = image.shape[:2]
    at = uv % 1
    return image[(at[..., 1] * h).astype(int) % h, (at[..., 0] * w).astype(int) % w]


def split_map(lit: np.ndarray, z: np.ndarray) -> dict[str, np.ndarray]:
    """What each place of a lamp map gives each lamp, 0 to 1 (linear, 1: the map's brightest at that end), by where on the car it is."""
    out = {}
    front, rear = z > LAMPS_FROM, z < -LAMPS_FROM
    red_green = lit[..., :2].max(-1)
    for name, end, value in (
        ("head", front, lit[..., 1]),
        ("tail", rear, np.where(lit[..., 2] > red_green, 0, red_green)),
        ("reverse", rear, np.where(lit[..., 2] > red_green, lit[..., 2], 0)),
    ):
        value = np.where(end, value, 0)
        peak = value.max(initial=0)
        shine = _linear(value / 255) / _linear(np.float64(peak / 255)) if peak >= LIT else np.zeros(value.shape)
        out[name] = shine**FOCUS if name == "head" else shine
    return out


class Lamps:
    """The lamps of a car (`source`: nfs_hp.Source). `skip`: the meshes that are none (a grille, a police car's own lights)."""

    def __init__(self, source, meshes: list[nfs_car.Mesh], skip) -> None:
        self.source, self.skip = source, skip
        shape = (round(HEIGHT / GRID), round(2 * WIDTH / GRID))
        self.light = {name: np.zeros(shape, np.float32) for name in ("head", "tail", "reverse")}
        for mesh in meshes:
            if "Glass_Emissive" in mesh.shader and len(mesh.triangles):
                self._through(mesh)
        for light in self.light.values():  # (no holes between the points)
            for axis in (0, 1):
                light[...] = np.maximum(light, np.maximum(np.roll(light, 1, axis), np.roll(light, -1, axis)))
        self.images: dict = {}
        for mesh in meshes:
            self._bake(mesh)
        self.images = {key: Image.fromarray(image, "RGBA") for key, image in self.images.items() if image[..., 3].any()}

    def _map(self, mesh: nfs_car.Mesh) -> np.ndarray | None:
        """A cover's lamp map: the one texture of the car's own in its material."""
        own = [t for t in self.source.textures(mesh.material) if t not in self.source.shared and self.source.image(t)]
        return np.asarray(self.source.image(own[-1]))[..., :3] if own else None

    def _through(self, mesh: nfs_car.Mesh) -> None:
        lamps = self._map(mesh)
        if lamps is None:
            return
        corners = mesh.positions[mesh.triangles].astype(float)
        uv = np.nan_to_num(mesh.uvs[:, 0].astype(float))[mesh.triangles]
        places, lit = [], []
        for which, weights in spread(_edge(corners) / GRID):
            places.append(np.einsum("sc,tcx->tsx", weights, corners[which]).reshape(-1, 3))
            lit.append(_texels(lamps, np.einsum("sc,tcx->tsx", weights, uv[which])).reshape(-1, 3))
        places, lit = np.concatenate(places), np.concatenate(lit)
        for name, value in split_map(lit, places[:, 2]).items():
            for side in (1, -1):  # (the covers of its two sides are not lit alike)
                row, column = self._cell(places * (side, 1, 1))
                np.maximum.at(self.light[name], (row, column), value)

    def _cell(self, places: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        rows, columns = self.light["head"].shape
        return (
            np.clip((places[..., 1] / GRID).astype(int), 0, rows - 1),
            np.clip(((places[..., 0] + WIDTH) / GRID).astype(int), 0, columns - 1),
        )

    def _behind(self, places: np.ndarray) -> dict[str, np.ndarray]:
        """The light of the covers on places of the car."""
        cell = self._cell(places)
        front, rear = places[..., 2] > LAMPS_FROM, places[..., 2] < -LAMPS_FROM
        return {name: np.where(front if name == "head" else rear, light[cell], 0) for name, light in self.light.items()}

    def _rear(self, mesh: nfs_car.Mesh) -> bool:
        return "Rearlights" in mesh.shader

    def is_body(self, mesh: nfs_car.Mesh) -> bool:
        s = mesh.shader
        if not len(mesh.triangles) or self.skip(mesh):
            return False
        lamp = "missive" in s and "Textured" in s and "Paint" not in s and "Glass" not in s
        return self._rear(mesh) or (lamp and self.source.colour_texture(mesh) is not None)

    def key(self, mesh: nfs_car.Mesh):
        """The sheet's key of the image the mesh's lamps are drawn with."""
        return (mesh.material, "rear") if self._rear(mesh) else (self.source.colour_texture(mesh), "glow")

    def _own_map(self, mesh: nfs_car.Mesh) -> np.ndarray | None:
        """A tail lamp's own map; None where it has none (the light through its cover then)."""
        textures = self.source.textures(mesh.material)
        image = self.source.image(textures[REAR_MAP]) if self._rear(mesh) and len(textures) > REAR_COLOUR else None
        rgb = np.asarray(image)[..., :3] if image is not None else None
        return rgb if rgb is not None and rgb.max() >= LIT else None

    def _shine(
        self, mesh: nfs_car.Mesh, which: np.ndarray, weights: np.ndarray
    ) -> tuple[np.ndarray, dict[str, np.ndarray]]:
        """(UVs, the light of each lamp) of points all over triangles of a lamp."""
        uv = np.nan_to_num(mesh.uvs[:, self.source.uv_set(mesh)].astype(float))[mesh.triangles[which]]
        uv = np.einsum("sc,tcx->tsx", weights, uv)
        places = np.einsum("sc,tcx->tsx", weights, mesh.positions[mesh.triangles[which]].astype(float))
        own = self._own_map(mesh)
        return uv, self._behind(places) if own is None else split_map(_texels(own, uv), places[..., 2])

    def _picture(self, mesh: nfs_car.Mesh) -> np.ndarray:
        """The lamp's image without its light: a body's texture, a tail lamp's colour with the relief of its lens."""
        if not self._rear(mesh):
            image = self.source.image(self.source.colour_texture(mesh)).convert("RGBA")
        else:
            textures, size = self.source.textures(mesh.material), (REAR_SIZE, REAR_SIZE)
            image = self.source.image(textures[REAR_COLOUR]) if len(textures) > REAR_COLOUR else None
            image = (image or Image.new("RGBA", size, (110, 12, 12, 255))).convert("RGBA").resize(size)
            if (relief := self.source.image(textures[REAR_RELIEF])) is not None:
                shade = np.asarray(relief.convert("RGB").resize(size))[..., 1:2] / 255
                rgb = np.asarray(image)[..., :3] * (0.5 + shade)
                image = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), np.full(size, 255)]).astype(np.uint8), "RGBA")
        out = np.array(image)
        out[..., 3] = 0
        return out

    def _bake(self, mesh: nfs_car.Mesh) -> None:
        if not self.is_body(mesh):
            return
        key = self.key(mesh)
        if key not in self.images:
            self.images[key] = self._picture(mesh)
        image = self.images[key]
        h, w = image.shape[:2]
        uv = np.nan_to_num(mesh.uvs[:, self.source.uv_set(mesh)].astype(float))[mesh.triangles]
        for which, weights in spread(_edge(uv * (w, h)) * 1.5, 160):
            at, light = self._shine(mesh, which, weights)
            value = np.maximum.reduce(list(light.values())) * 255
            cell = (at[..., 1] % 1 * h).astype(int) % h, (at[..., 0] % 1 * w).astype(int) % w
            np.maximum.at(image[..., 3], cell, value.round().astype(np.uint8))

    def kinds(self, mesh: nfs_car.Mesh) -> np.ndarray:
        """Which lamp each triangle is ("": none). An amber body is an indicator: the maps have none."""
        out = np.full(len(mesh.triangles), "", dtype="U10")
        if not self.is_body(mesh):
            return out
        steps = np.array([(a / 6, b / 6) for a in range(7) for b in range(7 - a)])
        weights = np.stack([1 - steps.sum(1), steps[:, 0], steps[:, 1]], 1)
        _, light = self._shine(mesh, np.arange(len(out)), weights)
        if self.key(mesh) in self.images:
            best = np.full(len(out), LEAST)
            for name, value in light.items():
                mean = value.mean(1)
                out[mean > best], best = name, np.maximum(best, mean)
        return np.where(self._amber(mesh), "indicator", out) if not self._rear(mesh) else out

    def _amber(self, mesh: nfs_car.Mesh) -> np.ndarray:
        image = np.asarray(self.source.image(self.source.colour_texture(mesh)))[..., :3].astype(float)
        uv = np.nan_to_num(mesh.uvs[:, self.source.uv_set(mesh)].astype(float))[mesh.triangles].mean(1)
        tint = np.array(self.source.constant(mesh.material) or (255, 255, 255)) / 255
        red, green, blue = (_texels(image, uv) * tint).T
        ends = np.abs(mesh.positions[mesh.triangles].mean(1)[:, 2]) > LAMPS_FROM
        return ends & (red > 110) & (green > 0.25 * red) & (green < 0.72 * red) & (blue < 0.4 * red)

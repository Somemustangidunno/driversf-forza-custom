"""A Hot Pursuit car's front bumper from the Forza car it shares its cockpit with (Spec.forza_bumper; research/nfs-hp.md, "The R8 Spyder's bumper").

Hot Pursuit leaves the middle of a grille out where its plate's board covers it. Forza's bumper is whole. Its paint, its texels and the pattern
of its mesh go onto the car's one sheet (nfs_hp.Sheet), its materials into the names the sheet's parts have.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image

from dsfforza.convert import forza_materials as fm
from dsfforza.convert import grilles, trims
from dsfforza.formats import carbin, xds

SECTION = "bumperFa"
MARGIN = 2  # texels round a cut-out of Forza's texture: what the filter reads past its edge
FLAT = 16  # texels: a part whose UVs span no more each way is one flat colour
BLOCK = 2  # repeats of the mesh's pattern each way on the sheet (grilles' 8 blur away: the sheet is scaled down)
FINEST = 1  # the finest LOD of a car's own file: Hot Pursuit's 0 and 1 both get it


class Bumper:
    def __init__(self, source: Path, name: str) -> None:
        from dsfforza.convert.forza2dsf.car import load_car

        self.source, self.atlases = source, {}
        self.surfaces = {t: trims.surface(t, p) for t, p in trims.settings(source).items()}
        self.section = next(s for s in load_car(source, name).body if s.name == SECTION)
        for i, sub in enumerate(
            self.section.subsections
        ):  # Forza's shader repeats the pattern GrilleScale times as often
            if grilles.pattern_of(sub.material) and sub.material.lower() in self.surfaces:
                scale = self.surfaces[sub.material.lower()].scale
                scaled = (*(v * scale for v in sub.uv_transform[:4]), *sub.uv_transform[4:])
                self.section.subsections[i] = replace(sub, uv_transform=scaled)
        grilles.split_section(self.section, BLOCK)

    def _atlas(self, family: str) -> Image.Image:
        if family not in self.atlases:
            w, h, raw = fm._decoded(fm.texture_path(self.source, family))
            self.atlases[family] = Image.frombytes("RGBA", (w, h), bytes(raw))
        return self.atlases[family]

    def _parts(self):
        """(subsection, what Forza draws it with, its triangles, the UVs of their corners)"""
        for sub in self.section.subsections:
            triangles = carbin.sub_tri_array(sub)
            if len(triangles):
                part = fm.resolve(self.section, sub)
                raw = carbin.pool_arrays(self.section.vertices_for(sub))[2]
                yield sub, part, triangles, part.uv_array(raw[triangles])

    def _cut(self, part) -> tuple[tuple, tuple[int, int, int, int]]:
        """(the key of a part's cut-out on the sheet, its box in Forza's texture)"""
        w, h = self._atlas(part.family).size
        u0, v0, u1, v1 = part.bounds
        box = (int(u0 * w) - MARGIN, int(v0 * h) - MARGIN, int(u1 * w) + 1 + MARGIN, int(v1 * h) + 1 + MARGIN)
        box = (max(box[0], 0), max(box[1], 0), min(box[2], w), min(box[3], h))
        return ("forza", part.family, part.technique, box), box

    def _is_flat(self, part) -> bool:
        w, h = self._atlas(part.family).size
        u0, v0, u1, v1 = part.bounds
        return part.role != "textured" and (u1 - u0) * w <= FLAT and (v1 - v0) * h <= FLAT

    def _scaled(self, rgb, technique: str) -> np.ndarray:
        """Texels as Forza's shader shows them: times its colour, or that colour alone."""
        surface = self.surfaces.get(technique.lower())
        if surface is None:
            return np.asarray(rgb)
        linear = fm.srgb_to_linear(np.asarray(rgb) / 255.0) if surface.mode[0] else np.ones(np.shape(rgb))
        return np.clip(np.rint(fm.linear_to_srgb(linear * np.array(surface.tint[:3])) * 255), 0, 255).astype(np.uint8)

    def _mesh(self, technique: str) -> Image.Image | None:
        """BLOCK x BLOCK repeats of a grille's pattern, on black where it has holes."""
        path = self.source.parent / trims.FOLDER / trims.SHARED[technique.lower()]
        if technique.lower() not in self.surfaces or not path.is_file():
            return None
        blocks, w, h, kind = xds.untile(path.read_bytes())
        texels = np.frombuffer(bytes(xds.decode_rgba(blocks, w, h, kind)), np.uint8).reshape(h, w, 4).copy()
        texels[..., :3] = self._scaled(texels[..., :3], technique)
        tile = Image.new("RGBA", (w, h), (*grilles.HOLE, 255))
        tile.alpha_composite(Image.fromarray(texels))
        return Image.fromarray(np.tile(np.asarray(tile), (BLOCK, BLOCK, 1)))

    def plan(self, sheet) -> None:
        """Its images, before the sheet is packed."""
        for _, part, _, _ in self._parts():
            pattern = grilles.pattern_of(part.technique)
            if pattern is not None:
                mesh = self._mesh(part.technique)
                if mesh is not None:
                    sheet.want(("forza", pattern), mesh)
            elif part.role not in ("paint", "chrome") and not self._is_flat(part):
                key, box = self._cut(part)
                texels = np.asarray(self._atlas(part.family).crop(box)).copy()
                texels[..., :3] = self._scaled(texels[..., :3], part.technique)
                sheet.want(key, Image.fromarray(texels))

    def _drawn(self, sub, part, uv: np.ndarray, sheet, paint_key) -> tuple[str, np.ndarray]:
        """(the technique, the corners' UVs on the sheet)"""
        flat = uv.reshape(-1, 2)
        pattern = grilles.pattern_of(part.technique)
        if part.role == "paint":
            low, high = flat.min(0), flat.max(0)
            return "body_fh4", sheet.uv(paint_key, (flat - low) / np.maximum(high - low, 1e-6))
        if part.role == "chrome":
            return "chrome", sheet.solid((200, 200, 202), len(flat))  # as nfs_hp's own
        if pattern is not None:
            if ("forza", pattern) not in sheet.places or sub.lod > grilles.MAX_LOD:
                return "dsf_trim_art", sheet.solid(grilles.HOLE, len(flat))
            repeats = uv / BLOCK  # each triangle lies in one block (split_section)
            return "dsf_trim_art", sheet.uv(
                ("forza", pattern), (repeats - np.floor(repeats.min(1) + 1e-6)[:, None]).reshape(-1, 2)
            )
        if self._is_flat(part):
            image = np.asarray(self._atlas(part.family))
            at = np.clip((flat.mean(0) * image.shape[1::-1]).astype(int), 0, np.array(image.shape[1::-1]) - 1)
            rgb = self._scaled(image[at[1], at[0], :3], part.technique)
            return "dsf_trim_gloss", sheet.solid(tuple(int(c) for c in rgb), len(flat))
        key, box = self._cut(part)
        size = np.array(self._atlas(part.family).size)
        cut = (flat * size - box[:2]) / (np.array(box[2:]) - box[:2])
        see_through = np.asarray(sheet.images[key])[..., 3].min() < 128
        return "badge" if see_through else "dsf_trim_art", sheet.uv(key, cut)

    def replace(self, sections: dict, shift: np.ndarray, sheet, paint_key, add) -> None:
        """Puts it in the place of the car's own; `add` is nfs_hp._add."""
        lods = {sub.lod for sub in sections.pop(SECTION).subsections}
        for sub, part, triangles, uv in self._parts():
            technique, corners = self._drawn(sub, part, uv, sheet, paint_key)
            positions, normals = carbin.pool_arrays(self.section.vertices_for(sub))[:2]
            index = triangles.reshape(-1)
            for lod in lods & ({0, sub.lod} if sub.lod == FINEST else {sub.lod}):
                add(
                    sections,
                    SECTION,
                    lod,
                    technique,
                    positions[index] + shift,
                    normals[index],
                    corners,
                    np.arange(len(index)).reshape(-1, 3),
                )

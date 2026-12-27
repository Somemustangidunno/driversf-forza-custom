"""Skeleton (0xB2) and clips (0xB0) of a Need for Speed: Hot Pursuit (2010) car (research/nfs-hp.md, "Moving parts").

A vertex's hanging part (nfs_car.Mesh.parts) is the bone of this skeleton it follows. A clip has a rotation for every bone and frame,
and a translation for the few bones its map names; both are relative to the bone's place in the skeleton.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

import numpy as np

from dsfforza.formats import nfs_car

CLIP, SKELETON = 0xB0, 0xB2
STATES = 5  # how many clips the set of a wing with an air brake has
BRAKE = 2  # in that set: from raised to braking (0: from rest to raised)
_POINTERS = {STATES: 0xB0}  # where the clips' offsets are, by their number (0x50 for the others)
_NO_TRACK = 0xFF


@dataclass(frozen=True)
class Clip:
    seconds: float
    rotations: np.ndarray  # (frames, bones, 4): x, y, z, w
    translations: np.ndarray  # (frames, bones, 3)


@dataclass(frozen=True)
class Skeleton:
    places: np.ndarray  # (bones, 3), metres, the car's axes
    parents: tuple[int, ...]  # -1: none

    def pose(self, clip: Clip, seconds: float) -> np.ndarray:
        """(bones, 4, 4): what moves each bone's vertices from where the mesh has them, `seconds` into the clip."""
        last = len(clip.rotations) - 1
        at = min(max(seconds / clip.seconds, 0.0), 1.0) * last
        a, share = min(int(at), last), at - int(at)
        b = min(a + 1, last)
        turn = clip.rotations[a] * (1 - share) + clip.rotations[b] * share
        shift = clip.translations[a] * (1 - share) + clip.translations[b] * share
        out = np.zeros((len(self.places), 4, 4))
        for i, (place, parent) in enumerate(zip(self.places, self.parents, strict=True)):
            local = np.eye(4)
            local[:3, :3] = _matrix(turn[i])
            local[:3, 3] = place + shift[i] - local[:3, :3] @ place
            out[i] = out[parent] @ local if parent >= 0 else local
        return out


def _matrix(q: np.ndarray) -> np.ndarray:
    x, y, z, w = q / np.linalg.norm(q)
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


def rotations(packed: np.ndarray) -> np.ndarray:
    """Unit quaternions (x, y, z, w) of "smallest three" words: the top 2 bits say which component is left out (the biggest, positive),
    then the others in order, 10 bits each: 511 is 0, a step is 1 / (511 * sqrt 2)."""
    words = packed.astype(np.int64)
    small = np.stack([(words >> s & 1023) - 511 for s in (20, 10, 0)], -1) / (511 * np.sqrt(2))
    left_out = words >> 30
    big = np.sqrt(np.maximum(0, 1 - (small**2).sum(-1)))
    out = np.zeros((*words.shape, 4))
    for missing in range(4):
        k = left_out == missing
        for n, i in enumerate(i for i in range(4) if i != missing):
            out[..., i][k] = small[..., n][k]
        out[..., missing][k] = big[k]
    return out


def skeleton(car: nfs_car.Car) -> Skeleton | None:
    """Header: offset of the bones, two of the ends, how many; a bone is its place (4 floats), its parent, sibling, child and number."""
    resource = next((r for r in car.resources.values() if r.type == SKELETON), None)
    if resource is None:
        return None
    data = resource.blocks[0]
    first, _, _, count = struct.unpack_from("<4I", data, 0)
    rows = [struct.unpack_from("<4f4i", data, first + 32 * i) for i in range(count)]
    if any(row[7] != i or not -1 <= row[4] < i for i, row in enumerate(rows)):
        raise ValueError("bones out of order")
    return Skeleton(np.array([row[:3] for row in rows], float), tuple(row[4] for row in rows))


def _clip(data: bytes, at: int) -> Clip:
    frames, bones, tracks, _, turn_row, shift_row, _, size = struct.unpack_from("<8I", data, at)
    fps = struct.unpack_from("<f", data, at + 32)[0]
    if turn_row != 4 * bones or shift_row != 16 * tracks or not fps > 0:
        raise ValueError(f"no clip at 0x{at:x}")
    # after 48 bytes: frames + 1 empty rows, the translations, a row a bone (scale), the map, then the rotations at the end
    end = at + size
    turns = np.frombuffer(data, "<u4", frames * bones, end - 4 * frames * bones).reshape(frames, bones)
    shifts = np.zeros((frames, bones, 3))
    if tracks:
        moved = np.frombuffer(data, "<f4", 4 * tracks * frames, at + 48 + 16 * (frames + 1)).reshape(frames, tracks, 4)
        which = data[end - 4 * frames * bones - (bones + 15) // 16 * 16 :][:bones]
        for bone, track in enumerate(which):
            if track != _NO_TRACK:
                shifts[:, bone] = moved[:, track, :3]
    return Clip((frames - 1) / fps, rotations(turns), shifts)


def clip_sets(car: nfs_car.Car) -> list[list[Clip]]:
    out = []
    for resource in car.resources.values():
        if resource.type == CLIP:
            data = resource.blocks[0]
            count = struct.unpack_from("<H", data, 2)[0]
            offsets = struct.unpack_from(f"<{count}I", data, _POINTERS.get(count, 0x50))
            out.append([_clip(data, at) for at in offsets])
    return out


@dataclass(frozen=True)
class Spoiler:
    """What of a car's rear moves with its speed and brakes: per bone the clip that raises it, and the one that brakes."""

    skeleton: Skeleton
    raising: dict[int, Clip]
    braking: dict[int, Clip]


def _moves(clip: Clip, bone: int) -> bool:
    """Whether the bone ends elsewhere than it starts (the steering wheel's turn comes back)."""
    turned = 1 - abs(float(clip.rotations[0, bone] @ clip.rotations[-1, bone]))
    return turned > 1e-4 or bool(np.abs(clip.translations[-1, bone] - clip.translations[0, bone]).max() > 0.005)


def spoiler(car: nfs_car.Car) -> Spoiler | None:
    """The bones behind the car's middle that a clip of its own raises. (The sets of two are how damaged panels hang.)"""
    bones = skeleton(car)
    if bones is None:
        return None
    raising, braking = {}, {}
    for clips in clip_sets(car):
        if len(clips) not in (1, STATES):
            continue
        moving = {i for i in range(len(bones.places)) if _moves(clips[0], i)}
        for bone in np.flatnonzero(bones.places[:, 2] < 0).tolist():
            chain = {bone}
            while (parent := bones.parents[min(chain)]) >= 0:  # (a bone comes after its parent)
                chain.add(parent)
            if chain & moving:
                raising[bone] = clips[0]
                if len(clips) == STATES:
                    braking[bone] = clips[BRAKE]
    return Spoiler(bones, raising, braking) if raising else None

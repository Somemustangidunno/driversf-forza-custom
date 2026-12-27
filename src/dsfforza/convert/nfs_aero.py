"""Hot Pursuit's moving spoilers as DSF's active aero (active_aero.py): the car's clips give the poses and how long they take, DSF
when it happens (a speed stage, and an air brake above that speed)."""

from __future__ import annotations

import numpy as np

from dsfforza.convert import active_aero
from dsfforza.convert.damage.independent import PanelGroup
from dsfforza.convert.dsf_common import Placement
from dsfforza.formats import nfs_animation, panel_animation

PREFIX = "wing_hp_"  # + the bone: the section its triangles go in
SPEED, BRAKE = 1, 0  # panel_animation's kinds
TURN = np.diag((-1.0, 1.0, -1.0, 1.0))  # Hot Pursuit's axes to Forza's


def rest(spoiler: nfs_animation.Spoiler) -> dict[int, np.ndarray]:
    """{bone: what puts its vertices where the car stands with them}: the raising clip's first pose."""
    return {bone: spoiler.skeleton.pose(clip, 0.0)[bone] for bone, clip in spoiler.raising.items()}


def _track(spoiler, bone: int, clip, kind: int, timing, seconds: float, pivot: np.ndarray, start: np.ndarray):
    back = np.linalg.inv(start)
    shifts, turns, last = [], [], np.zeros(3)
    for i in range(timing.ticks + 1):
        # over the host's own time where it has one; a bone whose clip is shorter than the longest waits for the others
        matrix = TURN @ spoiler.skeleton.pose(clip, seconds * i / timing.ticks)[bone] @ back @ TURN
        turn = active_aero._rotvec(matrix)
        if turn is None:
            return None
        last = active_aero._align_rotvec(last, turn)
        dx, dy, dz = matrix[:3, :3] @ pivot + matrix[:3, 3] - pivot
        shifts.append(panel_animation.Key(-dx, dy, -dz, i / active_aero._TICKS))
        turns.append(panel_animation.Key(*(float(v) for v in last), i / active_aero._TICKS))
    return panel_animation.Track(kind, tuple(shifts), tuple(turns), timing.tail)


def groups(spoiler: nfs_animation.Spoiler, body, place: Placement, donor: bytes) -> tuple[PanelGroup, ...]:
    drawn = {
        bone: PREFIX + str(bone) for bone in sorted(spoiler.raising) if PREFIX + str(bone) in {s.name for s in body}
    }
    owner = active_aero._wing_owner(donor, body, frozenset(drawn.values())) if drawn else None
    if owner is None:
        return ()
    role, native = owner
    starts, out = rest(spoiler), []
    for bone, section in drawn.items():
        pivot = (TURN @ starts[bone] @ np.append(spoiler.skeleton.places[bone], 1.0))[:3]
        tracks = []
        for kind, clips in ((SPEED, spoiler.raising), (BRAKE, spoiler.braking)):
            if not clips:
                continue
            seconds = max(clips[b].seconds for b in drawn if b in clips)
            timing = native.get(kind) or active_aero.Timing(round(seconds * active_aero._TICKS), active_aero._ZERO_TAIL)
            tracks.append(_track(spoiler, bone, clips[bone], kind, timing, seconds, pivot, starts[bone]))
        if None in tracks:
            return ()
        out.append(
            PanelGroup(
                (section,), place.point(tuple(pivot.tolist())), tuple(tracks), owner_role=role, reuse_owner=role == 124
            )
        )
    return tuple(out)

"""Side mirrors that would float after a crash, found without opening the game.

Reads the converted cars' chunk files (out/build/work/*.chnk, with the .job.json beside each) and, for each mirror
record (role 40 / 41) of the full entry's hierarchy, checks two things:

  centre   how far the rigid body's centre (the pivot the debris turns on) lies outside the mirror's own geometry (m). A mirror
           whose centre is off its geometry spins about a point in the air.
  parent   the record the mirror hangs under, and the gap (m) between the mirror's geometry and that record's: a mirror
           under a door that it doesn't touch swings away from the body when a crash knocks the door ajar.

    uv run python tools/mirror_audit.py [--work out/build/work] [--jobs 4] [--limit N] [--out mirrors.json]

Prints the cars that fail (centre over --centre, or a door parent over --gap) and writes every mirror to --out.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from dsfforza.formats import upvh as U
from dsfforza.formats import vehicle_mesh as VM
from dsfforza.formats.chnk import read_chunk

MIRRORS = (40, 41)
DOORS = (31, 32, 54, 55)  # front and rear doors (research/panel-state.md)


def _bbox(mesh, part):
    """(lo, hi) of the part's geometry on its first LOD that has any, or None."""
    for lod in part.lods:
        pts = []
        for si in lod.submodels:
            sm = mesh.submodels[si]
            vb, ib = mesh.vertex_buffers[sm.vertex_buffer], mesh.index_buffers[sm.index_buffer]
            idx = np.frombuffer(ib, dtype="<u2")[sm.first_index : sm.first_index + sm.index_count]
            pts += [VM.position(vb, sm.base_vertex + i) for i in set(idx.tolist())]
        if pts:
            a = np.array(pts)
            return a.min(0), a.max(0)
    return None


def _gap(a, b) -> float:
    """Distance between two boxes (0 when they touch or overlap)."""
    d = np.maximum(0.0, np.maximum(a[0] - b[1], b[0] - a[1]))
    return float(np.linalg.norm(d))


def _parents(h) -> list:
    out, stack = [None] * len(h.records), []
    for r in h.records:
        while stack and stack[-1][1] <= r.index:
            stack.pop()
        out[r.index] = stack[-1][0] if stack else None
        stack.append((r.index, r.index + r.subtree))
    return out


def audit(path: Path) -> list[dict]:
    """The mirrors of one converted car's full entry."""
    _vehc, mesh = VM.load(path, 0)
    with path.open("rb") as s:
        full = read_chunk(s, 0).entries[0]
        h = U.parse(VM.payload(s, VM.child(VM.child(full, "NONR"), "UPVH")))
    parts = {p.uid: p for p in mesh.parts}
    boxes: dict = {}

    def box(rec):
        if rec.index not in boxes:
            part = parts.get(rec.uid) if rec.uid else None
            boxes[rec.index] = _bbox(mesh, part) if part else None
        return boxes[rec.index]

    par = _parents(h)
    rows = []
    for r in h.records:
        if r.type != 1 or r.role not in MIRRORS:
            continue
        row = {"role": r.role, "record": r.index}
        mine = box(r)
        if mine is None:
            row["note"] = "no geometry"
            rows.append(row)
            continue
        if r.body >= 0:
            at = h.offsets["bodies"] + r.body * 0xB0
            m = struct.unpack_from("<12f", h.data, at)
            rot = (m[0:3], m[4:7], m[8:11])
            pos = struct.unpack_from("<3f", h.data, at + 0x30)
            centre = np.array([-sum(rot[a][k] * pos[a] for a in range(3)) for k in range(3)])
            row["centre"] = [round(float(c), 3) for c in centre]
            row["centre_out"] = round(
                float(np.linalg.norm(np.maximum(0.0, np.maximum(mine[0] - centre, centre - mine[1])))), 3
            )
        row["geometry"] = [[round(float(c), 3) for c in mine[0]], [round(float(c), 3) for c in mine[1]]]
        if par[r.index] is not None:
            parent = h.records[par[r.index]]
            row["parent_role"] = parent.role
            theirs = box(parent)
            if theirs is not None:
                row["parent_gap"] = round(_gap(mine, theirs), 3)
        rows.append(row)
    return rows


def _one(path: Path):
    try:
        job = json.loads(path.with_suffix(".job.json").read_text(encoding="utf-8"))
        return job.get("media", path.stem), audit(path), None
    except Exception as e:  # noqa: BLE001 - one car's failure must not stop the rest
        return path.stem, [], f"{type(e).__name__}: {e}"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--work", type=Path, default=Path("out/build/work"))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--centre", type=float, default=0.05, help="m: a body centre this far off its mirror is a fault")
    ap.add_argument(
        "--gap", type=float, default=0.03, help="m: a mirror this far off the door it hangs under is a fault"
    )
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    files = sorted(a.work.glob("*.chnk"))[: a.limit]
    results = {}
    with ProcessPoolExecutor(a.jobs) as pool:
        for n, (name, rows, err) in enumerate(pool.map(_one, files), 1):
            results[name] = {"mirrors": rows, "error": err}
            print(f"\r{n}/{len(files)}", end="", file=sys.stderr, flush=True)
    print(file=sys.stderr)
    bad = failed = 0
    for name, res in sorted(results.items()):
        if res["error"]:
            failed += 1
            print(f"{name}: could not read ({res['error']})")
            continue
        faults = []
        for m in res["mirrors"]:
            if m.get("centre_out", 0) > a.centre:
                faults.append(f"role {m['role']} centre {m['centre_out']} m off the mirror")
            if m.get("parent_role") in DOORS and m.get("parent_gap", 0) > a.gap:
                faults.append(
                    f"role {m['role']} hangs under a door (role {m['parent_role']}) but is {m['parent_gap']} m off it"
                )
        if faults:
            bad += 1
            print(f"{name}: " + "; ".join(faults))
    print(f"{len(results)} cars, {bad} with a floating mirror, {failed} unreadable")
    if a.out:
        a.out.write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

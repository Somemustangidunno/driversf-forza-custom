"""Which police cars a patch needs built again (a patch log's `police` list), so that an update does not rebuild all of them (about 1.5 cars a minute).

    uv run python tools/police_affected.py [--cars FOR_GT_05 PAR_...] [--build out]

A police car changes when (1) its civilian car is one the patch changes (`--cars`: the patch log's `cars`; the police list's media names), or
(2) its engine sound's Wwise bank has the same ID as another installed car's (the earlier builds' sound reports: out/build*/sound/*/report.json), which the
game then keeps only one of. Prints the list, JSON, to paste into the patch log. A change to all police cars (convert/police.py: their paint, the
agency) is the whole police.txt: name them all.
"""

from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

from dsfforza import REPO


def police_media() -> list[str]:
    lines = (REPO / "tools" / "batches" / "police.txt").read_text(encoding="utf-8").splitlines()
    return [
        w[0].partition("@")[0].lower() for w in (line.split("#", 1)[0].split() for line in lines if not line.strip().startswith("[")) if w
    ]


def bank_collisions(out: Path) -> set[str]:
    """The police cars (lower-case media) whose engine-sound bank ID another build's car has too."""
    banks: dict = collections.defaultdict(list)
    for report in out.glob("build*/sound/*/report.json"):
        try:
            data = json.loads(report.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        banks[data.get("bank_id")].append((report.parents[2].name, str(data.get("media", "")).lower()))
    return {m for owners in banks.values() if len(owners) > 1 for build, m in owners if build.endswith("-police")}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cars", nargs="*", default=[], help="the cars the patch changes (the patch log's `cars`)")
    ap.add_argument("--build", type=Path, default=REPO / "out")
    args = ap.parse_args()
    police = set(police_media())
    names = (police & {c.lower() for c in args.cars}) | (police & bank_collisions(args.build))
    print(json.dumps(sorted(names)))


if __name__ == "__main__":
    main()

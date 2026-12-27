"""The kinds of resources in a Need for Speed: Hot Pursuit (2010 / Remastered) `bnd2` bundle (research/nfs-hp.md; formats/nfs_car.py reads it).

uv run python tools/re/nfs_bundle.py VEHICLES/VEH_383155_MS.BIN
"""

from __future__ import annotations

import collections
import sys
from pathlib import Path

from dsfforza.formats.nfs_car import read

if __name__ == "__main__":
    kinds = collections.Counter(r.type for r in read(Path(sys.argv[1])))
    print({hex(k): n for k, n in kinds.most_common()})

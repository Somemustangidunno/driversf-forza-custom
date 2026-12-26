"""Renders of the cars whose windscreen gets the converter's sun banner (F430 GT, McLaren F1 GTR): the banner as the conversion cuts it.

PYTHONPATH=src python tools/banner_previews.py out/previews/banner [media ...]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import car_render as cr

LODS = [1, 3, 5]  # the finest and two coarse levels: the jagged edge was on the coarse ones
CARS = [
    "FER_62_F430GT_06",
    "FER_83_F430GT_10",
    "FER_89_F430GT_10",
    "FER_90_F430GT_08",
    "MCL_41_McLarenF1GTR_98",
    "MCL_43_McLarenF1GTR_97",
]


def main() -> None:
    out = Path(sys.argv[1])
    for media in sys.argv[2:] or CARS:
        for lod in LODS:
            cr.render(
                media,
                ["front"],
                out,
                (200, 30, 30),
                (240, 240, 240),
                (),
                ("undercarriagea", "cagerace"),
                (60, 60, 64),
                300,
                None,
                f"_lod{lod}",
                None,
                None,
                True,
                lod,
            )


if __name__ == "__main__":
    main()

"""The SFPD livery editor: a page (one HTML file) to say where the cars' white paint goes and where it does not.

    uv run python tools/livery_editor.py BUILD_DIR [OUT.html]

BUILD_DIR is a police build (a folder with dngvehicles.sp, batch-report.json and work/*.log, e.g. port_batch build --police
or the installer's police folder). Each car is drawn from its right side with the converter's own door box on it; boxes
are drawn on the picture (white: more white, black: take white away), the lightbar's place and the roof can be set, and
Export writes tools/batches/police-livery.json, which the converter reads (convert/police.py, LIVERY_FILE) the next time
the cars are built. Edits are kept in the browser between visits.
"""

from __future__ import annotations

import base64
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from dsfforza.convert import police
from dsfforza.game import car_render as cr

WIDTH, HEIGHT = 1400, 640
CAMERA = cr.Camera(90, 0, 1.7)  # a side view: the car's side is parallel to the picture, so z and y are linear in it


def frame_of(log: Path) -> dict | None:
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if "police frame: " in line:
            return json.loads(line.split("police frame: ", 1)[1])
    return None


def initial_tweaks(name: str, frame: dict) -> dict:
    """The car's tweaks (the file, else police.CAR_TWEAKS) with its boxes in metres."""
    tw = json.loads(json.dumps(police.tweaks_for(name)))  # a copy; tuples become lists
    door = frame["door"]
    spans = frame["spans"]
    shape = {"door": tuple(door), "door_spans": [tuple(s) for s in spans]}
    boxes = []
    for box in tw.get("fill", []):
        if "poly" in box:
            boxes.append(box)
            continue
        z0, z1, y0, y1 = police._box_edges(shape, box)
        boxes.append(
            {
                "zm": [round(z0, 3), round(z1, 3)],
                "ym": [round(y0, 3), round(y1, 3)],
                **({"snap": True} if box.get("snap") else {}),
            }
        )
    tw["fill"] = boxes
    clear = []
    for box in tw.get("clear", []):
        if "poly" in box:
            clear.append(box)
            continue
        z0, z1, y0, y1 = police._box_edges(shape, box)
        clear.append(
            {
                "zm": [round(z0, 3), round(z1, 3)],
                "ym": [round(y0, 3), round(y1, 3)],
                **({"snap": True} if box.get("snap") else {}),
            }
        )
    tw["clear"] = clear
    return tw


def car_entry(build: Path, o: dict, kinds: dict) -> dict | None:
    log = build / "work" / f"{o['media']}.log"
    frame = frame_of(log) if log.exists() else None
    if not frame:
        return None
    scene = cr.load_scene(build / "dngvehicles.sp", o["spool_id"], interior=False)
    img = cr.render(scene, CAMERA, WIDTH, HEIGHT)
    bg = Image.new("RGBA", (WIDTH, HEIGHT), (90, 95, 100, 255))
    bg.alpha_composite(Image.fromarray(img))
    buf = io.BytesIO()
    bg.convert("RGB").save(buf, "JPEG", quality=85)
    view = cr._View(scene, CAMERA, WIDTH, HEIGHT)
    x_side = float(scene.pos.reshape(-1, 3)[:, 0].min()) + 0.1  # the right side, a little inside the body

    # picture position of the converter's (z, y): the car is placed in the game's space by (see Placement)
    def px(z, y):
        x, yy, _ = view.project(np.array([x_side, y + frame["dy"], -z + frame["dz"]]))
        return float(x), float(yy)

    (ax, ay), (bx, by) = px(0.0, 0.0), px(1.0, 1.0)
    name = o["media"]
    return {
        "name": name,
        "key": name.lower(),
        "kind": kinds.get(name.lower(), "regular"),
        "image": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(),
        "map": {"x0": ax, "kx": bx - ax, "y0": ay, "ky": by - ay},  # picture x = x0 + kx * z, picture y = y0 + ky * y
        "frame": frame,
        "tweaks": initial_tweaks(name, frame),
    }


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    build = Path(argv[0])
    out = Path(argv[1]) if len(argv) > 1 else build / "livery-editor.html"
    kinds = {}
    batch = Path(__file__).resolve().parent / "batches" / "police.txt"
    for line in batch.read_text(encoding="utf-8").splitlines():
        parts = line.split("#")[0].split()
        if len(parts) >= 2:
            kinds[parts[0].partition("@")[0].lower()] = parts[1]
    report = json.loads((build / "batch-report.json").read_text(encoding="utf-8"))
    cars = []
    for o in report["ok"]:
        entry = car_entry(build, o, kinds)
        if entry:
            cars.append(entry)
            print(entry["name"])
    cars.sort(key=lambda c: c["name"])
    page = (Path(__file__).resolve().parent / "livery_editor.html").read_text(encoding="utf-8")
    out.write_text(page.replace("/*CARS*/[]", json.dumps(cars)), encoding="utf-8")
    print(f"{len(cars)} cars -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Garage pictures of installed cars rendered again from their installed car.sp, with the name table's names (tools/batches/car-names.tsv):
gui_assets.build on those cars alone (port_batch.Shards: the vanilla archive plus the cars), into out/pictures/work, and each picture copied
to the car's folder (old ones in out/pictures/backup). Civilian and police runs are separate (one picture per media name per run).
    python out/pictures/rerender.py [renamed | KEY,KEY,...] [--jobs N] [--dry]"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from dsfforza.build import car_manager as cm, port_batch  # noqa: E402
from dsfforza.formats import chnk  # noqa: E402
from dsfforza.game import gui_assets as g  # noqa: E402

GAME = Path("E:/Driver San Francisco")
HERE = Path(__file__).resolve().parent
DSF = GAME / "Install" / "dngvehicles.sp"


def vehc_chunk(car_sp: Path, out: Path) -> Path:
    """The package's three VEHC entries alone (car.sp also holds its VSCT record), as a build's chunk."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with car_sp.open("rb") as stream:
        root = chnk.read_chunk(stream, 0)
        with out.open("wb") as handle:
            chnk.write_chunk(handle, stream, [e for e in root.entries if e.tag == "VEHC"], root.version)
    return out


def run(keys: list[str], m, jobs: int, tag: str, dry: bool) -> None:
    work = HERE / "work" / tag
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    cars, plan, names, where = [], [], {}, {}
    for key in keys:
        x = m.manifest(key)
        folder = GAME / "dsfcars" / "cars" / key
        car = json.loads((folder / "car.json").read_text(encoding="utf-8"))["car"]
        media = key.split(".", 2)[2]
        # a render ID of its own: installed cars of different builds share spool IDs (the M5 2012, the FM3 F430 GT and a police GT500
        # are all 35), and a shared ID drew one car's model in another's picture (2026-12-18)
        sid = 5000 + len(cars)
        cars.append({"media": media, "spool_id": sid, "game": key.split(".")[1].upper()})
        plan.append({"chunk": str(vehc_chunk(folder / "car.sp", work / "chunks" / f"{key}.chnk")), "chunk_id": car["model_id"], "spool_id": sid, "host": car["host"]})
        names[media] = x["names"]["model"]
        where[media] = folder
    manifest = work / "manifest.json"
    manifest.write_text(json.dumps({"cars": cars}))
    shards = port_batch.Shards(DSF, plan, work / "shards")
    try:
        g.build(manifest, work / "gui", names=names, archive=shards, jobs=jobs, root_limit=4000)  # only read back here
    finally:
        shards.close()
    with (work / "gui" / "gui.sp").open("rb") as stream:
        root = chnk.read_chunk(stream, 0)
        for media, folder in where.items():
            dds = g.find_picture(stream, root, f"dsfforza_{media.lower()}")
            if dds is None:
                print("no picture:", media)
                continue
            if dry:
                continue
            backup = HERE / "backup" / folder.name
            backup.mkdir(parents=True, exist_ok=True)
            if not (backup / "picture.dds").exists() and (folder / "picture.dds").exists():
                shutil.copy2(folder / "picture.dds", backup / "picture.dds")
            (folder / "picture.dds").write_bytes(dds)
    print(tag, len(where), "pictures", "(dry run)" if dry else "installed", flush=True)


def main() -> None:
    arg = sys.argv[1]
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 4
    dry = "--dry" in sys.argv
    m = cm.Manager(GAME)
    if arg == "renamed":
        keys = [k for k in sorted(m.state["cars"]) if (m.manifest(k) or {}).get("names", {}).get("renamed_from")]
    else:
        keys = arg.split(",")
    for tag, group in (("forza", [k for k in keys if not k.startswith("police.")]), ("police", [k for k in keys if k.startswith("police.")])):
        if group:
            run(group, m, jobs, tag, dry)


if __name__ == "__main__":
    main()

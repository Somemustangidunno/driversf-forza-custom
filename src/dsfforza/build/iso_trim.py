"""Smaller Forza disc images: the same .iso with what the converter reads, without the tracks, the music, the videos and the disc's filler.

    uv run dsff iso_trim                       every image in assets/, a question before each step
    uv run dsff iso_trim <image.iso> --yes     no questions; the original is kept
    uv run dsff iso_trim --unused-cars         also without the cars no build takes from these discs

The trimmed image takes the original's name, so nothing else changes. The original goes to the backup folder (default: `originals` beside
the image, --backup) and is only deleted when the user answers so (--delete-originals): a trimmed image can't be played, and it may be the
only copy. Before the original moves, every file of the new image is read back and compared.

--unused-cars looks at all images together: most cars of Forza Motorsport 3 and Horizon 2 are on another disc too, and the installer builds one
version of each. What it builds is asked of its own code (`selection`), and asked again without the cars that go: it must be the same. The wheels
stay whole: 86 cars have another car's. Afterwards the discs belong together, and a car no list names can't be built from them (--car).
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import re
import shutil
import struct
import sys
import zipfile
from pathlib import Path

from dsfforza import REPO
from dsfforza.build import forza_roster
from dsfforza.formats import stfs, xiso
from dsfforza.formats.forzazip import ForzaZip

# What no part of the converter reads. All else stays, also what is not known: the cars, wheels, engine sounds (audio/cars), the databases, strings,
# shaders, menu textures (the makers' logos) and fonts, default.xex (it says which disc this is) and the second discs' content packs.
# What a content pack is kept for. FM3's 0045 and 0060 have tracks alone, FM4's 0004 Autovista's show models (*_SLOD), which are never built.
PACK_NEEDED = re.compile(
    r"media/((cars|wheels)/(?!(shared|[^/]+_slod)/)[^/]+/|audio/cars/|digitalgauges/)", re.IGNORECASE
)
CAR_ZIP = re.compile(r"media/cars/([^/]+)\.zip$", re.IGNORECASE)
LEFT_OUT = re.compile(
    r"\$systemupdate/|media/tracks/|media/audio/(radio|music|disc2music|vo|tracks|ui)/|media/ui/videos/", re.IGNORECASE
)
FM3 = "fm3"  # its list in `_selection`
SPARE = 1 << 30  # bytes left free on the drive


def _pack_without_cars(image: xiso.XIso, entry: xiso.FileEntry) -> bool:
    """A content pack with nothing for the converter. One that can't be read stays."""
    if not entry.path.lower().startswith("content/") or entry.size < 0x1000:
        return False
    try:
        package = stfs.in_image(image, entry)
        inner = [f for f in package.files() if not f.is_dir]
        names = [
            i.filename.replace("\\", "/")
            for f in inner
            if f.path.lower().endswith(".zip")
            for i in ForzaZip(package.open(f)).entries()
        ]
    except (stfs.StfsError, OSError, ValueError, KeyError, struct.error, zipfile.BadZipFile):
        return False
    return bool(names) and not any(PACK_NEEDED.match(n) for n in names)


def _selection(isos: list[Path], drop: frozenset[tuple[str, str]] = frozenset()) -> dict[tuple, tuple[str, str]]:
    """{(list, car, game asked for): (image, path) of the version that is built} of every list the installer has, from these images without `drop`."""
    from dsfforza.build import install, nfs_hp, port_batch, port_car

    lists = REPO / "tools" / "batches"
    donors = sorted({name for spec in nfs_hp.CARS.values() for name in (spec.base, spec.cabin, spec.wheel) if name})
    discs = forza_roster.identify_all(isos)
    out = {}
    for optional in (False, True):  # (FM3's cars are a build of their own: install.roster_isos)
        images = [d.path for d in discs if d.game and (d.game in forza_roster.OPTIONAL_GAMES) == optional]
        if not images:
            continue
        cars = {}
        for name, car in port_batch.load_roster(images).items():
            kept = [s for s in car.sources if (s.iso, s.path.lower()) not in drop]
            if kept:
                cars[name] = forza_roster.Car(car.name, kept, car.year)
        if optional:
            asked = {FM3: port_batch.read_list(install.FM3_LIST)}
        else:
            asked = {
                "all": port_batch.read_list(install.DEFAULT_LIST),
                "dlc": port_batch.dlc_requests(cars),
                "police": port_batch.read_list(lists / "police.txt"),
                "hot pursuit": [(name, game) for name in donors for game in (None, "FM4", "FH1")],
            }
        for which, requests in asked.items():
            for media, game in requests:
                if media.lower() in cars:
                    try:
                        _, source = port_car.pick_source(cars, port_car.CarRequest(cars[media.lower()].name, game))
                    except SystemExit:  # not in that game
                        continue
                    out[which, media.lower(), game] = source.iso, source.path.lower()
    return out


def unused_cars(isos: list[Path]) -> frozenset[tuple[str, str]]:
    """(image, path) of each car zip whose car is built from another disc. One that is built from a DLC pack or not at all stays: without its
    disc's version it would count as a car only the pack has, and join the build as one (the Devon GTX). FM3's build doesn't stand in for the
    main one's cars. ValueError if a build would be another one without them."""
    built = _selection(isos)
    names = {media for (_, media, _), (iso, _) in built.items() if iso}
    main = {media for (which, media, _), (iso, _) in built.items() if iso and which != FM3}
    used = set(built.values())
    drop = set()
    cars, _ = forza_roster.roster(isos)
    for name, car in cars.items():
        # the zips the roster knows as a car: Shared.zip, Driver.zip and what it doesn't know stay
        for source in car.sources:
            key = source.iso, source.path.lower()
            if source.kind == "car" and name not in (names if source.game in forza_roster.OPTIONAL_GAMES else main):
                continue
            if not source.package and source.kind in ("car", "autovista") and CAR_ZIP.match(key[1]) and key not in used:
                drop.add(key)
    if _selection(isos, frozenset(drop)) != built:
        raise ValueError("the build would come out differently without these cars; none left out")
    return frozenset(drop)


def wanted(image: xiso.XIso, drop: frozenset[str] = frozenset()) -> list[xiso.FileEntry]:
    """The files that stay; `drop`: paths of car zips that go too."""
    return [
        e
        for e in image.files()
        if not e.is_dir
        and not LEFT_OUT.match(e.path)
        and e.path.lower() not in drop
        and not _pack_without_cars(image, e)
    ]


def trimmed(image: xiso.XIso, entries: list[xiso.FileEntry]) -> bool:
    """Nothing to leave out: these are all its files, and there is no filler (the partition alone)."""
    return image.format == "xiso" and len(entries) == sum(not e.is_dir for e in image.files())


def size_after(entries: list[xiso.FileEntry]) -> int:
    return sum((e.size + xiso.SECTOR - 1) // xiso.SECTOR * xiso.SECTOR for e in entries)


def gb(size: float) -> str:
    return f"{size / 2**30:.1f} GB"


def check(path: Path, entries: list[xiso.FileEntry], digests: dict[str, bytes], block: int = 4 << 20) -> None:
    """Reads the new image back: the same files with the same contents, or ValueError."""
    with contextlib.closing(xiso.XIso(path)) as image:
        if image.format != "xiso":
            raise ValueError("the new image is not read as one")
        found = {e.path: e for e in image.files() if not e.is_dir}
        if found.keys() != digests.keys() or len(found) != len(entries):
            raise ValueError("the new image has other files")
        for entry in entries:
            digest = hashlib.sha256()
            for offset in range(0, entry.size, block):
                digest.update(image.read(found[entry.path], offset, block))
            if (
                found[entry.path].size != entry.size
                or digest.digest() != digests[entry.path]
                or image.find(entry.path) != found[entry.path]
            ):
                raise ValueError(f"{entry.path} differs in the new image")


def trim(path: Path, backup: Path, log=print, drop: frozenset[str] = frozenset()) -> Path | None:
    """Puts a trimmed image in the place of `path` and the original into `backup`; the original's path, None when there is nothing to gain.
    An image that was trimmed before is replaced: its original is in `backup` already."""
    disc = forza_roster.identify(path)
    if disc.game is None:
        log(f"{path.name}: {disc.where}; left as it is")
        return None
    before = path.stat().st_size
    temporary, kept = path.with_name(path.name + ".trimming"), backup / path.name
    with contextlib.closing(xiso.XIso(path)) as image:
        entries = wanted(image, drop)
        after = size_after(entries)
        if again := kept.exists():
            before_that = forza_roster.identify(kept)
            if (
                image.format != "xiso"
                or (before_that.game, before_that.disc) != (disc.game, disc.disc)
                or kept.stat().st_size <= before
            ):
                raise FileExistsError(f"{kept} is there already")
        if trimmed(image, entries):
            log(f"{path.name}: trimmed already")
            return None
        if shutil.disk_usage(path.parent).free < after + SPARE:
            raise OSError(f"{gb(after + SPARE)} of free space needed on {path.resolve().anchor}")
        log(f"{path.name} ({disc.where}): {gb(before)} -> {gb(after)}, copying ...")
        try:
            digests = xiso.write(image, entries, temporary)
            log("  checking every file ...")
            check(temporary, entries, digests)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    if again:
        temporary.replace(path)
        log(f"  done: {len(entries)} files the same; the original is still {kept}")
        return kept
    backup.mkdir(parents=True, exist_ok=True)
    shutil.move(path, kept)
    try:
        temporary.replace(path)
    except OSError:
        shutil.move(kept, path)
        temporary.unlink(missing_ok=True)
        raise
    log(f"  done: {len(entries)} files the same as on the original, which is now {kept}")
    return kept


def _yes(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _is_forza(path: Path) -> bool:
    disc = forza_roster.identify(path)
    if disc.game is None:
        print(f"{path.name}: {disc.where}; skipped")
    return disc.game is not None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("images", nargs="*", type=Path, help="disc images (default: assets/*.iso)")
    parser.add_argument("--backup", type=Path, help="where the originals go (default: `originals` beside each image)")
    parser.add_argument(
        "--unused-cars", action="store_true", help="also leave out the cars no build takes from these discs"
    )
    parser.add_argument("--yes", action="store_true", help="don't ask before trimming (the originals are kept)")
    parser.add_argument(
        "--delete-originals", action="store_true", help="ask at the end whether to delete the originals"
    )
    args = parser.parse_args(argv)
    images = [p for p in args.images or forza_roster.default_images() if _is_forza(p)]
    drop: frozenset[tuple[str, str]] = frozenset()
    if args.unused_cars or not args.yes:
        try:
            unused = unused_cars(images)
        except (OSError, ValueError) as error:
            print(f"The unused cars stay: {error}")
            unused = frozenset()
        if unused and not args.unused_cars:
            print(
                f"{len(unused)} cars on these discs are never used: another disc has the version that is built. Without them the discs only work"
                "\ntogether, and a later release that wants one of them needs the original again."
            )
        if unused and (args.unused_cars or _yes("Leave these cars out too?")):
            drop = unused
    todo, before, after = [], 0, 0
    for path in images:
        gone = frozenset(p for iso, p in drop if Path(iso) == path)
        with contextlib.closing(xiso.XIso(path)) as image:
            entries = wanted(image, gone)
            done, size, new = trimmed(image, entries), path.stat().st_size, size_after(entries)
        if done:
            print(f"{path.name}: trimmed already")
            continue
        print(
            f"{path.name} ({forza_roster.identify(path).where}): {gb(size)} -> {gb(new)}"
            + (f", {len(gone)} cars less" if gone else "")
        )
        todo.append((path, gone))
        before, after = before + size, after + new
    if not todo:
        print("No disc image to make smaller.")
        return 0
    print(f"\nTogether {gb(before)} -> {gb(after)}. The cars come out the same, but a trimmed image can't be played.")
    if not args.yes and not _yes("Make the smaller images? The originals are kept."):
        return 0
    kept, failed = [], 0
    for path, gone in todo:
        try:
            original = trim(path, args.backup or path.parent / "originals", drop=gone)
        except (OSError, ValueError) as error:
            print(f"{path.name}: {error}; the original stays as it was")
            failed += 1
            continue
        if original is not None:
            kept.append(original)
    if kept and (args.delete_originals or not args.yes):
        print("\nThe originals still take their space:\n" + "\n".join(f"  {p}" for p in kept))
        if _yes(f"DELETE these {len(kept)} originals for good? Say no if you have no other copy."):
            for original in kept:
                original.unlink()
            print("deleted")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

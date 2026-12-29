"""Smaller Forza disc images: the same .iso with what the converter reads, without the tracks, the music, the videos and the disc's filler.

    uv run dsff iso_trim                       every image in assets/, a question before each step
    uv run dsff iso_trim <image.iso> --yes     no questions; the original is kept

The trimmed image takes the original's name, so nothing else changes. The original goes to the backup folder (default: `originals` beside
the image, --backup) and is only deleted when the user answers so (--delete-originals): a trimmed image can't be played, and it may be the
only copy. Before the original moves, every file of the new image is read back and compared.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import re
import shutil
import sys
from pathlib import Path

from dsfforza.build import forza_roster
from dsfforza.formats import xiso

# What no part of the converter reads. All else stays, also what is not known: the cars, wheels, engine sounds (audio/cars), the databases, strings,
# shaders, menu textures (the makers' logos) and fonts, default.xex (it says which disc this is) and the second discs' content packs.
LEFT_OUT = re.compile(
    r"\$systemupdate/|media/tracks/|media/audio/(radio|music|disc2music|vo|tracks|ui)/|media/ui/videos/", re.IGNORECASE
)
SPARE = 1 << 30  # bytes left free on the drive


def wanted(image: xiso.XIso) -> list[xiso.FileEntry]:
    return [e for e in image.files() if not e.is_dir and not LEFT_OUT.match(e.path)]


def trimmed(image: xiso.XIso) -> bool:
    """Nothing to leave out: no such files, and no filler (the partition alone)."""
    return image.format == "xiso" and not any(LEFT_OUT.match(e.path) for e in image.files() if not e.is_dir)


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


def trim(path: Path, backup: Path, log=print) -> Path | None:
    """Puts a trimmed image in the place of `path` and the original into `backup`; the original's new path, None when there is nothing to gain."""
    disc = forza_roster.identify(path)
    if disc.game is None:
        log(f"{path.name}: {disc.where}; left as it is")
        return None
    before = path.stat().st_size
    temporary, kept = path.with_name(path.name + ".trimming"), backup / path.name
    if kept.exists():
        raise FileExistsError(f"{kept} is there already")
    with contextlib.closing(xiso.XIso(path)) as image:
        entries = wanted(image)
        after = size_after(entries)
        if trimmed(image):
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("images", nargs="*", type=Path, help="disc images (default: assets/*.iso)")
    parser.add_argument("--backup", type=Path, help="where the originals go (default: `originals` beside each image)")
    parser.add_argument("--yes", action="store_true", help="don't ask before trimming (the originals are kept)")
    parser.add_argument(
        "--delete-originals", action="store_true", help="ask at the end whether to delete the originals"
    )
    args = parser.parse_args(argv)
    todo, before, after = [], 0, 0
    for path in args.images or forza_roster.default_images():
        disc = forza_roster.identify(path)
        if disc.game is None:
            print(f"{path.name}: {disc.where}; skipped")
            continue
        with contextlib.closing(xiso.XIso(path)) as image:
            done, size, new = trimmed(image), path.stat().st_size, size_after(wanted(image))
        if done:
            print(f"{path.name} ({disc.where}): trimmed already")
            continue
        print(f"{path.name} ({disc.where}): {gb(size)} -> {gb(new)}")
        todo.append(path)
        before, after = before + size, after + new
    if not todo:
        print("No disc image to make smaller.")
        return 0
    print(f"\nTogether {gb(before)} -> {gb(after)}. The cars come out the same, but a trimmed image can't be played.")
    if not args.yes and not _yes("Make the smaller images? The originals are kept."):
        return 0
    kept, failed = [], 0
    for path in todo:
        try:
            original = trim(path, args.backup or path.parent / "originals")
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

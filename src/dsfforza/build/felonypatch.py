"""The Felony Rework patches (game-mods/felony-rework/patches) applied to the game's own Felony Rework install.

Felony Rework is a third-party mod this repository does not contain: the game must already have it (the original,
unchanged release). `apply` changes only the files the patches name, after copying each to
`<game>/dsfcars-backup/felony-patches/<same path>`; `restore` puts them back. A pure-Python unified-diff reader, so
the player needs no git. `Mod` names the mod the functions work on: Felony Rework, or another one (menupatch). Line endings of the game's files are kept (the patches carry LF; the game's files are CRLF).

    uv run dsff install --police --felony-patches     # through the installer
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

PATCHES = Path(__file__).resolve().parents[3] / "game-mods" / "felony-rework" / "patches"
BACKUP = Path("dsfcars-backup") / "felony-patches"
MARKER = Path("Common") / "UserLuaScripts" / "felonyrework" / "felonybackupmanager.lua"  # Felony Rework is installed
SEARCH = 400  # lines a hunk may sit away from where its header says (an edited file shifts)

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class PatchError(Exception):
    pass


@dataclass(frozen=True)
class Mod:
    """A third-party mod this fork patches in the game folder."""

    name: str
    option: str  # the installer's option that patches it
    patches: Path  # the folder with its *.patch
    backup: Path  # where its original files go, under the game folder
    marker: Path  # the file that says it is installed


FELONY = Mod("Felony Rework", "--felony-patches", PATCHES, BACKUP, MARKER)


@dataclass
class Hunk:
    start: int  # 1-based line in the old file
    new_start: int = 0  # ...and in the new file
    old: list[str] = field(default_factory=list)
    new: list[str] = field(default_factory=list)


@dataclass
class FilePatch:
    path: str  # relative to the game folder, '/' separated
    hunks: list[Hunk]


def parse(text: str) -> FilePatch:
    path, hunks, hunk = None, [], None
    rows = text.replace("\r\n", "\n").split("\n")
    if rows and rows[-1] == "":
        rows.pop()  # the newline that ends the file
    for raw in rows:
        if raw.startswith("+++ "):
            path = raw[4:].strip().split("\t")[0]
            path = path[2:] if path.startswith("b/") else path
        elif m := HUNK.match(raw):
            hunk = Hunk(int(m.group(1)), int(m.group(3)))
            hunks.append(hunk)
        elif hunk is not None and raw[:1] in (" ", "-", "+"):
            if raw[0] != "+":
                hunk.old.append(raw[1:])
            if raw[0] != "-":
                hunk.new.append(raw[1:])
        elif raw.startswith("\\"):  # "\ No newline at end of file"
            continue
        elif hunk is not None and raw == "":
            hunk.old.append("")  # a blank context line whose space was stripped
            hunk.new.append("")
    if not path or not hunks:
        raise PatchError("not a unified diff")
    return FilePatch(path, hunks)


def _find(lines: list[str], old: list[str], at: int) -> int | None:
    """Where `old` sits in `lines` (trailing whitespace ignored), nearest to line index `at`; None if nowhere."""
    if not old:
        return min(at, len(lines))
    want = [x.rstrip() for x in old]
    for distance in range(SEARCH + 1):
        for i in {at - distance, at + distance}:
            if 0 <= i <= len(lines) - len(want) and [x.rstrip() for x in lines[i : i + len(want)]] == want:
                return i
    return None


def _apply_hunks(lines: list[str], hunks: list[Hunk], reverse: bool = False) -> list[str] | None:
    out, shift = list(lines), 0
    # forward: top to bottom, with the lines the earlier hunks added; reverse: bottom to top, where the new file's
    # own line numbers are still right
    for h in reversed(hunks) if reverse else hunks:
        old, new = (h.new, h.old) if reverse else (h.old, h.new)
        i = _find(out, old, (h.new_start if reverse else h.start) - 1 + (0 if reverse else shift))
        if i is None:
            return None
        out[i : i + len(old)] = new
        shift += len(new) - len(old)
    return out


def _read(path: Path) -> tuple[list[str], str]:
    data = path.read_bytes().decode("utf-8", errors="surrogateescape")
    eol = "\r\n" if "\r\n" in data else "\n"
    lines = data.replace("\r\n", "\n").split("\n")
    return lines, eol


def _write(path: Path, lines: list[str], eol: str) -> None:
    path.write_bytes(eol.join(lines).encode("utf-8", errors="surrogateescape"))


def patches(folder: Path) -> list[FilePatch]:
    return [parse(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.patch"))]


def _same(a: list[str], b: list[str]) -> bool:
    return len(a) == len(b) and all(x.rstrip() == y.rstrip() for x, y in zip(a, b, strict=True))


def _original(game: Path, fp: FilePatch, mod: Mod) -> list[str] | None:
    """The original release's lines of a patched file: the installer's backup (the first install's copy), else the
    game's file when it is the original, else the game's file with this patch taken back off it; None when none of
    them is (a file edited by hand, or another release of the mod). With the backup, a file an older version of
    the patches changed is patched again from the original, so a new release's patches replace the old ones."""
    backup = game / mod.backup / fp.path
    if backup.is_file():
        lines, _ = _read(backup)
        if _apply_hunks(lines, fp.hunks) is not None:
            return lines
    lines, _ = _read(game / fp.path)
    if _apply_hunks(lines, fp.hunks) is not None:
        return lines
    return _apply_hunks(lines, fp.hunks, reverse=True)


def state(game: Path, mod: Mod = FELONY) -> dict[str, str]:
    """{file: 'applied' | 'ready' | 'missing' | 'changed'}: whether the game's file is the patched one, can be patched
    (from the original: the backup, or the file itself), or the file is not there / not known."""
    result = {}
    for fp in patches(mod.patches):
        target = game / fp.path
        if not target.is_file():
            result[fp.path] = "missing"
            continue
        original = _original(game, fp, mod)
        if original is None:
            result[fp.path] = "changed"
        elif _same(_read(target)[0], _apply_hunks(original, fp.hunks)):
            result[fp.path] = "applied"
        else:
            result[fp.path] = "ready"
    return result


def problems(game: Path, mod: Mod = FELONY) -> list[str]:
    """What stops the patches: the mod not installed, or a file it patches changed by hand."""
    if not (game / mod.marker).is_file():
        return [
            f"{mod.name} is not installed ({game / mod.marker} is missing): {mod.option} patches the original "
            f"mod, which this fork does not include. Install the {mod.name} release first."
        ]
    found = []
    for path, st in state(game, mod).items():
        if st == "missing":
            found.append(f"{game / path} is missing: it is not the {mod.name} release the patches are for.")
        elif st == "changed":
            found.append(
                f"{game / path} is not the original {mod.name} file (edited, or another version): "
                "put the original back, or apply that patch by hand."
            )
    return found


def apply(game: Path, mod: Mod = FELONY) -> list[str]:
    """Patch the game's files of the mod from their originals; returns the files changed (one already patched with
    these patches is left alone; one patched with an older version is patched again). The original is kept in the
    backup (made from the file with the patch taken off when the game was patched without the installer). Raises
    PatchError, with nothing changed, when a file does not fit."""
    if found := problems(game, mod):
        raise PatchError("\n".join(found))
    done = []
    for fp in patches(mod.patches):
        target = game / fp.path
        lines, eol = _read(target)
        original = _original(game, fp, mod)
        backup = game / mod.backup / fp.path
        if not backup.is_file():  # the original (the first install's copy, or rebuilt): --uninstall puts it back
            backup.parent.mkdir(parents=True, exist_ok=True)
            _write(backup, original, eol)
        patched = _apply_hunks(original, fp.hunks)
        if _same(lines, patched):
            continue
        _write(target, patched, eol)
        done.append(fp.path)
    return done


def restore(game: Path, mod: Mod = FELONY) -> list[str]:
    """Put the original files back from the backups (--uninstall); returns the files restored."""
    root = game / mod.backup
    if not root.is_dir():
        return []
    restored = []
    for backup in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = backup.relative_to(root)
        shutil.copy2(backup, game / rel)
        restored.append(rel.as_posix())
    shutil.rmtree(root)
    return restored

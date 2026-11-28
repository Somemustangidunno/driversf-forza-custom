"""The Felony Rework patches (game-mods/felony-rework/patches) applied to the game's own Felony Rework install.

Felony Rework is a third-party mod this repository does not contain: the game must already have it (the original,
unchanged release). `apply` changes only the files the patches name, after copying each to
`<game>/dsfcars-backup/felony-patches/<same path>`; `restore` puts them back. A pure-Python unified-diff reader, so
the player needs no git. Line endings of the game's files are kept (the patches carry LF; the game's files are CRLF).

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


def patches(folder: Path = PATCHES) -> list[FilePatch]:
    return [parse(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.patch"))]


def state(game: Path, folder: Path = PATCHES) -> dict[str, str]:
    """{file: 'applied' | 'ready' | 'missing' | 'changed'}: whether each patch is on the game's file, can be applied
    to it, or the file is not there / is not the release the patch is for."""
    result = {}
    for fp in patches(folder):
        target = game / fp.path
        if not target.is_file():
            result[fp.path] = "missing"
            continue
        lines, _ = _read(target)
        if _apply_hunks(lines, fp.hunks, reverse=True) is not None:
            result[fp.path] = "applied"
        elif _apply_hunks(lines, fp.hunks) is not None:
            result[fp.path] = "ready"
        else:
            result[fp.path] = "changed"
    return result


def problems(game: Path, folder: Path = PATCHES) -> list[str]:
    """What stops --felony-patches: Felony Rework not installed, or a file it patches changed by hand."""
    if not (game / MARKER).is_file():
        return [
            f"Felony Rework is not installed ({game / MARKER} is missing): --felony-patches patches the original "
            "mod, which this fork does not include. Install the Felony Rework release first."
        ]
    found = []
    for path, st in state(game, folder).items():
        if st == "missing":
            found.append(f"{game / path} is missing: it is not the Felony Rework release the patches are for.")
        elif st == "changed":
            found.append(
                f"{game / path} is not the original Felony Rework file (edited, or another version): "
                "put the original back, or apply that patch by hand."
            )
    return found


def apply(game: Path, folder: Path = PATCHES) -> list[str]:
    """Patch the game's Felony Rework files; returns the files changed (an applied one is left alone). Raises
    PatchError, with nothing changed, when a file does not fit."""
    if found := problems(game, folder):
        raise PatchError("\n".join(found))
    done = []
    for fp in patches(folder):
        target = game / fp.path
        lines, eol = _read(target)
        if _apply_hunks(lines, fp.hunks, reverse=True) is not None:
            continue  # already applied
        backup = game / BACKUP / fp.path
        if not backup.exists():  # the first install's copy is the original; a later run keeps it
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup)
        _write(target, _apply_hunks(lines, fp.hunks), eol)
        done.append(fp.path)
    return done


def restore(game: Path) -> list[str]:
    """Put the original files back from the backups (--uninstall); returns the files restored."""
    root = game / BACKUP
    if not root.is_dir():
        return []
    restored = []
    for backup in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = backup.relative_to(root)
        shutil.copy2(backup, game / rel)
        restored.append(rel.as_posix())
    shutil.rmtree(root)
    return restored

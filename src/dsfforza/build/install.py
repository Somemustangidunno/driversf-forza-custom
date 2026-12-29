"""`dsff install`: build every Forza car and install it into Driver: San Francisco, in one command.

    uv run dsff install                     # check, prepare, plugin, build, pack, install
    uv run dsff install --fh4 GAME_ROOT --fh4-db SQLITE --car MAZ_RX7_97 --build-only
    uv run dsff install --build-only        # stop after the build (out/build)
    uv run dsff install --install-only      # install out/build (or --build DIR) as it is
    uv run dsff install --list my.txt       # other cars (--car NAME, repeatable, also works)
    uv run dsff install --status            # what is installed
    uv run dsff install --uninstall         # put the game back
    uv run dsff install --report            # a zip for a bug report (src/dsfforza/build/report.py)

Stages, each skipped when there is nothing to do:

1. preflight: DSF_GAME_DIR (or --game) is Driver: San Francisco 1.04, with its vanilla
   vehicle archive when building (the build reads it), the Forza disc images are there
   (assets/*.iso or --iso), there is disk space, and for an install: the game isn't
   running, an ASI loader is there or can be downloaded (DriverNGHook and VC++ x86 are
   only needed with an older plugin without lua.bootstrap), and another mod's
   bootstrap.lua is replaced only with --force.
2. prepare: src/dsfforza/game/game_data.py prepare, when its files under out/ are
   missing or older than the game's scripts.
3. plugin: out/asi/dsfcars.asi (tools/asi). Kept when out/asi/dsfcars.build.json
   says it was built from the current tools/asi sources, else built with
   tools/asi/build.ps1 -Test when Visual Studio Build Tools are installed, else a
   prebuilt one is used as it is. Every install needs it: its [archive] packages loads
   the cars.
4. build: src/dsfforza/build/port_batch.py build with --gui --wide-glyphs --id-policy
   asi --root-limit 3003 --packages --no-archive (tools/batches/all.txt by default, then the cars of the FM4
   DLC packs under assets/: --fm4-dlc-cars; --no-fm4-dlc leaves them out) into out/build.new, reusing
   every car the last build (out/build), an interrupted one (out/build.partial) or
   --reuse DIR made under the same builder version (the release, or the git commit), with
   the same options, ID and own source (its disc or DLC pack by identity;
   src/dsfforza/build/builder_version.py), so a re-run only converts new or changed cars.
   Without any of those, the earlier build under out/ with the most cars is used. When the build finishes, out/build.new becomes out/build.
5. pack: the merge plan (no merged dngvehicles.sp: only the in-game tests use it), lint,
   garage pictures and HUD badges, and one car package per car (<build>/packages/*.dsfcar).
6. install: the save folder (Documents/Ubisoft/Driver San Francisco/reloaded/savegames)
   is copied to out/save-backups/<time>/, then install_ops installs DriverNGHook, the
   plugin, the profile switch (--no-write-profile leaves it out) and the build's car
   packages in-process through the car manager (src/dsfforza/build/car_manager.py),
   beside the game's files: no game file is replaced. An earlier dsfforza install is
   replaced; a merged one (up to v0.1.8) moves to packages on the same IDs.

The terminal shows the stages, a per-car progress bar and the cars each worker is
converting; everything the tools print goes to out/logs/install-<time>.log.
Builds run at Idle priority; with out/gentle at most two workers.
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import datetime
import hashlib
import json
import os
import re
import shutil
import sqlite3
import statistics
import struct
import subprocess
import sys
import tempfile
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from dsfforza import REPO, _accel
from dsfforza.build import (
    car_compression,
    felonypatch,
    fh4_install,
    gentle,
    install_ops,
    menupatch,
    patchlog,
    speedpatch,
    wheelcontrols,
)
from dsfforza.build.install_display import (
    GIB,
    MIB,
    CarFailure,
    LiveReporter,
    Reporter,
    Summary,
    make_reporter,
    pack_done_detail,
    pack_text,
    rel,
    size_text,
)
from dsfforza.build.install_ops import (
    ASI_LOADER_NAMES,
    RECORD_FOLDERS,
    VANILLA_ARCHIVE_SHA256,
    VANILLA_FILES,
    VC_REDIST_URL,
    InstallError,
    InstallOptions,
    find_asi_loader,
    game_running,
    installed,
    package_problem,
    read_install_record,
    running_processes,
    sha256,
    vc_runtime_x86,
)

# --- constants ------------------------------------------------------------------------------

EXE_TIMESTAMP = 0x4EC0D92B  # Driver.exe 1.04 (tools/asi/src/patch.cpp's exe check)
EXE_IMAGE_SIZE = 0x019C0000
EXE_TEXT = (".text", 0x00001000, 0x009C7171)  # its first section: name, VirtualAddress, VirtualSize
ASI_SOURCE = REPO / "tools" / "asi"
ASI_OUT = REPO / "out" / "asi" / "dsfcars.asi"
BUNDLED_ASI = REPO / "plugin" / "dsfcars.asi"  # in a release zip (src/dsfforza/build/package.py)
ACCEL_SOURCE = REPO / "tools" / "accel"
ACCEL_OUT = REPO / "out" / "accel" / "dsff_accel.dll"
BUNDLED_ACCEL = REPO / "plugin" / "dsff_accel.dll"  # in a release zip (src/dsfforza/build/package.py)
DEFAULT_LIST = REPO / "tools" / "batches" / "all.txt"
FM3_LIST = (
    REPO / "tools" / "batches" / "fm3.txt"
)  # --fm3-ultimate: the Forza Motorsport 3 Ultimate Collection's cars FM4 doesn't have
DEFAULT_OUT = REPO / "out" / "build"
LOG_DIR = REPO / "out" / "logs"
SAVE_BACKUPS = REPO / "out" / "save-backups"
FULL_SPEED_JOBS = 10  # --full-speed
ASI_ROOT_LIMIT = 3003  # every base ID below 1000 (3 entries each) plus SSIC, DMWK, BINF
VS_INSTALLER = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer")
VCVARS_DEFAULT = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars32.bat")

__all__ = [
    "ASI_LOADER_NAMES",
    "RECORD_FOLDERS",
    "VANILLA_ARCHIVE_SHA256",
    "VANILLA_FILES",
    "VC_REDIST_URL",
    "find_asi_loader",
    "game_running",
    "installed",
    "package_problem",
    "read_install_record",
    "running_processes",
    "sha256",
    "vc_runtime_x86",
]


class StageError(Exception):
    """A stage that can't go on: `message` says what is wrong, `hint` what to do."""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint


RELEASES_URL = "https://github.com/xob0t/driversf-forza/releases"


def missing_plugin_error(repo: Path) -> StageError:
    """No plugin\\dsfcars.asi and no git checkout. A release zip has a VERSION file
    (src/dsfforza/build/package.py), so without one this is GitHub's source zip
    ("Code > Download ZIP"), which has no plugin. With one, the release's plugin is
    missing from the unzipped folder."""
    asi = BUNDLED_ASI.relative_to(REPO)
    if not (repo / "VERSION").is_file():
        return StageError(
            "This folder is GitHub's source code download (Code > Download ZIP), not a release: it has no dsfcars.asi.",
            f"Download driversf-forza-<version>.zip from the Assets list on {RELEASES_URL}, unzip it, "
            "and run install.cmd there.",
        )
    return StageError(
        f"This release copy has no dsfcars.asi ({asi}), though the release zip holds it.",
        "Unzip the whole release zip again. If the file is still missing, check your antivirus's "
        "quarantine for dsfcars.asi. Or pass --asi FILE.",
    )


# --- small probes (each replaceable in tests) -------------------------------------------------


def exe_build(path: Path) -> tuple[int, int] | None:
    """(PE TimeDateStamp, SizeOfImage) of an exe, or None when it isn't a PE file."""
    try:
        with Path(path).open("rb") as handle:
            data = handle.read(4096)
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe : pe + 4] != b"PE\0\0":
            return None
        stamp = struct.unpack_from("<I", data, pe + 8)[0]
        size = struct.unpack_from("<I", data, pe + 24 + 56)[0]  # OptionalHeader.SizeOfImage
    except (OSError, struct.error):
        return None
    return stamp, size


def exe_text(path: Path) -> tuple[str, int, int] | None:
    """(Name, VirtualAddress, VirtualSize) of an exe's first section, or None."""
    try:
        with Path(path).open("rb") as handle:
            data = handle.read(4096)
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe : pe + 4] != b"PE\0\0" or struct.unpack_from("<H", data, pe + 6)[0] == 0:
            return None
        section = pe + 24 + struct.unpack_from("<H", data, pe + 20)[0]  # after the optional header
        name = data[section : section + 8].rstrip(b"\0").decode("latin-1")
        size, va = struct.unpack_from("<II", data, section + 8)
    except (OSError, struct.error):
        return None
    return name, va, size


def exe_problem(path: Path) -> str | None:
    """Why dsfcars.asi would leave this Driver.exe unpatched, or None: the same checks as
    tools/asi/src/patch.cpp's dsf_exe_ok (PE timestamp, image size, the first section)."""
    build = exe_build(path)
    if build is None:
        return "not a Windows program file"
    if build != (EXE_TIMESTAMP, EXE_IMAGE_SIZE):
        return f"not version 1.04 (PE timestamp {build[0]:#x}, image size {build[1]:#x})"
    text = exe_text(path)
    if text != EXE_TEXT:
        found = f"{text[0]!r} at {text[1]:#x}, {text[2]:#x} bytes" if text else "none"
        return (
            "a 1.04 build with a different code section than the 1.04 release "
            f"(first section {found}; the release has '.text' at {EXE_TEXT[1]:#x}, {EXE_TEXT[2]:#x} bytes)"
        )
    return None


def documents_dir() -> Path:
    """The user's Documents folder (wherever Windows has it, OneDrive included)."""
    if os.name == "nt":
        try:
            from ctypes import wintypes

            class Guid(ctypes.Structure):
                _fields_ = [
                    ("a", wintypes.DWORD),
                    ("b", wintypes.WORD),
                    ("c", wintypes.WORD),
                    ("d", ctypes.c_ubyte * 8),
                ]

            documents = Guid(  # FOLDERID_Documents
                0xFDD39AD0, 0x238F, 0x46AF, (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7)
            )
            path = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(documents), 0, None, ctypes.byref(path)) == 0:
                try:
                    return Path(path.value)
                finally:
                    ctypes.windll.ole32.CoTaskMemFree(path)
        except (OSError, AttributeError):
            pass
    return Path.home() / "Documents"


def default_save_dir() -> Path:
    """The game's save folder: Documents/Ubisoft/Driver San Francisco/reloaded/savegames."""
    return documents_dir() / "Ubisoft" / "Driver San Francisco" / "reloaded" / "savegames"


def free_bytes(path: Path) -> int:
    """Free space on the drive of `path` (its first existing parent)."""
    path = Path(path).resolve()
    while not path.exists() and path.parent != path:
        path = path.parent
    return shutil.disk_usage(path).free


def drive_of(path: Path) -> str:
    """The drive a path is on (its anchor, lower case), to add up the space needed per
    drive."""
    return Path(path).resolve().anchor.lower()


@dataclass
class Probes:
    """What preflight asks the machine; tests swap in their own."""

    running: object = game_running
    vc_runtime: object = vc_runtime_x86
    free: object = free_bytes
    loader: object = find_asi_loader


# --- selection, jobs, reuse ---------------------------------------------------------------------


def default_jobs(cpus: int | None, *, gentle_on: bool, ram: int | None = None) -> int:
    """port_batch.default_jobs (a worker per logical CPU, WORKER_RAM each), and at most
    gentle.CORES while out/gentle is there."""
    from dsfforza.build import port_batch

    jobs = port_batch.default_jobs(cpus or 1, ram)
    return min(jobs, gentle.CORES) if gentle_on else jobs


def dlc_preflight(packages: list, use: str = "build") -> list[str]:
    """Preflight lines for the FM4 DLC packages found under assets/ (forza_roster.dlc_packages,
    identified by their STFS headers). `use`: "build" (their cars are built with the default
    list: port_batch --fm4-dlc-cars), "named" (--list/--car: only the cars named), "off"
    (--no-fm4-dlc)."""
    from dsfforza.build import forza_roster

    found, notes = forza_roster.package_summary(packages)
    if not found:
        return notes
    how = {
        "build": "their cars are built too (--no-fm4-dlc leaves them out)",
        "named": "only the cars --list/--car names are built",
        "off": "left out (--no-fm4-dlc)",
    }[use]
    games = {g: sum(p.game == g for p in packages) for g in ("FM4", "FH1")}
    per_game = ", ".join(f"{g} {n}" for g, n in games.items() if n)
    return [f"Forza DLC packs: {len(found)} ({per_game}): {', '.join(found)}; {how}", *notes]


def count_cars(lists: list[Path], cars: list[str]) -> int:
    """Cars a --list/--car selection names (port_batch.read_list's format)."""
    from dsfforza.build.port_batch import read_list

    names = {c.partition("@")[0].lower() for c in cars}
    for path in lists:
        names |= {media.lower() for media, _ in read_list(path)}
    return len(names)


def built_cars(build: Path) -> int:
    """How many cars a build has with their job (work/*.job.json and the chunk), which
    --reuse can take when the reuse rule holds (builder_version)."""
    work = Path(build) / "work"
    if not work.is_dir():
        return 0
    return sum(1 for job in work.glob("*.job.json") if job.with_name(job.name[: -len(".job.json")] + ".chnk").exists())


def earlier_build(out_root: Path, exclude: list[Path]) -> Path | None:
    """The build under out/ (a folder with work/*.job.json and a batch-report.json) with
    the most built cars, the newest of those, for a first `dsff install` on a machine
    that built by hand."""
    skip = {Path(p).resolve() for p in exclude}
    best, best_key = None, (0, 0.0)
    if not Path(out_root).is_dir():
        return None
    for folder in Path(out_root).iterdir():
        report = folder / "batch-report.json"
        if not folder.is_dir() or folder.resolve() in skip or not report.is_file():
            continue
        key = (built_cars(folder), report.stat().st_mtime)
        if key[0] and key > best_key:
            best, best_key = folder, key
    return best


@dataclass
class BuildDirs:
    """A dsff install build's folders: the finished build, this run's staging folder and an
    interrupted run's."""

    out: Path  # the finished build (out/build)
    staging: Path  # this run's (out/build.new)
    partial: Path  # an interrupted run's (out/build.partial)

    @classmethod
    def of(cls, out: Path) -> BuildDirs:
        """The folders around the finished build `out` (out/build: out/build.new,
        out/build.partial)."""
        out = Path(out)
        return cls(out, out.with_name(out.name + ".new"), out.with_name(out.name + ".partial"))


def reuse_sources(dirs: BuildDirs, extra: list[Path], *, no_reuse: bool, discover: bool = True) -> list[Path]:
    """The builds port_batch --reuse may copy cars from, in order: the last finished build,
    an interrupted one, the ones named with --reuse, else the biggest earlier build under out/."""
    if no_reuse:
        return []
    sources = [d for d in (dirs.out, dirs.partial) if (d / "work").is_dir()]
    sources += [Path(e) for e in extra if Path(e).resolve() not in {s.resolve() for s in sources}]
    if not sources and discover:
        found = earlier_build(dirs.out.parent, [dirs.out, dirs.staging, dirs.partial])
        if found is not None:
            sources.append(found)
    return sources


def start_staging(dirs: BuildDirs, discard: bool = False) -> str | None:
    """Before a build: an out/build.new left by an interrupted run becomes out/build.partial
    (reused from, deleted after the next finished build). Returns a note or None.
    discard (a full rebuild, --no-reuse): the interrupted build and an earlier partial one are deleted, not kept."""
    if discard:
        for left in (dirs.staging, dirs.partial):
            if left.exists():
                shutil.rmtree(left, ignore_errors=True)
        return None
    if not dirs.staging.exists():
        return None
    if not (dirs.staging / "work").is_dir():
        shutil.rmtree(dirs.staging)
        return None
    if dirs.partial.exists():
        shutil.rmtree(dirs.partial)
    dirs.staging.rename(dirs.partial)
    return f"continuing an interrupted build ({built_cars(dirs.partial)} cars kept in {dirs.partial.name})"


def _rebase_path(path: Path, old_root: Path, new_root: Path) -> Path | None:
    """If `path` lies under `old_root`, return its counterpart under `new_root`."""
    try:
        rel = path.relative_to(old_root)
    except ValueError:
        real_path = Path(os.path.realpath(path))
        real_old = Path(os.path.realpath(old_root))
        try:
            Path(os.path.normcase(str(real_path))).relative_to(os.path.normcase(str(real_old)))
        except ValueError:
            return None
        rel = Path(*real_path.parts[len(real_old.parts) :])
    base = Path(os.path.realpath(new_root)) if path.is_absolute() else new_root
    return base / rel


def _rewrite_promoted_plan(dirs: BuildDirs) -> None:
    """Rewrite chunk paths in `dngvehicles.plan.json` from `dirs.staging` to `dirs.out` (#939)."""
    from dsfforza.build import _fs, port_batch

    plan_path = dirs.out / port_batch.MERGE_PLAN
    if not plan_path.is_file():
        return
    try:
        data = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    cars = data.get("cars")
    if not isinstance(cars, list):
        return
    changed = False
    for car in cars:
        if not isinstance(car, dict) or not isinstance(car.get("chunk"), str):
            continue
        rebased = _rebase_path(Path(car["chunk"]), dirs.staging, dirs.out)
        if rebased is not None:
            car["chunk"] = str(rebased)
            changed = True
    if changed:
        _fs.write_atomic(plan_path, json.dumps(data, indent=1) + "\n")


def promote(dirs: BuildDirs) -> Path:
    """After a finished build: out/build.new becomes out/build (the old one and an
    interrupted one are deleted; their reused files are hard links in the new one).
    Returns the folder the build is in (out/build.new when the rename is refused)."""
    old = dirs.out.with_name(dirs.out.name + ".old")
    if old.exists():
        shutil.rmtree(old)
    try:
        if dirs.out.exists():
            dirs.out.rename(old)
        dirs.staging.rename(dirs.out)
    except OSError:
        if old.exists() and not dirs.out.exists():
            old.rename(dirs.out)
        return dirs.staging
    _rewrite_promoted_plan(dirs)
    shutil.rmtree(old, ignore_errors=True)
    if dirs.partial.exists():
        shutil.rmtree(dirs.partial, ignore_errors=True)
    return dirs.out


def space_needed(cars: int, *, reusing: bool, compression: str = car_compression.DEFAULT) -> tuple[int, int]:
    """(bytes on the build drive, bytes on the game drive) for a package build (--no-archive).

    The 721-car projection in research/spool-limits.md averages 17.63 MiB for
    the three uncompressed reads and 0.27 MiB for the other package files.
    With DSFZ DEFLATE compression (default), the 25-car survey averages 3.1 MiB
    for car.sp plus 0.27 MiB for images (round up to 4 MiB); with compression
    off, round up to 18 MiB. Build costs include 1 MiB/car for GUI, pack and
    reports, plus 18 MiB for fresh uncompressed work files and 20 MiB for sound
    and extraction (2.9 + 13.9 + 2.2 + 0.7 MiB/car in earlier full builds).
    The fixed allowances cover the vanilla GUI base and game support files.
    """
    compressed = car_compression.normalize_mode(compression) != "off"
    package = (4 if compressed else 18) * MIB
    work = 18 * MIB
    fresh = 0 if reusing else work + 20 * MIB
    build = GIB // 10 + cars * (package + MIB + fresh)
    game = GIB // 5 + cars * package
    return build, game


# --- stage decisions -------------------------------------------------------------------------------


def prepare_status(game: Path, out_root: Path, games: set[str] | None = None) -> tuple[bool, bool, str]:
    """(run game_data prepare, with --force, why) from the files it writes under out/.
    `games` ({"FH1", "FM4"}, those with a disc among the images): a game whose disc isn't
    there has no database to write, so its missing one doesn't count."""
    package = Path(game) / "media" / "ScriptsLuaScripts.fchunk"
    for variant in ("LuaScripts", "LuaScripts.copy"):
        target = Path(out_root) / "lua-src" / variant / "vehiclestats" / "vehiclestats.lua"
        if not target.is_file():
            return True, False, f"{target.relative_to(out_root).as_posix()} missing"
        if package.is_file() and package.stat().st_mtime > target.stat().st_mtime:
            return True, True, "the game's scripts are newer than vehiclestats.lua"
    for name in ("fh1", "fm4"):
        db = Path(out_root) / "db" / f"{name}_gamedb.slt"
        cached = Path(out_root) / "cache" / name / "gamedb.slt"
        if not db.is_file():
            if games is not None and name.upper() not in games:
                continue
            return True, False, f"db/{db.name} missing"
        if cached.is_file() and cached.stat().st_size != db.stat().st_size:
            return True, False, f"db/{db.name} differs from the cache"
    return False, False, "up to date"


def asi_sources_digest(source: Path = ASI_SOURCE) -> str:
    """The plugin's sources (tools/asi/src, build.ps1, dsfcars.ini), line ends ignored."""
    digest = hashlib.sha256()
    files = sorted(p for p in (Path(source) / "src").rglob("*") if p.is_file())
    files += [Path(source) / "build.ps1", Path(source) / "dsfcars.ini"]
    for path in files:
        if not path.is_file():
            continue
        digest.update(path.relative_to(source).as_posix().encode() + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def stamp_path(asi: Path) -> Path:
    """dsfcars.build.json beside a plugin: the sources digest and the file hash it was built
    from."""
    return Path(asi).with_name("dsfcars.build.json")


def plugin_state(asi: Path, digest: str) -> str:
    """missing, current (stamp matches the sources and the file), stale, or unverified (no stamp)."""
    asi = Path(asi)
    if not asi.is_file():
        return "missing"
    try:
        stamp = json.loads(stamp_path(asi).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "unverified"
    if stamp.get("sources") == digest and stamp.get("sha256") == sha256(asi):
        return "current"
    return "stale"


def plugin_action(state: str, *, vs: bool, rebuild: bool = False) -> str:
    """keep (current), build, use (as it is, unverified), or missing (nothing to install)."""
    if rebuild:
        return "build" if vs else "missing"
    if state == "current":
        return "keep"
    if vs:
        return "build"
    return "missing" if state == "missing" else "use"


def accel_sources_digest(source: Path | None = None) -> str:
    """The native accelerator's sources (tools/accel/src, build.ps1), line ends ignored."""
    return _accel.sources_digest(ACCEL_SOURCE if source is None else source)


def accel_stamp_path(dll: Path) -> Path:
    """dsff_accel.build.json beside the accelerator DLL: sources digest, file hash and ABI."""
    return _accel.stamp_path(dll)


def accel_state(dll: Path, digest: str | None = None, *, abi_ok: bool | None = None) -> str:
    """missing, invalid (ABI/stamp error), current, stale, or unverified (no stamp)."""
    return _accel.stamp_state(dll, digest, abi_ok=abi_ok)


def find_vcvars() -> Path | None:
    """vcvars32.bat of Visual Studio (Build Tools) 2022 with the C++ tools, or None."""
    if VCVARS_DEFAULT.is_file():
        return VCVARS_DEFAULT
    vswhere = VS_INSTALLER / "vswhere.exe"
    if not vswhere.is_file():
        return None
    try:
        text = subprocess.run(
            [str(vswhere), "-latest", "-products", "*", "-property", "installationPath"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    for line in text.splitlines():
        candidate = Path(line.strip()) / "VC" / "Auxiliary" / "Build" / "vcvars32.bat"
        if candidate.is_file():
            return candidate
    return None


def hook_source(path: Path) -> bool:
    """--hook-archive is usable: an archive file, or a folder holding plugins/DriverNGHook.asi."""
    return path.is_file() or (path / "plugins" / "DriverNGHook.asi").is_file()


GUI_FILES = ("gui.sp", "Fonts.fchunk", "hud.lua")  # gui_assets: pictures, glyphs, the codes that use them


def gui_problem(build: Path) -> str | None:
    """Why `build`'s gui/ doesn't go with its cars, or None. Without gui/ (built without
    --gui, or its GUI step failed) the build's merged archive, as the in-game tests run it
    (tools/wsb/guest/run-test.ps1), has no hud.lua for its cars, and with one made for
    other cars (another build's gui/) the HUD would show their names. dsff report shows it."""
    gui = Path(build) / "gui"
    missing = [name for name in GUI_FILES if not (gui / name).is_file()]
    if missing:
        why = ""
        try:
            report = json.loads((Path(build) / "batch-report.json").read_text(encoding="utf-8"))
            error = (report.get("timings_s") or {}).get("gui_error")
            why = f" (its GUI step failed: {error})" if error else ""
        except (OSError, ValueError, AttributeError):
            pass
        return (
            f"{build} has no {', '.join('gui/' + m for m in missing)}{why}: it was built without --gui or its "
            "GUI step failed, so the cars would have no garage pictures, badges or nameplates of their own"
        )
    try:
        cars = json.loads((Path(build) / "dngvehicles.json").read_text(encoding="utf-8"))["cars"]
        want = {int(c["spool_id"]): str(c["media"]) for c in cars}
    except (OSError, ValueError, KeyError, TypeError):
        return None  # the install checks the manifest itself
    have: dict[int, str | None] = {}
    for line in (gui / "hud.lua").read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"\s*\[(\d+)\]\s*=\s*\{(.*)\}", line)
        if m:
            picture = re.search(r'Picture1\s*=\s*"([^"]*)"', m.group(2))
            have[int(m.group(1))] = picture.group(1) if picture else None
    absent = sorted(i for i in want if i not in have)
    other = sorted(
        i
        for i, media in want.items()
        if (have.get(i) or "").startswith("dsfforza_") and have[i] != f"dsfforza_{media.lower()}"
    )
    if absent or other:
        parts = []
        if absent:
            parts.append(f"no hud.lua entry for {len(absent)} cars (IDs {', '.join(map(str, absent[:8]))})")
        if other:
            i = other[0]
            parts.append(f"{len(other)} hud.lua entries are for other cars (ID {i}: {have[i][9:]}, not {want[i]})")
        return f"{build}/gui doesn't match its cars: {'; '.join(parts)}. It is another build's gui/"
    return None


# --- the log -----------------------------------------------------------------------------


@contextlib.contextmanager
def to_log(log_path: Path):
    """Point stdout and stderr (the file descriptors, so child processes too) at the log
    file; yields (a text stream to the terminal, its fd)."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    sys.stdout.flush()
    sys.stderr.flush()
    log = log_path.open("a", encoding="utf-8", buffering=1, errors="replace")
    term_fd = os.dup(1)
    err_fd = os.dup(2)
    term = open(term_fd, "w", encoding="utf-8", errors="replace", buffering=1, closefd=False)  # noqa: SIM115
    saved = sys.stdout, sys.stderr
    os.dup2(log.fileno(), 1)
    os.dup2(log.fileno(), 2)
    sys.stdout = sys.stderr = log
    try:
        yield term, term_fd
    finally:
        with contextlib.suppress(OSError, ValueError):
            log.flush()
            term.flush()
        os.dup2(term_fd, 1)
        os.dup2(err_fd, 2)
        sys.stdout, sys.stderr = saved
        os.close(term_fd)
        os.close(err_fd)
        log.close()


# --- the run -------------------------------------------------------------------------------------------


def log(text: str) -> None:
    """A line for the log file (stdout points there while a run is on)."""
    print(f"[dsff install {datetime.datetime.now():%H:%M:%S}] {text}", flush=True)


@dataclass
class Run:
    """One dsff install run: its arguments, display and probes, what preflight found (the
    game, the disc images, the vanilla archive, the install record) and what the stages
    made."""

    args: argparse.Namespace
    reporter: Reporter
    probes: Probes = field(default_factory=Probes)
    game: Path | None = None
    isos: list = field(default_factory=list)
    fh4_selection: fh4_install.Selection | None = None
    vanilla_archive: Path | None = None
    record: dict | None = None
    plugin: Path | None = None
    build_dir: Path | None = None
    summary: Summary = field(default_factory=Summary)

    @property
    def building(self) -> bool:
        """Whether this run builds (not --install-only)."""
        return not self.args.install_only

    @property
    def installing(self) -> bool:
        """Whether this run installs (not --build-only)."""
        return not self.args.build_only

    # 1. preflight ------------------------------------------------------------------------------

    def preflight(self) -> str:
        """Stage 1: what the run needs is there (the game, its vanilla archive, the disc
        images and car lists for a build, the install's prerequisites, disk space). Returns
        the stage's detail; a StageError lists every problem found."""
        game = self.find_game()
        self.game = game
        problems, info = self.check_game(game)
        cars = None
        if self.building:
            found, notes, cars = self.check_build_inputs()
            problems += found
            info += notes
        if self.installing:
            problems += self.install_checks()
            if self.args.felony_patches:
                problems += felonypatch.problems(game)
            if self.args.uncap_speed:
                problems += speedpatch.problems(game)
        found, notes = self.check_space(cars if cars is not None else len(self.installed_cars()))
        problems += found
        info += notes
        if problems:
            raise StageError("\n".join(f"- {p}" for p in problems))
        if self.building:
            info += self.check_accel()
        return ", ".join(info)

    def check_accel(self, repo: Path | None = None) -> list[str]:
        """Check native accelerator availability and stamp integrity without building it."""
        root = REPO if repo is None else Path(repo)
        st = _accel.status()
        if st.state == "disabled":
            log(_accel.describe(st, repo=root))
            return []
        if st.active and repo is not None and st.path is not None:
            st_kind, st_detail = _accel.check_stamp(st.path, repo=root, abi_ok=True)
            if st_kind in ("stale", "invalid"):
                st = _accel.AccelStatus(
                    state="stale",
                    path=st.path,
                    abi=st.abi,
                    expected_abi=st.expected_abi,
                    detail=st_detail,
                    stamp=st_kind,
                )
        if st.active:
            log(_accel.describe(st, repo=root))
            return [f"accel ABI v{st.abi}"]
        msg = _accel.warning(st, repo=root)
        if msg:
            body = msg.removeprefix("WARNING: ")
            self.reporter.note(body, "warn")
            log(msg)
            self.summary.notes.append(body)
        return [f"accel ABI v{st.abi} (stale)"] if st.state == "stale" else []

    def find_game(self) -> Path:
        """The game folder: --game, else DSF_GAME_DIR; a StageError when unset or without Driver.exe."""
        args = self.args
        game = args.game or (Path(os.environ["DSF_GAME_DIR"]) if os.environ.get("DSF_GAME_DIR") else None)
        if game is None:
            raise StageError(
                "DSF_GAME_DIR is not set.",
                "Set it to the Driver: San Francisco folder (the one with Driver.exe), e.g. "
                "$env:DSF_GAME_DIR = 'D:\\Games\\Driver San Francisco' (setx DSF_GAME_DIR ... keeps it), or pass --game.",
            )
        game = Path(game)
        if not (game / "Driver.exe").is_file():
            raise StageError(f"No Driver.exe in {game}.", "DSF_GAME_DIR (or --game) must be the game folder.")
        return game

    def check_game(self, game: Path) -> tuple[list[str], list[str]]:
        """(problems, info) of the game folder: Driver.exe is the 1.04 release dsfcars.asi
        patches, and the vehicle archive is vanilla when building (the build reads it).
        Reads the install record and finds the vanilla archive (self.record,
        self.vanilla_archive)."""
        problems, info = [], []
        if problem := exe_problem(game / "Driver.exe"):
            problems.append(
                f"{game / 'Driver.exe'} is {problem}. dsfcars.asi patches only the 1.04 release's "
                "Driver.exe and leaves any other unpatched, and the game then crashes while loading "
                "the cars. Install the game's 1.04 update, or restore the Driver.exe it installed."
            )
        from dsfforza.game import game_paths

        self.record = read_install_record(game)
        self.vanilla_archive = game_paths.vanilla(game / "Install" / "dngvehicles.sp", quiet=True)
        if not self.vanilla_archive.is_file():
            problems.append(f"{game / 'Install' / 'dngvehicles.sp'} is missing.")
        elif sha256(self.vanilla_archive) != VANILLA_ARCHIVE_SHA256:
            if not self.building:  # the cars install beside the archive: another mod's can stay
                info.append("archive not vanilla (another mod's: kept)")
            else:  # the build reads the vanilla archive
                problems.append(
                    f"{self.vanilla_archive} is not the vanilla 1.04 vehicle archive (another mod?). "
                    "Restore the original (Steam/Uplay: verify files) and run again."
                )
        else:
            info.append("DSF 1.04")
        return problems, info

    def check_build_inputs(self) -> tuple[list[str], list[str], int]:
        if not (self.args.fh4 or self.args.fh4_db):
            return self.check_disc_inputs()
        try:
            self.fh4_selection = fh4_install.select(self.args)
        except (ValueError, OSError, sqlite3.Error) as exc:
            return [str(exc)], [], 0
        selection = self.fh4_selection
        notes = [f"FH4 ({len(selection.names)} archives)"]
        if selection.disc_names == []:
            return [], notes, len(selection.names)
        problems, info, count = self.check_disc_inputs()
        return problems, notes + info, (count + len(selection.names) if selection.discover else count)

    def check_disc_inputs(self) -> tuple[list[str], list[str], int]:
        """(problems, info, how many cars the build names at most) of a build's inputs: the
        Forza disc images (self.isos; each identified by its content), the FM4 DLC packs and
        the car lists."""
        from dsfforza.build import forza_roster

        args, problems, info = self.args, [], []
        self.isos = [Path(p) for p in (args.iso or forza_roster.default_images())]
        missing = [p for p in self.isos if not p.is_file()]
        if not self.isos:
            problems.append(
                "No Forza disc images: put the FH1 and FM4 (disc 1 and 2) .iso files in "
                f"{REPO / 'assets'}, or pass --iso FILE for each."
            )
        elif missing:
            problems.append(f"Disc image not found: {', '.join(map(str, missing))}")
        else:
            # Each image by its content (default.xex), whatever it is called.
            discs = forza_roster.identify_all(self.isos)
            found, notes = forza_roster.disc_summary(discs)
            if not found:
                problems.append(
                    "None of the disc images is a Forza Horizon or Forza Motorsport 4 disc: "
                    + "; ".join(f"{d.path.name}: {d.error}" for d in discs)
                )
            else:
                info.append("discs " + " + ".join(found))
                info += notes
            if getattr(args, "fm3_ultimate", False):
                fm3 = {d.disc for d in discs if d.game == "FM3"}
                if not {1, 2} <= fm3:
                    problems.append(
                        "--fm3-ultimate needs both discs of Forza Motorsport 3 Ultimate Collection (the Play Disc and the Content "
                        f"Install Disc) in {REPO / 'assets'}; found {', '.join(f'disc {n}' for n in sorted(fm3)) or 'none'}. The "
                        "Ultimate Collection (Ultimate Edition) is the one whose cars the list was made from."
                    )
        info += dlc_preflight(forza_roster.dlc_packages(), self.dlc_use())
        lists = self.lists()
        gone = [p for p in lists if not Path(p).is_file()]
        if gone:
            problems.append(f"Car list not found: {', '.join(map(str, gone))}")
        # the DLC list in full: an upper bound when some packs are missing (for the disk space)
        from dsfforza.build.port_batch import DLC_LIST

        dlc = [DLC_LIST] if self.dlc_cars() else []
        return problems, info, count_cars([p for p in lists if p not in gone] + dlc, args.car or [])

    def check_space(self, cars: int) -> tuple[list[str], list[str]]:
        """(problems, info) of the disk space for `cars` cars (space_needed): the build
        folder's drive and the game's, added up when they are one drive."""
        args, problems, info = self.args, [], []
        reusing = bool(reuse_sources(BuildDirs.of(args.out), args.reuse or [], no_reuse=args.no_reuse))
        need_build, need_game = space_needed(
            cars,
            reusing=reusing and self.fh4_selection is None,
            compression=getattr(args, "car_compression", car_compression.DEFAULT),
        )
        needs: dict[str, tuple[Path, int]] = {}
        if self.building:
            needs[drive_of(args.out)] = (args.out, need_build)
        if self.installing:
            path, n = needs.get(drive_of(self.game), (self.game, 0))
            needs[drive_of(self.game)] = (path, n + need_game)
        for path, need in needs.values():
            free = self.probes.free(path)
            if free < need:
                problems.append(
                    f"Not enough disk space on {Path(path).resolve().anchor}: about {size_text(need)} needed, "
                    f"{size_text(free)} free."
                )
            else:
                info.append(f"{size_text(free)} free on {Path(path).resolve().anchor.rstrip(chr(92))}")
        return problems, info

    def lists(self) -> list[Path]:
        """The car lists the build gets: --list, else the default list unless --car names
        the cars."""
        if self.args.list:
            return list(self.args.list)
        return [] if self.args.car else [DEFAULT_LIST]  # (--fm3-ultimate's cars: a build of their own, build_fm3)

    def roster_isos(self) -> list[Path]:
        """The disc images the roster is built from. Not FM3's (build_fm3 has them) unless --list/--car name
        the cars: a disc's car goes before a DLC pack's, so FM3's older Porsches would take the place of the FM4 pack's."""
        from dsfforza.build import forza_roster

        if self.args.list or self.args.car:
            return self.isos
        return [d.path for d in forza_roster.identify_all(self.isos) if d.game not in forza_roster.OPTIONAL_GAMES]

    def dlc_use(self) -> str:
        """How the FM4 DLC packs found are used: "off" (--no-fm4-dlc), "named" (--list/--car
        pick the cars) or "build" (the default list, plus the packs' cars)."""
        if getattr(self.args, "no_fm4_dlc", False):
            return "off"
        return "named" if self.args.list or self.args.car else "build"

    def dlc_cars(self) -> bool:
        """Whether the build adds the DLC packs' cars (port_batch --fm4-dlc-cars)."""
        from dsfforza.build import fm4_dlc

        return self.dlc_use() == "build" and bool(fm4_dlc.packages())

    def installed_cars(self) -> list:
        """The cars of the build that would be installed (its manifest's), [] when there is
        none."""
        try:
            build = self.args.build or self.args.out
            return json.loads((Path(build) / "dngvehicles.json").read_text(encoding="utf-8"))["cars"]
        except (OSError, ValueError, KeyError):
            return []

    def plugin_will_bootstrap(self) -> bool:
        """Whether the dsfcars.asi this run will install advertises `lua.bootstrap`."""
        args = self.args
        if args.asi:
            return install_ops.plugin_has_lua_bootstrap(Path(args.asi))
        if BUNDLED_ASI.is_file() and not args.rebuild_plugin:
            return install_ops.plugin_has_lua_bootstrap(BUNDLED_ASI)
        if (REPO / ".git").exists():
            if not args.rebuild_plugin and ASI_OUT.is_file() and find_vcvars() is None:
                return install_ops.plugin_has_lua_bootstrap(ASI_OUT)
            return True
        return install_ops.plugin_has_lua_bootstrap(ASI_OUT)

    def install_checks(self) -> list[str]:
        """Install prerequisites checked up front before an hour of building."""
        args, game, problems = self.args, self.game, []
        if self.probes.running(game):
            problems.append("Driver.exe is running from the game folder: close the game first.")
        ours = installed(self.record)
        if not args.skip_hook:
            from dsfforza.build import thirdparty

            has_bootstrap = self.plugin_will_bootstrap()
            third_party_hook = self.game_has_hook()
            if has_bootstrap:
                if third_party_hook and not self.probes.vc_runtime():
                    note = (
                        "A pre-existing plugins\\DriverNGHook.asi was found, which needs the Microsoft Visual C++ "
                        f"2015-2022 Redistributable, x86 (32-bit): {VC_REDIST_URL}"
                    )
                    self.reporter.note(note, "warn")
                    log(f"WARNING: {note}")
                    self.summary.notes.append(note)
            else:
                if not self.probes.vc_runtime():
                    problems.append(
                        "DriverNGHook needs the Microsoft Visual C++ 2015-2022 Redistributable, x86 (32-bit): "
                        f"{VC_REDIST_URL}"
                    )
                if args.hook_archive and not hook_source(Path(args.hook_archive)):
                    problems.append(
                        f"--hook-archive {args.hook_archive}: no such file, nor a folder with plugins\\DriverNGHook.asi in it."
                    )
                hook = third_party_hook or args.hook_archive or thirdparty.ready("dnghook")
                if not hook and args.no_download:
                    tool = thirdparty.TOOLS["dnghook"]
                    problems.append(
                        f"DriverNGHook {tool.version} is needed: download {tool.url} and pass --hook-archive FILE "
                        "(or leave out --no-download)."
                    )
            loader = self.game_has_loader() or args.asi_loader or thirdparty.ready("asi-loader")
            if not loader and args.no_download:
                problems.append(
                    f"No ASI loader in the game folder: download {thirdparty.TOOLS['asi-loader'].url} and pass "
                    "--asi-loader FILE (or leave out --no-download)."
                )
        if not ours and not args.force:
            bootstrap = game / "Common" / "UserLuaScripts" / "bootstrap.lua"
            ours_lua = REPO / "tools" / "game" / "lua" / "player" / "bootstrap.lua"
            if bootstrap.is_file() and sha256(bootstrap) != sha256(ours_lua):
                problems.append(
                    "Common\\UserLuaScripts\\bootstrap.lua belongs to another mod. Add --force to replace it: it is "
                    "backed up and put back by --uninstall, and ours runs it first, so that mod still loads."
                )
        return problems

    # 2. prepare ------------------------------------------------------------------------------------

    def prepare(self) -> tuple[str, str]:
        """game_data prepare when needed, and vgmstream (Forza's engine sound) when missing."""
        from dsfforza.build import thirdparty
        from dsfforza.build.forza_roster import game_discs

        needed, force, why = prepare_status(self.game, REPO / "out", set(game_discs(self.isos)))
        done = []
        if needed:
            from dsfforza.game import game_data

            log(f"game_data prepare ({why})")
            self.reporter.stage("prepare", "running", f"game data ({why})")
            game_data.prepare(self.game, self.isos, log=lambda t: log(f"prepare: {t}"), force=force)
            done.append(f"game data written ({why})")
        tool = thirdparty.TOOLS["vgmstream"]
        if not thirdparty.ready("vgmstream"):
            if self.args.no_download:
                self.summary.notes.append(
                    f"vgmstream is not in {thirdparty.TOOLS_DL} (--no-download): the cars keep their host's engine sound"
                )
            else:
                self.reporter.stage("prepare", "running", f"downloading {tool.title} {tool.version}")
                try:
                    thirdparty.fetch("vgmstream", log=log)
                except thirdparty.DownloadError as error:
                    raise StageError(str(error), "Check the internet connection, or run with --no-download.") from error
                done.append(f"{tool.title} {tool.version} downloaded")
        if not done:
            return "skipped", "game data and tools up to date"
        return "done", "; ".join(done)

    # 3. plugin ----------------------------------------------------------------------------------------

    def plugin_stage(self) -> tuple[str, str]:
        """Stage 3: the dsfcars.asi to install: --asi, the release's, or out/asi's, kept,
        used as it is or built (plugin_action)."""
        args = self.args
        if args.asi:
            if not Path(args.asi).is_file():
                raise StageError(f"--asi {args.asi}: no such file.")
            self.plugin = Path(args.asi)
            return "done", f"{self.plugin} (--asi)"
        if not self.installing:
            return "skipped", "not needed for the build"
        if BUNDLED_ASI.is_file() and not args.rebuild_plugin:
            self.plugin = BUNDLED_ASI
            return "skipped", f"{rel(BUNDLED_ASI)} (comes with this release)"
        if not (REPO / ".git").exists() and not args.rebuild_plugin:
            raise missing_plugin_error(REPO)
        digest = asi_sources_digest()
        state = plugin_state(ASI_OUT, digest)
        vcvars = find_vcvars()
        action = plugin_action(state, vs=vcvars is not None, rebuild=args.rebuild_plugin)
        log(f"plugin: {state}, Visual Studio {'found' if vcvars else 'not found'} -> {action}")
        if action == "keep":
            self.plugin = ASI_OUT
            return "skipped", f"{rel(ASI_OUT)} is up to date"
        if action == "use":
            self.plugin = ASI_OUT
            self.summary.notes.append(
                f"{rel(ASI_OUT)} could not be checked against tools/asi ({state}); Visual Studio Build Tools "
                "would rebuild it."
            )
            return "done", f"{rel(ASI_OUT)} (prebuilt, {state}: no Visual Studio to rebuild it)"
        if action == "missing":
            raise StageError(
                "dsfcars.asi is needed (its [archive] packages loads the cars), and it can't be built here: "
                "Visual Studio 2022 Build Tools with the C++ workload were not found.",
                "Install them (winget install Microsoft.VisualStudio.2022.BuildTools --override "
                '"--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"), or copy a '
                f"built dsfcars.asi to {ASI_OUT.parent}, or pass --asi FILE.",
            )
        self.build_plugin(vcvars)
        self.plugin = ASI_OUT
        return "done", f"built {rel(ASI_OUT)} and tested it against Driver.exe"

    def build_plugin(self, vcvars: Path) -> None:
        """Build and test dsfcars.asi (tools/asi/build.ps1 -Test with vcvars32.bat), then
        stamp what it was built from."""
        env = {**os.environ, "DSF_GAME_DIR": str(self.game)}
        env["PATH"] = str(VS_INSTALLER) + os.pathsep + env.get("PATH", "")
        command = powershell_script(ASI_SOURCE / "build.ps1", "-VcVars", str(vcvars), "-Test")
        log("plugin: " + " ".join(command))
        result = subprocess.run(command, env=env, cwd=str(REPO), check=False)
        if result.returncode != 0 or not ASI_OUT.is_file():
            raise StageError(
                f"tools\\asi\\build.ps1 -Test failed (exit code {result.returncode}).",
                f"See the log ({self.summary.log}); run .\\tools\\asi\\build.ps1 -Test by hand for details.",
            )
        stamp_path(ASI_OUT).write_text(
            json.dumps({"sources": asi_sources_digest(), "sha256": sha256(ASI_OUT)}, indent=1) + "\n", encoding="utf-8"
        )

    # 4-5. build and pack -------------------------------------------------------------------------------

    def build(self) -> None:
        """Stages 4 and 5: port_batch build into out/build.new with the install's settings,
        reusing the earlier builds' cars, then out/build.new becomes out/build."""
        args = self.args
        dirs = BuildDirs.of(args.out)
        note = start_staging(dirs, args.no_reuse)
        if note:
            self.reporter.note(note)
        sources = reuse_sources(dirs, args.reuse or [], no_reuse=args.no_reuse)  # (before this build is promoted)
        os.environ["DSF_GAME_DIR"] = str(self.game)
        selection = self.fh4_selection
        if selection is None or not selection.names:
            self.build_discs(dirs, [])
        else:
            try:
                names = fh4_install.build(selection, dirs.staging / "fh4", args, self.reporter)
                mixed = selection.disc_names != []
                if mixed:
                    self.reporter.fh4_converted = len(names)
                    self.build_discs(dirs, names)
                fh4_install.publish(dirs.staging, mixed=mixed)
            except (OSError, ValueError, InstallError, sqlite3.Error) as exc:
                raise StageError(f"FH4 build failed: {exc}", f"See {dirs.staging / 'fh4'}") from exc
        self.build_dir = promote(dirs)
        # the SFPD fork: the build's patch level (patchlog.py, from the builds it reused), then the police cars and the
        # variants, builds of their own
        if args.patch_log:  # exactly those logs: the level rises as far as they run on from the build's own
            patchlog.write_level(self.build_dir, patchlog.level_after(self.build_level(sources), args.patch_log))
        elif args.update_cars is None or not [n for item in args.update_cars for n in item.split(",") if n.strip()]:
            patchlog.write_level(self.build_dir, patchlog.latest())  # every patch log so far is in this build
        if self.build_dir != dirs.out:
            self.summary.notes.append(f"{dirs.out} could not be replaced (in use?); this build is in {self.build_dir}")
        self.read_report(self.build_dir)
        if args.police:
            self.build_police()
        if getattr(args, "super_snakes", False):
            self.build_variants()
        if getattr(args, "fm3_ultimate", False):
            self.build_fm3()
        if getattr(args, "gallardos", False) or self.had_gallardos():
            self.build_gallardos()
        if getattr(args, "hot_pursuit", False) or self.had_hot_pursuit():
            self.build_hot_pursuit()

    def build_discs(self, dirs: BuildDirs, exclude: list[str]) -> None:
        from dsfforza.build import port_batch
        from dsfforza.game import game_paths

        args = self.args
        sources = reuse_sources(dirs, args.reuse or [], no_reuse=args.no_reuse)
        hint = None
        if sources:
            self.reporter.stage("build", "running", "reusing cars from " + ", ".join(rel(s) for s in sources))
            hint = seconds_per_car(sources[0])
        argv = self.port_batch_argv(dirs.staging, sources)
        for name in exclude:
            argv += ["--exclude", name]
        build_args = port_batch.build_parser().parse_args(argv)
        build_args.dsf = game_paths.vanilla(build_args.dsf, quiet=True)
        build_args.progress = self.reporter.event
        self.reporter.tracker.seconds_hint = hint
        log("port_batch " + " ".join(argv))
        try:
            port_batch.cmd_build(build_args)
        except SystemExit as error:
            raise StageError(
                f"The build stopped: {error.code}",
                f"The cars built so far are kept in {dirs.staging} and reused by the next run.",
            ) from error

    def port_batch_argv(self, staging: Path, sources: list[Path]) -> list[str]:
        """port_batch build's command line for this run: into `staging`, the cars of the lists
        (and the FM4 DLC packs' unless --no-fm4-dlc) and --car, reusing `sources`."""
        args = self.args
        # The car packages (--packages, <build>/packages/*.dsfcar) get their IDs from the car manager
        # at install and never read a merged dngvehicles.sp (--no-archive skips writing the ~3.4 GiB
        # archive; port_batch build writes it for in-game tests). --id-policy asi, --root-limit and
        # --wide-glyphs still govern build IDs (car-store reuse with --roster), root-limit checks and
        # GUI assets.
        argv = [
            "build",
            "--out",
            str(staging),
            "--dsf",
            str(self.vanilla_archive),
            "--gui",
            "--packages",
            "--no-archive",
        ]
        argv += ["--id-policy", "asi", "--root-limit", str(ASI_ROOT_LIMIT), "--wide-glyphs"]
        argv += ["--car-compression", getattr(args, "car_compression", car_compression.DEFAULT)]
        named = self.fh4_selection.disc_names if self.fh4_selection else None
        if named is None:
            for path in self.lists():
                argv += ["--list", str(path)]
        if self.dlc_use() == "off":
            argv += ["--no-fm4-dlc"]
        elif self.dlc_cars():
            argv += ["--fm4-dlc-cars"]  # the FM4 DLC packs' cars, after the list (new IDs)
        for car in (args.car or []) if named is None else named:
            argv += ["--car", car]
        for iso in self.roster_isos():
            argv += ["--iso", str(iso)]
        if args.no_reuse:
            argv.append("--no-store")
        for source in sources:
            argv += ["--reuse", str(source)]
        if (
            args.no_reuse
        ):  # a full rebuild: no earlier build and not the car store (every car any build converted) either
            argv += ["--no-store"]
        argv += ["--jobs", str(args.jobs), "--verify-reuse", str(args.verify_reuse if sources else 0)]
        if args.update_cars is not None:
            if not sources:
                raise StageError("--update-cars needs an earlier build to keep the cars of (out/build or --reuse DIR).")
            # the code changed, the cars did not: reuse every car as it is, rebuild the named ones
            names = sorted({n.strip().lower() for item in args.update_cars for n in item.split(",") if n.strip()})
            # --patch-log: exactly those logs' cars; no names: the logs above the build's level (build/patchlog.py)
            if args.patch_log:
                names = sorted({*names, *patchlog.cars_of(args.patch_log)})
            elif not names:
                names = patchlog.cars_since(self.build_level(sources))
            argv += ["--trust-code", "--rebuild-where", f"media.lower() in {names!r}" if names else "False"]
        # A reused car that comes out different when built again doesn't stop a player's build:
        # its fresh copy is used and its build's other cars are converted again.
        argv += ["--verify-mismatch", "rebuild"]
        if args.verify_pack:
            argv += ["--verify-pack"]
        return argv

    def police_dir(self) -> Path:
        """The police build's folder, beside the main build (out/build-police)."""
        return Path(self.args.out).parent / (Path(self.args.out).name + "-police")

    def build_police(self) -> None:
        """--police: the SFPD versions of the cars tools/batches/police.txt lists, built as police.<game>.<media>
        packages (port_batch build --police) into their own folder; the install hands them to the car manager
        after the main packages, so the build's own packages stay one per car. FM3's discs are read too (the 2003 SRT4 is in no other game): the
        list pins the Porsches they also have to FM4."""
        from dsfforza.build import port_batch
        from dsfforza.game import game_paths

        args = self.args
        dirs = BuildDirs.of(self.police_dir())
        start_staging(dirs, args.no_reuse)
        sources = reuse_sources(dirs, [], no_reuse=args.no_reuse)
        self.reporter.stage("build", "running", "police cars" + (" (reusing the earlier build)" if sources else ""))
        argv = [
            "build",
            "--out",
            str(dirs.staging),
            "--dsf",
            str(self.vanilla_archive),
            "--gui",
            "--packages",
            "--police",
        ]
        argv += ["--id-policy", "asi", "--root-limit", str(ASI_ROOT_LIMIT), "--wide-glyphs"]
        argv += [
            "--list",
            str(port_batch.POLICE_LIST),
        ]  # the DLC packs are read for the cars it names (the Porsche pack's 911 GT2, 997 Turbo and Cayenne are in them)
        for iso in self.isos:
            argv += ["--iso", str(iso)]
        for source in sources:
            argv += ["--reuse", str(source)]
        if args.no_reuse:
            argv += ["--no-store"]
        argv += ["--jobs", str(args.jobs), "--verify-reuse", "0", "--verify-mismatch", "rebuild"]
        if (
            args.update_cars is not None and sources
        ):  # an update: the police cars the patch logs name, the others as they are
            names = (
                patchlog.police_of(args.patch_log)
                if args.patch_log
                else patchlog.police_of(since=self.build_level(sources))
            )
            argv += ["--trust-code", "--rebuild-where", f"media.lower() in {names!r}" if names else "False"]
        build_args = port_batch.build_parser().parse_args(argv)
        build_args.dsf = game_paths.vanilla(build_args.dsf, quiet=True)
        build_args.progress = self.reporter.event
        os.environ["DSF_GAME_DIR"] = str(self.game)
        log("port_batch " + " ".join(argv))
        try:
            port_batch.cmd_build(build_args)
        except SystemExit as error:
            raise StageError(
                f"The police build stopped: {error.code}",
                f"The cars built so far are kept in {dirs.staging} and reused by the next run.",
            ) from error
        self.police_build = promote(dirs)

    def gallardos_dir(self) -> Path:
        """The two custom Gallardos' build folder, beside the main build (out/build-gallardos)."""
        return Path(self.args.out).parent / (Path(self.args.out).name + "-gallardos")

    def had_gallardos(self) -> bool:
        """The game has them (forza.dsf.*): an install replaces every car, so they are built and put back."""
        return self.game is not None and any((self.game / "dsfcars" / "cars").glob("forza.dsf.*"))

    def build_gallardos(self) -> None:
        """--gallardos: the LP 560-4 and the LP 550-2 Valentino Balboni, made from the game's own LP 560-4 (dsfforza.custom.gallardo). A
        failure leaves them out: the other cars are built."""
        from dsfforza.custom import gallardo
        from dsfforza.game import game_paths

        self.reporter.stage("build", "running", "the custom Gallardos")
        os.environ["DSF_GAME_DIR"] = str(self.game)
        try:
            gallardo.build(game_paths.vanilla(self.vanilla_archive, quiet=True), self.gallardos_dir(), log)
        except (
            OSError,
            ValueError,
            LookupError,
            sqlite3.Error,
            SystemExit,
        ) as error:  # (SystemExit: the car data without its disc)
            log(f"the custom Gallardos were not built: {error}")
            self.summary.notes.append(f"the custom Gallardos were not built: {error}")

    def hot_pursuit_dir(self) -> Path:
        """The Hot Pursuit cars' build folder, beside the main build (out/build-hp)."""
        return Path(self.args.out).parent / (Path(self.args.out).name + "-hp")

    def had_hot_pursuit(self) -> bool:
        return self.game is not None and any((self.game / "dsfcars" / "cars").glob("*.hp.*"))

    def build_hot_pursuit(self) -> None:
        """--hot-pursuit: the cars of the player's own Need for Speed: Hot Pursuit (2010) no Forza game here has (nfs_hp.CARS). A failure
        leaves them out: the other cars are built."""
        from dsfforza.build import fm4_dlc, nfs_hp
        from dsfforza.game import game_paths

        self.reporter.stage("build", "running", "the Hot Pursuit cars")
        os.environ["DSF_GAME_DIR"] = str(self.game)
        try:
            source, figures = nfs_hp.game_folder(), fm4_dlc.gamedb(self.isos, "FM4", REPO / "out" / "cache")
            if source is None:
                raise ValueError("Need for Speed: Hot Pursuit (2010) is not in a Steam library here")
            if figures is None:
                raise ValueError("their figures come from Forza Motorsport 4's car data: its discs are needed too")
            vanilla = game_paths.vanilla(self.vanilla_archive, quiet=True)
            for spec in nfs_hp.CARS.values():
                try:
                    nfs_hp.build(vanilla, self.hot_pursuit_dir(), source, figures, self.isos, [spec.media], log=log)
                except (
                    ValueError,
                    LookupError,
                    TypeError,
                ) as error:  # (the Porsches' figures are in one of FM4's DLC packs)
                    log(f"{spec.display} was not built: {error}")
                    self.summary.notes.append(f"{spec.display} was not built: {error}")
        except (OSError, ValueError, LookupError, sqlite3.Error, SystemExit) as error:
            log(f"the Hot Pursuit cars were not built: {error}")
            self.summary.notes.append(f"the Hot Pursuit cars were not built: {error}")

    def install_hot_pursuit(self, game: Path, *, wanted: bool, police: bool) -> str:
        """What the install's summary says of them. `police`: the game gets police cars, so theirs too."""
        from dsfforza.build import car_manager

        packages = sorted((self.hot_pursuit_dir() / "packages").glob("*.dsfcar"))
        packages = [p for p in packages if police or not p.name.startswith("police.")]
        if not wanted:
            return ""
        if not packages:
            log(f"install: no build of the Hot Pursuit cars: run `{command_name()} --hot-pursuit`")
            return " (the Hot Pursuit cars are NOT in: run it with --hot-pursuit)"
        self.reporter.stage("install", "running", "the Hot Pursuit cars, through the car manager")
        try:  # a failure here must not skip the Felony Rework patches and the speed uncap
            car_manager.main(["install", *map(str, packages), "--game", str(game)])
        except SystemExit as error:
            if error.code not in (None, 0):
                log(f"install: the Hot Pursuit cars were not installed: {error}")
                return f" (the Hot Pursuit cars NOT installed: {error})"
        self.drop_stand_ins(game)
        return f" and {len(packages)} Hot Pursuit cars"

    def menu_extras(self, game: Path) -> str:
        """--menu-extras, or a menu that has them (its list of cars is written anew). A menu that is not there or is another version is told and left."""
        if not self.args.menu_extras and not (game / menupatch.MENU.backup).is_dir():
            return ""
        self.reporter.stage("install", "running", "the mod menu's extras")
        try:
            changed = menupatch.apply(game)
        except (felonypatch.PatchError, OSError, SystemExit) as error:
            log(f"install: the mod menu's extras were not added: {error}")
            self.summary.notes.append(f"the mod menu's extras were not added: {error}")
            return " (the mod menu's extras NOT added)"
        log(f"install: mod menu: {'extras added' if changed else 'has the extras already'}")
        return " and the mod menu's extras" if changed else ""

    def author_controls(self, game: Path) -> str:
        """--author-controls: the mod author's G29 buttons and force feedback (wheelcontrols)."""
        if not getattr(self.args, "author_controls", False):
            return ""
        try:
            changed = wheelcontrols.apply(game)
        except (wheelcontrols.WheelControlsError, OSError) as error:
            log(f"install: the author's wheel controls were not set: {error}")
            self.summary.notes.append(f"the author's wheel controls were not set: {error}")
            return " (the author's wheel controls NOT set)"
        log(f"install: the author's G29 controls: {'set' if changed else 'set already'}")
        return " and the author's G29 controls" if changed else ""

    def drop_stand_ins(self, game: Path) -> None:
        """Hot Pursuit's Gallardos and Super Snake take the place of the ones made from the game's own Gallardo and Forza's GT500."""
        from dsfforza.build import car_manager

        cars = game / "dsfcars" / "cars"
        new = {d.name.split(".", 2)[2].lower() for d in cars.glob("forza.hp.*")}
        old = [d.name for kind in ("forza.dsf.*", "supersnake.*") for d in cars.glob(kind)]
        old = sorted(key for key in old if key.split(".", 2)[2].lower() in new)
        if old:
            car_manager.main(["remove", "--game", str(game), *old])

    def fm3_dir(self) -> Path:
        """The FM3 build's folder, beside the main build (out/build-fm3)."""
        return Path(self.args.out).parent / (Path(self.args.out).name + "-fm3")

    def build_fm3(self) -> None:
        """--fm3-ultimate: the Forza Motorsport 3 Ultimate Collection's cars (FM3_LIST) in a build of their own (forza.fm3.<media>
        packages), as the police cars are: each build gives its cars spool IDs below 1000 (port_batch.assign_ids), and the main
        roster with FH2's cars leaves too few for FM3's; the car manager gives every package its own installed ID."""
        from dsfforza.build import port_batch
        from dsfforza.game import game_paths

        args = self.args
        dirs = BuildDirs.of(self.fm3_dir())
        start_staging(dirs, args.no_reuse)
        sources = reuse_sources(dirs, [], no_reuse=args.no_reuse)
        self.reporter.stage("build", "running", "FM3 cars" + (" (reusing the earlier build)" if sources else ""))
        argv = ["build", "--out", str(dirs.staging), "--dsf", str(self.vanilla_archive), "--gui", "--packages"]
        argv += ["--id-policy", "asi", "--root-limit", str(ASI_ROOT_LIMIT), "--wide-glyphs", "--list", str(FM3_LIST)]
        for iso in self.isos:
            argv += ["--iso", str(iso)]
        for source in sources:
            argv += ["--reuse", str(source)]
        if args.no_reuse:
            argv += ["--no-store"]
        argv += ["--jobs", str(args.jobs), "--verify-reuse", "0", "--verify-mismatch", "rebuild"]
        if args.update_cars is not None and sources:  # an update: the cars named, as the main build picks them
            names = sorted({n.strip().lower() for item in args.update_cars for n in item.split(",") if n.strip()})
            if args.patch_log:
                names = sorted({*names, *patchlog.cars_of(args.patch_log)})
            elif not names:
                names = patchlog.cars_since(self.build_level(sources))
            argv += ["--trust-code", "--rebuild-where", f"media.lower() in {names!r}" if names else "False"]
        build_args = port_batch.build_parser().parse_args(argv)
        build_args.dsf = game_paths.vanilla(build_args.dsf, quiet=True)
        build_args.progress = self.reporter.event
        os.environ["DSF_GAME_DIR"] = str(self.game)
        log("port_batch " + " ".join(argv))
        try:
            port_batch.cmd_build(build_args)
        except SystemExit as error:
            raise StageError(
                f"The FM3 build stopped: {error.code}",
                f"The cars built so far are kept in {dirs.staging} and reused by the next run.",
            ) from error
        self.fm3_build = promote(dirs)

    def variant_dir(self, variant: str) -> Path:
        """A variant's build folder, beside the main build (out/build-supersnake, out/build-jack)."""
        return Path(self.args.out).parent / (Path(self.args.out).name + "-" + variant)

    def build_variants(self) -> None:
        """--super-snakes: the Shelby GT500 Super Snake and Jack Rourke's (convert/variants.py), each built from the GT500's files into a folder of its
        own as `<variant>.<game>.<media>` (port_batch build --variant); the install hands them to the car manager as garage cars."""
        from dsfforza.build import port_batch
        from dsfforza.convert import variants
        from dsfforza.game import game_paths

        args = self.args
        self.variant_builds = {}
        for variant in variants.VARIANTS.values():
            dirs = BuildDirs.of(self.variant_dir(variant.id))
            start_staging(dirs, args.no_reuse)
            sources = reuse_sources(dirs, [], no_reuse=args.no_reuse)
            self.reporter.stage("build", "running", variant.name + (" (reusing the earlier build)" if sources else ""))
            argv = [
                "build",
                "--out",
                str(dirs.staging),
                "--dsf",
                str(self.vanilla_archive),
                "--gui",
                "--packages",
                "--variant",
                variant.id,
            ]
            argv += [
                "--id-policy",
                "asi",
                "--root-limit",
                str(ASI_ROOT_LIMIT),
                "--wide-glyphs",
                "--car",
                variant.media + "@fm4",
            ]
            argv += [
                "--cache",
                str(self.variant_dir(variant.id) / "cache"),
            ]  # (its own extraction: a variant's wheels or files must not reach the civilian car's)
            for iso in self.isos:
                argv += ["--iso", str(iso)]
            for source in sources:
                argv += ["--reuse", str(source)]
            if args.no_reuse:
                argv += ["--no-store"]
            argv += ["--jobs", "1", "--verify-reuse", "0", "--verify-mismatch", "rebuild"]
            build_args = port_batch.build_parser().parse_args(argv)
            build_args.dsf = game_paths.vanilla(build_args.dsf, quiet=True)
            build_args.progress = self.reporter.event
            os.environ["DSF_GAME_DIR"] = str(self.game)
            log("port_batch " + " ".join(argv))
            try:
                port_batch.cmd_build(build_args)
            except SystemExit as error:
                raise StageError(
                    f"The {variant.name} build stopped: {error.code}",
                    f"The cars built so far are kept in {dirs.staging} and reused by the next run.",
                ) from error
            self.variant_builds[variant.id] = promote(dirs)

    def build_level(self, sources: list) -> int:
        """The patch level the cars an update keeps are at: --since-patch, else the lowest level the reused
        builds record (a build without a record is below every patch log: 0)."""
        if self.args.since_patch is not None:
            return self.args.since_patch
        return min((patchlog.read_level(s) or 0 for s in sources), default=0)

    def read_report(self, build: Path) -> None:
        """The summary's cars, failures and notes from a build's batch-report.json."""
        s = self.summary
        s.build_dir = build
        try:
            report = json.loads((build / "batch-report.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        reused = set((report.get("reuse") or {}).get("reused") or [])
        mismatch = (report.get("reuse") or {}).get("verify_mismatch")
        if mismatch:
            bad = mismatch.get("different", []) + mismatch.get("failed", [])
            s.notes.append(
                f"{len(bad)} reused car(s) came out different when converted again ({', '.join(bad)}): their new copies "
                f"were used and {len(mismatch.get('converted_again', []))} other reused cars were converted again. "
                "Nothing to do; please mention it in a bug report (install.cmd --report) if something looks wrong."
            )
        ok = [c["media"] for c in report.get("ok", [])]
        s.in_archive = len(ok)
        s.reused = sum(1 for m in ok if m in reused)
        s.built = len(ok) - s.reused
        s.archive_bytes = report.get("archive_bytes")
        s.packages_bytes = packages_bytes(build)
        s.failed = []
        for f in report.get("failed", []):
            log_path = build / "work" / f"{f['media']}.log"
            s.failed.append(
                CarFailure(
                    f["media"],
                    f.get("cause") or "?",
                    str(f.get("error") or "")[:300],
                    str(log_path) if log_path.is_file() else None,
                )
            )
        if (report.get("timings_s") or {}).get("gui_error"):
            s.notes.append(f"garage pictures and badges failed: {report['timings_s']['gui_error']}")
        s.pack = pack_text((report.get("timings_s") or {}).get("pack_reuse_stats"), s.in_archive)

    # 6. install ---------------------------------------------------------------------------------------

    def ours(self) -> set[str]:
        """Game files (lower case, backslashes) the recorded dsfforza install created: a
        reinstall removes them first (install.ps1 -Force), so they don't count as there."""
        if not installed(self.record):
            return set()
        return {
            str(e.get("path", "")).lower().replace("/", "\\")
            for e in self.record.get("entries", [])
            if isinstance(e, dict) and e.get("action") == "created"
        }

    def game_has_hook(self) -> bool:
        """DriverNGHook is in the game folder, and not as a file our earlier install put
        there."""
        hook = self.game / "plugins" / "DriverNGHook.asi"
        return hook.is_file() and "plugins\\DriverNGHook.asi".lower() not in self.ours()

    def game_has_loader(self) -> bool:
        """An ASI loader is in the game folder, and not as a file our earlier install put
        there."""
        name = self.probes.loader(self.game)
        return bool(name) and name.lower() not in self.ours()

    def hook_files(self) -> tuple[Path | None, Path | None]:
        """(DNGHook folder, ASI loader) for install.ps1: given, else the pinned downloads
        (src/dsfforza/build/thirdparty.py) when the game doesn't have them yet. The hook's
        .7z is unpacked here, not by install.ps1's tar.exe (no LZMA in some Windows builds)."""
        from dsfforza.build import thirdparty

        args = self.args
        if args.skip_hook:
            return None, None
        has_bootstrap = install_ops.plugin_has_lua_bootstrap(self.plugin)
        hook, loader = (None if has_bootstrap else args.hook_archive), args.asi_loader
        try:
            if not has_bootstrap:
                if hook and Path(hook).is_file():
                    hook = thirdparty.unpack(Path(hook), Path(tempfile.mkdtemp(prefix="dsfforza-hook-")))
                if not hook and not self.game_has_hook():
                    self.reporter.stage("install", "running", "DriverNGHook")
                    hook = thirdparty.fetch("dnghook", log=log)
            if not loader and not self.game_has_loader():
                self.reporter.stage("install", "running", "Ultimate ASI Loader")
                loader = thirdparty.fetch("asi-loader", log=log)
        except thirdparty.DownloadError as error:
            raise StageError(
                str(error), "Check the internet connection, or pass --hook-archive / --asi-loader."
            ) from error
        return hook, loader

    def backup_save(self) -> Path | None:
        """Copy the save folder (--save-dir, else the game's) to out/save-backups/<time>/;
        None when there is none."""
        save = Path(self.args.save_dir) if self.args.save_dir else default_save_dir()
        if not save.is_dir():
            log(f"no save folder at {save}; nothing to back up")
            return None
        target = SAVE_BACKUPS / f"{datetime.datetime.now():%Y%m%d-%H%M%S}" / save.name
        shutil.copytree(save, target)
        log(f"save folder {save} copied to {target}")
        return target

    def install_options(self, build: Path, hook: Path | None, loader: Path | None) -> InstallOptions:
        """Options for in-process `install_ops.install_build`."""
        args = self.args
        return InstallOptions(
            game=self.game,
            build=build,
            asi_path=self.plugin,
            hook_archive=hook,
            asi_loader=loader,
            download=not getattr(args, "no_download", False),
            skip_hook=args.skip_hook,
            crash_guard=not getattr(args, "no_crash_guard", False),
            unlimiter=not getattr(args, "no_unlimiter", False),
            write_profile=not args.no_write_profile,
            force=args.force or installed(self.record),
            dry_run=getattr(args, "dry_run", False),
            check_running=False,  # checked right above via self.probes.running
            speed_unit=getattr(args, "speed_unit", None),
        )

    def install(self) -> str:
        """Stage 6: install the build's car packages, plugin, hook and loader in-process."""
        args, game = self.args, self.game
        build = Path(args.build) if args.build else (self.build_dir or args.out)
        # The car packages, through the car manager: none of the build's archive, Lua or GUI files.
        if not (build / "dngvehicles.json").is_file():
            raise StageError(
                f"No finished build in {build} (dngvehicles.json missing).",
                f"Run `{command_name()}` (or with --build-only) first, or pass --build DIR.",
            )
        if self.build_dir is None:
            self.read_report(build)
        problem = package_problem(build)
        if problem:
            raise StageError(
                problem + ".",
                f"Build again with `{command_name()}` (it builds them), or `port_batch build --gui --packages` "
                "for your own list.",
            )
        if self.probes.running(game):
            raise StageError("Driver.exe is running from the game folder.", "Close the game and run --install-only.")
        # The install replaces the game's car packages, the police cars with them: a game that has some gets them back
        # (from the police build, as --police would install them) unless the build lacks them.
        had_police = (
            any(not p.name.startswith("police.hp.") for p in (game / "dsfcars" / "cars").glob("police.*"))
            if (game / "dsfcars" / "cars").is_dir()
            else False
        )
        cars_dir = game / "dsfcars" / "cars"
        had_fm3 = cars_dir.is_dir() and any(cars_dir.glob("forza.fm3.*"))  # (the SFPD fork's FM3 build: put back below)
        had_gallardos = self.had_gallardos()
        had_hot_pursuit = self.had_hot_pursuit()
        had_variants = (
            [v for v in ("supersnake", "jack") if any((game / "dsfcars" / "cars").glob(f"{v}.*"))]
            if (game / "dsfcars" / "cars").is_dir()
            else []
        )
        dry_run = getattr(args, "dry_run", False)
        if not dry_run:
            self.reporter.stage("install", "running", "backing up the save")
            self.summary.save_backup = None if args.no_save_backup else self.backup_save()
        hook, loader = self.hook_files()
        self.reporter.stage("install", "running", "installing the plugin, Lua and car packages")
        options = self.install_options(build, hook, loader)
        log(f"install: {build} -> {game} (plugin={options.asi_path}, force={options.force}, dry_run={options.dry_run})")
        try:
            record = install_ops.install_build(
                options,
                vc_check=self.probes.vc_runtime,
                loader_check=self.probes.loader,
                log=print,
            )
        except InstallError as error:
            raise StageError(f"install failed: {error}", f"The full output is in {self.summary.log}.") from error
        if dry_run:
            return f"dry-run ({len(self.installed_cars())} cars for {game})"
        record = record or read_install_record(game) or {}
        entries = [e for e in record.get("entries", []) if isinstance(e, dict)]
        s = self.summary
        s.game, s.installed = game, True
        s.uninstall = uninstall_command(args.game)
        s.replaced = [e["path"] for e in entries if e.get("action") == "replaced"]
        s.created = [e["path"] for e in entries if e.get("action") == "created"]
        if args.traffic_mix is not None:
            from dsfforza.build import car_manager

            car_manager.main(
                ["--game", str(game), "traffic", "iv", "on", "--mix", "on", "--rotate", str(args.traffic_mix)]
            )
        try:  # the top speeds of the cars, for the felony rework's fast-car rule (a car that reaches 190 mph)
            from dsfforza.build import topspeeds

            police_build = getattr(self, "police_build", None) or self.police_dir()
            fm3_build = getattr(self, "fm3_build", None) or self.fm3_dir()  # (--install-only builds neither)
            builds = [build] + [b for b in (police_build, fm3_build) if (b / "work").is_dir()]
            log(f"install: top speeds written to {topspeeds.write(game, builds, self.vanilla_archive)}")
        except Exception as error:  # the rule falls back to the speed stat
            log(f"install: no top speed table ({error})")
        extra = ""
        police = getattr(self, "police_build", None) or self.police_dir()
        if had_police and not args.police and not (police / "packages").is_dir():
            log(
                "install: the game had police cars, and there is no police build to put them back from: "
                f"run `{command_name()} --police` (it builds them) to have them again"
            )
            extra = " (the police cars it had are gone: run it with --police)"
        if (args.police or had_police) and (police / "packages").is_dir():
            from dsfforza.build import car_manager

            self.reporter.stage("install", "running", "the police cars, through the car manager")
            car_manager.main(["install", str(police / "packages"), "--game", str(game)])
            extra = f" and {len(list((police / 'packages').glob('*.dsfcar')))} police cars"
        fm3 = getattr(self, "fm3_build", None) or self.fm3_dir()
        if (getattr(args, "fm3_ultimate", False) or had_fm3) and (fm3 / "packages").is_dir():
            from dsfforza.build import car_manager

            self.reporter.stage("install", "running", "the FM3 cars, through the car manager")
            try:  # a failure here must not skip the Felony Rework patches and the speed uncap below
                car_manager.main(["install", str(fm3 / "packages"), "--game", str(game)])
                extra += f" and {len(list((fm3 / 'packages').glob('*.dsfcar')))} FM3 cars"
            except SystemExit as error:
                if error.code not in (None, 0):
                    log(f"install: the FM3 cars were not installed: {error}")
                    extra += f" (the FM3 cars NOT installed: {error})"
        elif had_fm3:
            log(
                f"install: the game had FM3 cars, and there is no FM3 build to put them back from: run `{command_name()} --fm3-ultimate`"
            )
            extra += " (the FM3 cars it had are gone: run it with --fm3-ultimate)"
        gallardos = self.gallardos_dir() / "packages"
        if (getattr(args, "gallardos", False) or had_gallardos) and gallardos.is_dir():
            from dsfforza.build import car_manager

            self.reporter.stage("install", "running", "the custom Gallardos, through the car manager")
            try:
                car_manager.main(["install", str(gallardos), "--game", str(game)])
                extra += " and the custom Gallardos"
            except SystemExit as error:
                if error.code not in (None, 0):
                    log(f"install: the custom Gallardos were not installed: {error}")
                    extra += f" (the custom Gallardos NOT installed: {error})"
        elif had_gallardos:
            log(
                f"install: the game had the custom Gallardos, and there is no build of them: run `{command_name()} --gallardos`"
            )
            extra += " (the custom Gallardos it had are gone: run it with --gallardos)"
        # the Super Snakes (--super-snakes), or the ones the game had before this install
        for variant_id in ("supersnake", "jack"):
            folder = (getattr(self, "variant_builds", {}) or {}).get(variant_id) or self.variant_dir(variant_id)
            if (getattr(args, "super_snakes", False) or variant_id in had_variants) and (folder / "packages").is_dir():
                from dsfforza.build import car_manager

                self.reporter.stage("install", "running", f"{variant_id}, through the car manager")
                # (a variant that had another media name before, convert/variants.py media_out: its earlier package goes)
                new = {p.name.removesuffix(".dsfcar") for p in (folder / "packages").glob("*.dsfcar")}
                gone = sorted(
                    d.name
                    for d in (game / "dsfcars" / "cars").glob(f"{variant_id}.*")
                    if d.is_dir() and d.name not in new
                )
                try:  # a failure here must not skip the Felony Rework patches and the speed uncap below
                    if gone:
                        car_manager.main(["remove", "--game", str(game), *gone])
                    car_manager.main(["install", str(folder / "packages"), "--game", str(game)])
                    extra += f" and the {variant_id} car"
                except SystemExit as error:
                    if error.code in (None, 0):
                        extra += f" and the {variant_id} car"
                    else:
                        log(f"install: the {variant_id} car was not installed: {error}")
                        extra += f" (the {variant_id} car NOT installed: {error})"
            elif variant_id in had_variants and not getattr(args, "super_snakes", False):
                log(
                    f"install: the game had the {variant_id} car, and there is no build of it to put it back from: run `{command_name()} --super-snakes`"
                )
                extra += f" (the {variant_id} car it had is gone: run it with --super-snakes)"
        extra += self.install_hot_pursuit(
            game,
            wanted=getattr(args, "hot_pursuit", False) or had_hot_pursuit,
            police=bool(getattr(args, "police", False) or had_police),
        )
        try:  # after every car is in: the ratings on the garage pictures (they are there without them too)
            from dsfforza.build import card_rating

            done, without = card_rating.stamp_installed(game)
            log(f"install: {done} garage pictures carry their rating, {len(without)} have none")
        except Exception as error:
            log(f"install: no ratings on the garage pictures ({error})")
        if args.felony_patches:
            self.reporter.stage("install", "running", "the Felony Rework patches")
            changed = felonypatch.apply(game)
            log(f"install: Felony Rework patched: {', '.join(changed) or 'already applied'}")
            extra += (
                f" and {len(changed)} Felony Rework files patched" if changed else " (Felony Rework already patched)"
            )
        extra += self.menu_extras(game)
        extra += self.author_controls(game)
        if args.uncap_speed:
            self.reporter.stage("install", "running", "the speed uncap (Driver.exe)")
            changed = speedpatch.apply(game)
            log(f"install: speed uncap: {'Driver.exe patched' if changed else 'already applied'}")
            extra += " and Driver.exe patched (speed uncap)" if changed else " (speed uncap already applied)"
        return f"{len(record.get('cars') or [])} cars{extra} into {game}"


def packages_bytes(build: Path) -> int | None:
    """Total size of `<build>/packages/*.dsfcar`, or None when there are no packages."""
    pkg_dir = Path(build) / "packages"
    if not pkg_dir.is_dir():
        return None
    sizes = [p.stat().st_size for p in pkg_dir.glob("*.dsfcar") if p.is_file()]
    return sum(sizes) if sizes else None


def command_name() -> str:
    """This command as the user typed it: install.cmd (the release launcher sets DSFF_LAUNCHER) or uv."""
    return r".\install.cmd" if os.environ.get("DSFF_LAUNCHER") else "uv run dsff install"


def uninstall_command(game: Path | None) -> str:
    """How to undo the install."""
    return f"{command_name()} --uninstall" + (f' --game "{game}"' if game else "")


def seconds_per_car(build: Path) -> float | None:
    """The median conversion time of a car in an earlier build (batch-report.json), for the
    first ETA before this run has finished a car."""
    try:
        report = json.loads((Path(build) / "batch-report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    times = [c["seconds"] for c in report.get("ok", []) if c.get("seconds")]
    return statistics.median(times) if times else None


def powershell() -> str:
    """Windows PowerShell: the one on PATH, else its usual place."""
    found = shutil.which("powershell")
    if found:
        return found
    return str(
        Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    )


def powershell_script(script: Path, *args: str) -> list[str]:
    """The command line that runs a PowerShell script with its arguments (no profile, any
    execution policy)."""
    return [powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *args]


def run_stage(run: Run, key: str, step) -> None:
    """Run one stage: its function returns a detail text, or (state, detail)."""
    reporter = run.reporter
    reporter.stage(key, "running")
    log(f"stage {key}")
    result = step()
    state, detail = result if isinstance(result, tuple) else ("done", result or "")
    reporter.stage(key, state, detail)
    log(f"stage {key}: {state} {detail}")


def execute(run: Run) -> int:
    """The stages in order; returns the exit code."""
    reporter = run.reporter
    started = time.monotonic()
    current = "preflight"
    try:
        run_stage(run, "preflight", run.preflight)
        current = "prepare"
        if run.building:
            run_stage(run, "prepare", run.prepare)
        else:
            reporter.stage("prepare", "skipped", "--install-only")
        current = "plugin"
        run_stage(run, "plugin", run.plugin_stage)
        current = "build"
        if run.building:
            reporter.stage("build", "running")
            run.build()
            t = reporter.tracker
            if reporter.states["build"][0] == "running":
                reporter.stage("build", "done", f"{run.summary.built} converted, {t.reused} reused")
            current = "pack"
            reporter.stage("pack", "done", pack_done_detail(run.summary))
        else:
            reporter.stage("build", "skipped", "--install-only")
            reporter.stage("pack", "skipped", "--install-only")
        current = "install"
        if run.installing:
            run_stage(run, "install", run.install)
        else:
            reporter.stage("install", "skipped", "--build-only")
            log("stage install: skipped --build-only")
    except StageError as error:
        if current == "build" and reporter.tracker.stage == "pack":
            current = "pack"
        reporter.stage(current, "failed", str(error).splitlines()[0][:100])
        reporter.note(str(error), "error")
        if error.hint:
            reporter.note(error.hint, "warn")
        reporter.note(f"Log: {run.summary.log}")
        log(f"FAILED in {current}: {error}\n{error.hint}")
        return 1
    except KeyboardInterrupt:
        reporter.stage(current, "failed", "interrupted")
        reporter.note("Interrupted. Run the same command again to continue (built cars are kept).", "warn")
        log("interrupted")
        return 130
    except Exception as error:  # noqa: BLE001 - the run's last stop: shown with its traceback and logged
        traceback.print_exc()
        log(f"FAILED in {current}: {type(error).__name__}: {error}")
        reporter.stage(current, "failed", f"{type(error).__name__}: {error}"[:100])
        reporter.note(f"{type(error).__name__}: {error} (traceback in {run.summary.log})", "error")
        return 1
    run.summary.elapsed = time.monotonic() - started
    reporter.summary(run.summary)
    return 0


# --- command line -------------------------------------------------------------------------------------


# The options for the conversion pipeline and the installer's own safety steps: marked [advanced] in --help and in a section of their own in the
# menu. A normal install needs none of them.
ADVANCED_FLAGS = frozenset(
    {
        "--list",
        "--car",
        "--out",
        "--reuse",
        "--no-reuse",
        "--verify-reuse",
        "--verify-pack",
        "--asi",
        "--rebuild-plugin",
        "--update-cars",
        "--patch-log",
        "--since-patch",
        "--check-cars",
        "--build-only",
        "--install-only",
        "--build",
        "--save-dir",
        "--no-save-backup",
        "--no-write-profile",
        "--no-download",
        "--hook-archive",
        "--asi-loader",
        "--skip-hook",
        "--no-crash-guard",
        "--no-unlimiter",
        "--fm3-ultimate",
    }
)


# --patches-only's choices: (name, what it is, among those put in when none is named)
PATCHES = (
    ("felony", "the Felony Rework patches (the SFPD pursuit system)", True),
    ("menu", "the mod menu's extras (needs the menu)", True),
    ("speed", "the speed uncap (Driver.exe)", True),
    ("crash-guard", "the crash guard plugin", True),
    ("controls", "the mod author's Logitech G29 controls", False),
    ("mph", "speeds in mph", False),
    ("kmh", "speeds in km/h", False),
)


def build_parser() -> argparse.ArgumentParser:
    """dsff install's command line."""
    parser = argparse.ArgumentParser(
        prog=command_name(),  # the usage line as the user types it
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n", 2)[2],
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--build-only", action="store_true", help="stop after the build (nothing is installed)")
    mode.add_argument("--install-only", action="store_true", help="install the last build (out/build or --build)")
    mode.add_argument("--status", action="store_true", help="show what is installed")
    mode.add_argument("--uninstall", action="store_true", help="restore the game's files")
    mode.add_argument(
        "--patches-only",
        nargs="*",
        choices=[name for name, *_ in PATCHES],
        metavar="PATCH",
        help="only patches, no car is built or changed: the ones named ("
        + ", ".join(f"{name}: {text}" for name, text, _ in PATCHES)
        + "); without a name "
        + ", ".join(name for name, _, usual in PATCHES if usual),
    )
    mode.add_argument(
        "--migrate",
        action="store_true",
        help="move an install from before the rename to dsfcars to the new names, every car on its ID",
    )
    mode.add_argument(
        "--report",
        action="store_true",
        help="write driversf-forza-report-<time>.zip for a bug report (setup, install state, logs) and print a summary",
    )
    parser.add_argument("--game", type=Path, help="the game folder (default: $DSF_GAME_DIR)")
    pick = parser.add_argument_group(
        "cars",
        "which cars to build. Options marked [advanced] are for the conversion pipeline and the installer's own safety steps: don't use them unless you know what you're doing; a normal install needs none of them.",
    )
    pick.add_argument("--list", type=Path, action="append", help="car list, one per line (default: all.txt)")
    pick.add_argument(
        "--fh4", type=Path, metavar="GAME_ROOT", help="Steam FH4 root containing media. Add --iso for a mixed build"
    )
    pick.add_argument("--fh4-db", type=Path, metavar="SQLITE", help="Full readable FH4 export for --fh4")
    pick.add_argument("--car", action="append", metavar="NAME[@fh1|@fm4|@fh4]", help="a car (repeatable)")
    pick.add_argument(
        "--fm3-ultimate",
        action="store_true",
        help=f"also build the cars of Forza Motorsport 3 Ultimate Collection / Ultimate Edition that FM4 doesn't have ({_fm3_count()} cars; "
        "needs both Ultimate Collection discs in assets/)",
    )
    pick.add_argument(
        "--no-fm4-dlc",
        action="store_true",
        help="leave out the FM4 DLC packs under assets/ (by default the default list's build adds their cars)",
    )
    pick.add_argument(
        "--iso", type=Path, action="append", help="Forza disc images, any file names (default: assets/*.iso)"
    )
    build = parser.add_argument_group(
        "build (the conversion pipeline)",
        "the options that add cars and patches (--police, --super-snakes, --felony-patches, --uncap-speed) are the ones to use; those marked [advanced] are not.",
    )
    build.add_argument(
        "--jobs",
        type=int,
        default=None,
        help="cars converted at a time (default: one per logical CPU, as many as a conversion worker's peak "
        f"RAM each fits: {default_jobs(os.cpu_count(), gentle_on=False)} here; out/gentle caps it at 2)",
    )
    build.add_argument("--out", type=Path, default=DEFAULT_OUT, help="the build folder (default: out/build)")
    build.add_argument("--reuse", type=Path, action="append", metavar="DIR", help="an earlier build to reuse cars from")
    build.add_argument("--no-reuse", action="store_true", help="convert every car again")
    build.add_argument(
        "--verify-reuse",
        type=int,
        default=2,
        metavar="N",
        help="build N reused cars again and stop if one differs (default 2; 0: off)",
    )
    build.add_argument(
        "--verify-pack",
        action="store_true",
        help="after a pack that reused the last build's, make a full pack too and stop if they differ",
    )
    build.add_argument("--asi", type=Path, help="install this dsfcars.asi instead of out/asi's")
    build.add_argument(
        "--rebuild-plugin", action="store_true", help="build dsfcars.asi here (needs Visual Studio Build Tools)"
    )
    car_compression.add_option(build)
    inst = parser.add_argument_group("install")
    inst.add_argument("--build", type=Path, help="with --install-only: the build folder to install")
    inst.add_argument("--save-dir", type=Path, help="the savegames folder to back up (default: the game's)")
    inst.add_argument("--no-save-backup", action="store_true", help="don't copy the save folder first")
    inst.add_argument(
        "--no-write-profile", action="store_true", help="don't let the mod mark garage cars owned in the save"
    )
    inst.add_argument("--force", action="store_true", help="replace another mod's bootstrap.lua (ours runs it first)")
    inst.add_argument(
        "--no-download", action="store_true", help="download nothing (vgmstream, DriverNGHook, the ASI loader)"
    )
    inst.add_argument(
        "--hook-archive",
        type=Path,
        help="DriverNGHook .7z archive, or its unpacked folder (default: the pinned download)",
    )
    inst.add_argument("--asi-loader", type=Path, help="the Ultimate ASI Loader's dinput8.dll or its zip")
    inst.add_argument("--skip-hook", action="store_true", help="don't install DriverNGHook or an ASI loader")
    inst.add_argument(
        "--no-crash-guard",
        action="store_true",
        help="don't install plugins\\dsf_replayguard.asi, the plugin that stops eight null-read crashes of Driver.exe 1.04 (installed by default)",
    )
    inst.add_argument(
        "--no-unlimiter",
        action="store_true",
        help="don't install pluginsplugins\\DriverSF_Unlimiter_USERCAP_R10_DSF.asi and its INI (F3nd3rB3nd3r's traffic extension; "
        "the game needs it to load with the converted cars; installed by default)",
    )
    inst.add_argument("--keep-backup", action="store_true", help="with --uninstall: keep dsfcars-backup")
    build.add_argument(
        "--full-speed",
        action="store_true",
        help="the PC does nothing else while this runs: 10 cars at a time (unless --jobs) at Normal priority, "
        "not Below Normal (out/gentle is ignored)",
    )
    build.add_argument(
        "--update-cars",
        nargs="*",
        metavar="NAME",
        default=None,
        help="update the installed cars instead of building everything again: every car of the last build is kept as it is (even when the code changed) and only the named ones (media names), plus any car the last build lacks, are converted; the plugin and hook stages are left alone. Without names: the cars of the patch logs above the build's level "
        "(--check-cars lists them; --since-patch). Needs an earlier build",
    )
    inst.add_argument(
        "--traffic-mix",
        nargs="?",
        type=int,
        const=10,
        default=None,
        metavar="MINUTES",
        help="after the install, spread the Forza cars through the interesting-vehicle lists with the game's own "
        "(instead of after them) and deal them to the regions again every MINUTES (default 10; 0: once)",
    )
    build.add_argument(
        "--patch-log",
        type=int,
        nargs="+",
        metavar="N",
        help="update with exactly these patch logs (tools/batches/patchlogs): the cars they list are built again, every other car is kept as it is; implies --update-cars. Any listed number, in any order",
    )
    build.add_argument(
        "--since-patch",
        type=int,
        metavar="N",
        help="with --update-cars and no names: the build already has the patch logs up to N (default: what its "
        "patch-level.json says; a build without one has none)",
    )
    build.add_argument(
        "--police",
        action="store_true",
        help="also build the SFPD police versions of the cars in tools/batches/police.txt (into <out>-police) and "
        "install them: they are in the garage and the felony rework's pursuit pools, not in the traffic",
    )
    build.add_argument(
        "--super-snakes",
        action="store_true",
        help="also build and install the Shelby GT500 Super Snake and Jack Rourke's Super Snake (into <out>-supersnake and <out>-jack): garage cars of "
        "their own, made from the GT500's files with their own badges, side stripes, engines and top speeds (convert/variants.py)",
    )
    build.add_argument(
        "--gallardos",
        action="store_true",
        help="also build and install two cars made from the game's own Gallardo LP 560-4: the LP 560-4 without a front plate and the LP 550-2 "
        "Valentino Balboni with its stripe, and both as police cars (dsfforza/custom/gallardo.py; needs the Forza Horizon disc)",
    )
    build.add_argument(
        "--hot-pursuit",
        action="store_true",
        help="unfinished (their damage; not in the menu): the cars of Need for Speed: Hot Pursuit (2010, found through Steam) that no Forza game has, the Carbon "
        "Motors E7 among them (dsfforza/build/nfs_hp.py; needs the Forza Motorsport 4 discs for their figures and sounds)",
    )
    build.add_argument(
        "--agencies",
        action="store_true",
        help=argparse.SUPPRESS,  # disabled for now: the CHP/FBI liveries are not finished (every police car is SFPD)
    )
    build.add_argument(
        "--felony-patches",
        action="store_true",
        help="with --police: patch the game's Felony Rework with this fork's pursuit system (unified pools, resident "
        "police cars, scanner lines; game-mods/felony-rework). Needs the original Felony Rework installed; "
        "--uninstall puts its files back",
    )
    build.add_argument(
        "--speed-unit",
        choices=install_ops.SPEED_UNITS,
        help="speeds and distances in the game: mph, kmh, or game (by its language); without it an install keeps what the game has "
        "([units] in plugins/dsfcars.ini)",
    )
    build.add_argument(
        "--author-controls",
        action="store_true",
        help="Logitech G29: the mod author's buttons and force feedback in the game's Input folder, so that the paddles only shift "
        "(wheel-setup.cmd --game-controls puts the game's own back)",
    )
    build.add_argument(
        "--menu-extras",
        action="store_true",
        help="add to WhiteSnoop's mod menu, if you have it: Random Suspect, Suspect by ID and a staged chase (these need --felony-patches), a day changer, every "
        "paint of a car in Spawn Car, and no RealismMod retries on the added cars; --uninstall puts the menu's file back (game-mods/mod-menu-extras)",
    )
    build.add_argument(
        "--uncap-speed",
        action="store_true",
        help="patch the game's Driver.exe (a copy is kept; --uninstall puts it back): lifts the player's boost cap (207 on the speedometer) and "
        "the 157 mph (world) limit of every AI car in a pursuit, the NPC traffic as well as the cops, to 300 mph (world). Driver.exe must not be running "
        "(src/dsfforza/build/speedpatch.py)",
    )
    build.add_argument(
        "--check-cars",
        action="store_true",
        help="list the cars --update-cars with no names would build (the patch logs above the build's level) and stop",
    )
    parser.add_argument(
        "--menu", action="store_true", help="choose the options from a menu (the default when started without any)"
    )
    inst.add_argument(
        "--dry-run", action="store_true", help="show what install/uninstall/migrate would do without changing files"
    )
    parser.add_argument("--plain", action="store_true", help="plain text progress (the default when not a terminal)")
    parser.add_argument("--log", type=Path, help="the log file (default: out/logs/install-<time>.log)")
    for action in parser._actions:  # the [advanced] marks (ADVANCED_FLAGS)
        if (
            action.help
            and action.help != argparse.SUPPRESS
            and any(flag in ADVANCED_FLAGS for flag in action.option_strings)
        ):
            action.help = "[advanced] " + action.help
    return parser


def passthrough(args) -> int:
    """--status, --uninstall and --migrate: run directly in-process via install_ops."""
    game = args.game or os.environ.get("DSF_GAME_DIR")
    if not game:
        print("Set DSF_GAME_DIR to the game folder, or pass --game.", file=sys.stderr)
        return 2
    game_path = Path(game)
    try:
        if args.status:
            install_ops.show_status(game_path)
        elif args.migrate:
            install_ops.migrate_command(game_path, asi_path=args.asi, dry_run=args.dry_run)
        else:
            if not args.dry_run and (restored := felonypatch.restore(Path(game))):
                print(f"Felony Rework: {len(restored)} files put back.")
            if not args.dry_run and menupatch.restore(Path(game)):
                print("The mod menu's own file put back.")
            if not args.dry_run and speedpatch.restore(Path(game)):
                print("Driver.exe put back (the speed uncap is gone).")
            if not args.dry_run and wheelcontrols.restore(Path(game)):
                print("The game's own G29 controls put back.")
            install_ops.uninstall_game(game_path, keep_backup=args.keep_backup, dry_run=args.dry_run)
    except InstallError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


def patches_only(args) -> int:
    """--patches-only: what a release changes besides the cars and their plugin, into a game that is set up already: the patches named, else the
    usual ones. Every step is tried; one that can't be done is told and the others go on (exit code 1)."""
    if {"mph", "kmh"} <= set(args.patches_only):
        print("mph or kmh, not both.", file=sys.stderr)
        return 2
    wanted = set(args.patches_only) or {name for name, _, usual in PATCHES if usual}
    if args.no_crash_guard:
        wanted.discard("crash-guard")
    game = args.game or os.environ.get("DSF_GAME_DIR")
    if not game:
        print("Set DSF_GAME_DIR to the game folder, or pass --game.", file=sys.stderr)
        return 2
    game = Path(game)
    if not (game / "Driver.exe").is_file():
        print(f"{game} is not the game folder: it has no Driver.exe.", file=sys.stderr)
        return 1
    if install_ops.game_running(game):
        print("Driver.exe is running from this folder; close the game first.", file=sys.stderr)
        return 1
    failed = False
    steps = []
    if "felony" in wanted:
        steps.append(("Felony Rework patches", felonypatch))
    if "speed" in wanted:
        steps.append(("speed uncap (Driver.exe)", speedpatch))
    if "menu" in wanted:
        if menupatch.installed(game):
            steps.append(("mod menu's extras", menupatch))
        else:
            print("mod menu's extras: skipped, the mod menu is not installed")
    for name, module in steps:
        if problems := module.problems(game):
            failed = True
            print(f"{name}: not applied")
            for problem in problems:
                print(f"  - {problem}")
        elif args.dry_run:
            print(f"{name}: can be applied")
        else:
            changed = module.apply(game)
            print(f"{name}: {', '.join(map(str, changed)) or 'already the latest'}")
    if "controls" in wanted:
        try:
            if args.dry_run:
                print("the author's G29 controls: can be set")
            else:
                print(f"the author's G29 controls: {'set' if wheelcontrols.apply(game) else 'set already'}")
        except (wheelcontrols.WheelControlsError, OSError) as error:
            failed = True
            print(f"the author's G29 controls: not set ({error})")
    for unit in sorted(wanted & {"mph", "kmh"}):
        settings = game / "plugins" / "dsfcars.ini"
        if not settings.is_file():
            failed = True
            print(f"speeds in {unit}: not set (the cars' plugin is not installed: {settings})")
        elif args.dry_run:
            print(f"speeds in {unit}: can be set")
        else:
            install_ops.set_speed_unit(settings, unit)
            print(f"speeds in {unit}: set")
    guard = install_ops.crash_guard_file() if "crash-guard" in wanted else None
    if guard is not None:
        target = game / "plugins" / "dsf_replayguard.asi"
        if target.is_file() and target.read_bytes() == guard.read_bytes():
            print("crash guard: already the latest")
        elif args.dry_run:
            print("crash guard: can be installed")
        else:
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(guard, target)
            print(f"crash guard: {target}")
    return int(failed)


def _fm3_count() -> str:
    """How many cars tools/batches/fm3.txt lists (the --fm3-ultimate help and menu say so)."""
    try:
        return str(
            sum(1 for line in FM3_LIST.read_text(encoding="utf-8").splitlines() if line.split("#", 1)[0].strip())
        )
    except OSError:
        return "the"


def _police_count() -> str:
    """How many cars tools/batches/police.txt lists (the menu says so; it was a number typed in once and went out of date)."""
    try:
        words = (
            line.split("#", 1)[0].split()
            for line in (REPO / "tools" / "batches" / "police.txt").read_text(encoding="utf-8").splitlines()
        )
        return str(sum(1 for w in words if len(w) >= 2 and not w[0].startswith("[")))
    except OSError:
        return "the SFPD"


# (flag, what it does) for the menu; each is a plain on/off option of the parser. MENU_MAIN is what a player chooses; MENU_ADVANCED (ADVANCED_FLAGS:
# the conversion pipeline and the installer's own safety steps) comes after it, under a warning.
MENU_MAIN = (
    (
        "--police",
        f"also build and install the SFPD police cars ({_police_count()} cars; pursuit pools of the felony rework)",
    ),
    (
        "--super-snakes",
        "also build and install the Shelby GT500 Super Snake and Jack Rourke's Super Snake as garage cars",
    ),
    (
        "--gallardos",
        "also build and install the Gallardo LP 560-4 and LP 550-2 Valentino Balboni, made from the game's own Gallardo",
    ),
    (
        "--felony-patches",
        "with --police: patch the original Felony Rework with the SFPD pursuit system (needs it installed)",
    ),
    (
        "--menu-extras",
        "add our options to WhiteSnoop's mod menu (needs the menu; the suspect and chase options need --felony-patches too)",
    ),
    (
        "--uncap-speed",
        "patch Driver.exe: uncaps the boost speed and the speed of all AI cars in a pursuit (cops and NPC traffic) up to 300 mph; close the game first",
    ),
    (
        "--author-controls",
        "Logitech G29: the mod author's buttons and force feedback (the paddles only shift: boost 7, ram 8, handbrake 1, map 12); wheel-setup.cmd --game-controls undoes it",
    ),
    ("--traffic-mix", "spread the Forza cars through the interesting-vehicle lists, dealt again every 10 minutes"),
    (
        "--force",
        "replace another mod's bootstrap.lua (ours runs it first): needed when you have mods that have one, like the mod menu",
    ),
    ("--full-speed", "full speed: 10 cars at a time at Normal priority (don't use the PC meanwhile)"),
)
MENU_ADVANCED = (
    (
        "--fm3-ultimate",
        f"also build the Forza Motorsport 3 Ultimate Collection / Ultimate Edition cars ({_fm3_count()} cars; both Ultimate Collection discs in assets/)",
    ),
    ("--no-reuse", "convert every car again (ignore the earlier build)"),
    ("--verify-pack", "after a pack that reused the last build's, make a full pack too and compare"),
    ("--rebuild-plugin", "build dsfcars.asi here (needs Visual Studio Build Tools)"),
    ("--no-save-backup", "don't copy the save folder first"),
    ("--no-write-profile", "don't mark garage cars owned in the save"),
    ("--no-download", "download nothing (vgmstream, DriverNGHook, the ASI loader)"),
    ("--skip-hook", "don't install DriverNGHook or an ASI loader"),
    ("--no-crash-guard", "don't install the crash guard plugin (dsf_replayguard.asi, on by default)"),
    ("--no-unlimiter", "don't install the Unlimiter (on by default; the game needs it to load the cars)"),
)
MENU_FLAGS = MENU_MAIN + MENU_ADVANCED


def check_cars(build: Path, since: int | None = None, patch_log=None) -> int:
    """--check-cars: the cars an update with no names would build, from the build's patch level."""
    level = since if since is not None else patchlog.read_level(build)
    cars = patchlog.cars_of(patch_log) if patch_log else patchlog.cars_since(level or 0)
    present = {
        p.stem.lower() for p in (build / "work").glob("*.json") if not p.name.endswith((".job.json", ".fp.json"))
    }
    print(f"build at patch {level if level is not None else 'unrecorded (0)'}, this code at patch {patchlog.latest()}:")
    print(f"{len(cars)} cars to build ({len([c for c in cars if c in present])} of them in the build):")
    print("\n".join("  " + media for media in cars))
    return 0


# Shown at the top of the menu and before an install starts.
INSTALL_ORDER_NOTICE = (
    "BEFORE YOU INSTALL THE CARS: install every mod you want first (Felony Rework, the mod menu, any mod that has its own bootstrap.lua or edits the game's scripts).",
    "A mod installed after the cars can overwrite files this installer changes (bootstrap.lua, the Felony Rework patches) and break them.",
    "If you add or update a mod later, run this installer again.",
)


def print_install_order_notice() -> None:
    print()
    for line in INSTALL_ORDER_NOTICE:
        print("  ! " + line)
    print()


def choose_options(parser) -> list[str]:
    """The menu: what to do (a full build, or update the cars the updater changed / named ones) and
    each on/off option; returns the command line it stands for."""
    mode = 0
    modes = (
        "build everything (reusing what an earlier build still fits)",
        "update only the cars the patch logs list (since the build's patch level)",
        "update only the cars I name (advanced)",
        "install exactly one patch log (advanced)",
        "only patches, the ones you choose: no cars",
    )
    units = (
        ("", "as the game has it now (a new install: mph in English, km/h in other languages)"),
        ("mph", "mph"),
        ("kmh", "km/h"),
        ("game", "by the game's language"),
    )
    on: set[str] = set()
    patches = {name for name, _, usual in PATCHES if usual}
    jobs = ""
    unit = 0
    names = ""
    since = ""
    patch = ""
    while True:
        print_install_order_notice()
        print("dsff install - options (numbers toggle options, e.g. 1 3 5; Enter starts)\n")
        print("  m. what to do (m moves to the next, m5 to number 5):")
        for k, text in enumerate(modes):
            extra = f" [{names}]" if k == 2 and mode == 2 and names else ""
            print(f"     m{k + 1} ({'*' if k == mode else ' '}) {text}{extra}")
        if mode == 4:
            print(
                "\n  Which patches (they go in as they are in this release; the others are left as they are in the game):"
            )
            for i, (name, text, _) in enumerate(PATCHES, 1):
                print(f"  {i}. [{'x' if name in patches else ' '}] {text}")
        for i, (flag, text) in enumerate(MENU_FLAGS if mode != 4 else (), 1):
            if i == len(MENU_MAIN) + 1:
                print("\n  ADVANCED: the conversion pipeline and the installer's safety steps.")
                print("  Don't use these unless you know what you're doing; a normal install needs none of them.")
            print(f"  {i}. [{'x' if flag in on else ' '}] {text}   ({flag})")
        print(
            "\n  t. make the disc images smaller (tracks, music, videos and filler left out; the originals are kept unless you say so)"
        )
        if mode != 4:
            print(f"\n  u. speeds in: {units[unit][1]}")
            print(f"  j. cars at a time: {jobs or 'automatic'} (advanced)")
        if mode == 3:
            print(f"  p. patch log to install: {patch or '(not chosen)'}")
        if mode == 1:
            print(f"  p. patch level of the existing build: {since or 'from its patch-level.json (none: 0)'}")
        try:
            answer = input("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            raise SystemExit(1) from None
        if not answer:
            if mode == 3 and not patch.replace(",", " ").split():
                print("choose the patch log first (p)")
                continue
            if mode == 4 and not patches:
                print("choose a patch first, or m for something else")
                continue
            break
        if answer == "m" or (answer[0] == "m" and answer[1:].strip().isdigit()):
            chosen = int(answer[1:] or mode + 2) - 1
            mode = chosen % len(modes) if answer == "m" or 0 <= chosen < len(modes) else mode
            if mode == 2:
                names = input("car media names, separated by spaces or commas: ").strip()
        elif answer == "p" and mode == 3:
            patch = input("patch log number(s), e.g. 2 or 1 2: ").strip()
        elif answer == "p" and mode == 1:
            since = input("patches the build already has, 0 for none (empty: as recorded): ").strip()
            since = since if since.isdigit() else ""
        elif answer == "t":
            from dsfforza.build import iso_trim

            iso_trim.main([])
        elif answer == "u":
            unit = (unit + 1) % len(units)
        elif answer == "j":
            jobs = input("cars at a time (empty: automatic): ").strip()
            jobs = jobs if jobs.isdigit() else ""
        else:  # one or several option numbers: "1", "1 3 5" or "1,3,5"
            for word in answer.replace(",", " ").split():
                if mode == 4:
                    if word.isdigit() and 1 <= int(word) <= len(PATCHES):
                        name = PATCHES[int(word) - 1][0]
                        patches ^= {name}
                        patches -= {"mph": {"kmh"}, "kmh": {"mph"}}.get(name, set())
                elif word.isdigit() and 1 <= int(word) <= len(MENU_FLAGS):
                    on ^= {MENU_FLAGS[int(word) - 1][0]}
    if mode == 4:
        return ["--patches-only", *(name for name, *_ in PATCHES if name in patches)]
    argv = sorted(on)
    if units[unit][0]:
        argv += ["--speed-unit", units[unit][0]]
    if jobs:
        argv += ["--jobs", jobs]
    if mode == 3 and patch.replace(",", " ").split():
        argv += ["--patch-log", *patch.replace(",", " ").split()]
    if mode == 1:
        argv.append("--update-cars")
        if since:
            argv += ["--since-patch", since]
    elif mode == 2:
        argv += ["--update-cars", *names.replace(",", " ").split()]
    parser.parse_args(argv)  # fail here, not in the build, if the menu made something up
    return argv


def main(argv: list[str] | None = None) -> int:
    """dsff install: the stages, with a display on the terminal and everything the tools
    print in the log; --status, --uninstall, --migrate and --report run their own tools.
    Returns the exit code."""
    given = sys.argv[1:] if argv is None else argv
    parser = build_parser()
    args = parser.parse_args(given)
    # the SFPD fork's menu: started without options (install.cmd from a terminal) or with --menu
    asked = args.menu or (not given and sys.stdin.isatty() and sys.stdout.isatty())
    if asked:
        given = choose_options(parser) + (["--plain"] if args.plain else [])
        args = parser.parse_args(given)
    if getattr(args, "agencies", False):
        parser.error("--agencies is disabled for now: every police car is SFPD")
    if getattr(args, "felony_patches", False) and not getattr(args, "police", False):
        parser.error("--felony-patches needs --police (the patches deal the police cars it installs)")
    if (args.fh4 or args.fh4_db) and (
        args.install_only or args.status or args.uninstall or args.migrate or args.report or args.build
    ):
        build_parser().error("--fh4 and --fh4-db are build options")
    if args.status or args.uninstall or args.migrate:
        return passthrough(args)
    if args.patches_only is not None:
        return patches_only(args)
    if args.report:
        from dsfforza.build import report

        return report.main(["--game", str(args.game)] if args.game else [])
    if args.check_cars:  # the SFPD fork's check of a build's cars against the patch logs
        return check_cars(Path(args.build or args.out), args.since_patch, args.patch_log)
    if not asked and not (args.dry_run or args.update_cars is not None or args.install_only or args.build_only):
        print_install_order_notice()  # (the menu showed it; an update of cars is not an install of mods)
    if (
        args.full_speed
    ):  # the build is the only thing the PC is doing: workers at Normal priority (port_batch.FULL_SPEED)
        os.environ["DSFFORZA_FULL_SPEED"] = "1"
        if args.jobs is None:
            args.jobs = FULL_SPEED_JOBS
    else:
        gentle.set_idle()
    gentle.apply()
    if args.patch_log and args.update_cars is None:
        args.update_cars = []
    if args.update_cars is not None:  # an update of cars: the hook and plugin stay as they are
        args.skip_hook = True
    if args.jobs is None:
        args.jobs = default_jobs(os.cpu_count(), gentle_on=gentle.enabled() and not args.full_speed)
    args.out = Path(args.out).resolve()
    log_path = args.log or LOG_DIR / f"install-{datetime.datetime.now():%Y%m%d-%H%M%S}.log"
    with to_log(log_path) as (term, term_fd):
        reporter = make_reporter(term, term_fd, plain=args.plain)
        run = Run(args, reporter)
        run.summary.log = log_path
        log(f"dsff install {' '.join(given)}")
        log(f"started by {os.environ.get('DSFF_LAUNCHER') or 'dsff install'}")  # for dsff report
        log(f"display: {'rich (live)' if isinstance(reporter, LiveReporter) else 'plain text'}")
        with reporter:
            code = execute(run)
        with contextlib.suppress(OSError, ValueError):
            term.flush()
    return code


if __name__ == "__main__":
    with contextlib.suppress(AttributeError, ValueError):
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())

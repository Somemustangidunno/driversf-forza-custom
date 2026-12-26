"""The speed uncap: a patch of the game's Driver.exe (`install --uncap-speed`).

The game stops two things at 160 mph (71.5 m/s, 207 on the speedometer) and 157 world mph (70 m/s):

* the player's boost: its per-record maximum speed (a table of 897 static 71.5264 floats in the exe's .data);
* the speed of every AI car in a pursuit, the cops and the NPC traffic alike (a speed variable clamped to 70.0 m/s at seven places in
  the path-following code), whatever the car's own top speed.

`apply` points the seven clamps at a new limit and raises the boost table (and the constant next to the clamps) to it (`LIMIT_MPH`, world mph; the speedometer shows about
1.29 times that). The limit is written into padding between two functions, so the file keeps its size. Nothing else of the exe changes:
the 70.0 other code uses (defaults, tuning) is left as it is. The exe is copied to `<game>/dsfcars-backup/speed-uncap/Driver.exe` first;
`restore` puts it back. Driver.exe must not be running (Windows keeps the file locked).

    uv run dsff install --uncap-speed
"""

from __future__ import annotations

import shutil
import struct
from pathlib import Path

LIMIT_MPH = 300  # world mph (about 387 on the speedometer): 400 and more is said to crash the game
LIMIT = LIMIT_MPH * 0.44704  # m/s
EXE = "Driver.exe"
BACKUP = Path("dsfcars-backup") / "speed-uncap" / EXE
SIZE = 12773688  # the game's Driver.exe (Steam, 27 Nov 2026 build): the offsets below are this build's
IMAGE_BASE, TEXT_VA, TEXT_FILE = 0x400000, 0x1000, 0x400
CAVE = 537652  # file offset of 4 bytes of int3 padding (VA 0x484034) that hold the new limit
CAVE_VA = 0x484034
OLD_CONSTANT_VA = 0xDD6A20  # the 70.0 the clamps compare with (other code reads it too: left alone)
BOOST_OFFSET = 0xA2C714  # a 71.5264 (160 mph) in .rdata (patched with the rest, but the boost does not read it)
BOOST_ORIGINAL = 71.5264
DATA_START = 0xAFF000  # file offset of .data: 897 static 71.5264 floats are the boost's per-record maximum speeds (the boost stops at 207 on the speedometer)
BOOST_COUNT = 897
# (VA of the instruction, offset of its address operand): movss xmm, [70.0] is 4 bytes in, fld [70.0] 2
SITES = ((0x41BD30, 4), (0x41C1D3, 4), (0x41EF60, 4), (0x42174D, 2), (0x421761, 4), (0xBD9981, 4), (0xBDB552, 4))


def _offset(va: int) -> int:
    return va - IMAGE_BASE - TEXT_VA + TEXT_FILE


def _count(data: bytes, value: float) -> int:
    return data.count(struct.pack("<f", value), DATA_START)


def _state(data: bytes) -> str:
    """'original', 'patched', 'partial' (patched by an earlier version of this patch: the clamps and the rdata constant, but not the boost's
    table) or 'other' (an exe this patch does not know)."""
    if len(data) != SIZE:
        return "other"
    old, new = struct.pack("<I", OLD_CONSTANT_VA), struct.pack("<I", CAVE_VA)
    found = [data[_offset(va) + at : _offset(va) + at + 4] for va, at in SITES]
    boost = struct.unpack_from("<f", data, BOOST_OFFSET)[0]
    stock, limited = _count(data, BOOST_ORIGINAL), _count(data, LIMIT)
    if (
        all(f == old for f in found)
        and data[CAVE : CAVE + 4] == b"\xcc" * 4
        and abs(boost - BOOST_ORIGINAL) < 0.001
        and stock == BOOST_COUNT
        and limited == 0
    ):
        return "original"
    if all(f == new for f in found) and struct.unpack_from("<f", data, CAVE)[0] > 100 and boost > 100:
        if stock == 0 and limited == BOOST_COUNT:
            return "patched"
        if stock == BOOST_COUNT and limited == 0:
            return "partial"
    return "other"


def _patched(data: bytes) -> bytes:
    out = bytearray(data)
    struct.pack_into("<f", out, CAVE, LIMIT)
    for va, at in SITES:
        out[_offset(va) + at : _offset(va) + at + 4] = struct.pack("<I", CAVE_VA)
    struct.pack_into("<f", out, BOOST_OFFSET, LIMIT)
    out[DATA_START:] = out[DATA_START:].replace(struct.pack("<f", BOOST_ORIGINAL), struct.pack("<f", LIMIT))
    return bytes(out)


def _original(data: bytes) -> bytes:
    out = bytearray(data)
    out[CAVE : CAVE + 4] = b"\xcc" * 4
    for va, at in SITES:
        out[_offset(va) + at : _offset(va) + at + 4] = struct.pack("<I", OLD_CONSTANT_VA)
    struct.pack_into("<f", out, BOOST_OFFSET, BOOST_ORIGINAL)
    out[DATA_START:] = out[DATA_START:].replace(struct.pack("<f", LIMIT), struct.pack("<f", BOOST_ORIGINAL))
    return bytes(out)


def problems(game: Path) -> list[str]:
    exe = Path(game) / EXE
    if not exe.is_file():
        return [f"--uncap-speed: {exe} is not there"]
    state = _state(exe.read_bytes())
    if state == "other":
        return [
            f"--uncap-speed: {exe} is not the Driver.exe this patch is made for ({SIZE} bytes, the unpatched or the patched one)"
        ]
    return []


def apply(game: Path) -> list[str]:
    """Patch Driver.exe; the files changed (empty when it already has the patch)."""
    game = Path(game)
    exe = game / EXE
    data = exe.read_bytes()
    state = _state(data)
    if state == "other":
        raise ValueError(f"{exe} is not the Driver.exe the speed patch is made for")
    backup = game / BACKUP
    if not backup.exists():
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(
            data if state == "original" else _original(data)
        )  # a patched exe with no backup: the original is rebuilt
    if state == "patched":
        return []
    try:
        exe.write_bytes(_patched(data))
    except PermissionError as error:
        raise ValueError(f"{exe} is locked: close the game and run the install again ({error})") from error
    return [EXE]


def restore(game: Path) -> list[str]:
    game = Path(game)
    backup = game / BACKUP
    if not backup.is_file():
        return []
    shutil.copyfile(backup, game / EXE)
    backup.unlink()
    return [EXE]

"""Set up a steering wheel's clutch pedal and lever for the plugin's [gearbox] (tools/asi/src/mod_gearbox.cpp).

Press the clutch when it asks: it finds which axis moved and writes <game>\\plugins\\dsfcars-wheel.ini. Then it shows
the gears and paddles as you use them, to check them. No questions to answer; Windows only.

    python tools/wheel_setup.py --game "E:\\Driver San Francisco"
"""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
import time
from pathlib import Path

AXES = "XYZRUV"
RELEASED, PRESSED = 65535, 0  # a Logitech pedal
G29 = (0x046D, 0xC24F)
G29_PEDALS = {"clutch": 1, "gas": 2, "brake": 3}  # axis numbers in AXES (its report: bytes 8, 6 and 7)
FIRST_GEAR, REVERSE, UP, DOWN = 13, 19, 5, 6  # 1-based buttons of a Logitech G29


class JoyInfoEx(ctypes.Structure):
    _fields_ = [
        (n, ctypes.c_uint32)
        for n in ["size", "flags", "X", "Y", "Z", "R", "U", "V", "buttons", "number", "pov", "reserved1", "reserved2"]
    ]


class JoyCaps(ctypes.Structure):
    _fields_ = [
        ("vid", ctypes.c_uint16),
        ("pid", ctypes.c_uint16),
        ("name", ctypes.c_wchar * 32),
        ("limits", ctypes.c_uint32 * 19),
        ("key", ctypes.c_wchar * 32),
        ("driver", ctypes.c_wchar * 260),
    ]


def read(device: int) -> tuple[tuple[int, ...], int] | None:
    """The six axes and the buttons, or None when the wheel is gone."""
    info = JoyInfoEx(size=ctypes.sizeof(JoyInfoEx), flags=0xFF)
    if ctypes.windll.winmm.joyGetPosEx(device, ctypes.byref(info)) != 0:
        return None
    return tuple(getattr(info, a) for a in AXES), info.buttons


def silent(axes: tuple[int, ...]) -> bool:
    """Windows gives the middle of every axis until the wheel has sent its first report."""
    return set(axes[:4]) == {0x7FFF}


def pressed_percent(value: int, released: int, pressed: int) -> int:
    return round(100 * min(max((value - released) / (pressed - released), 0), 1))


def find_wheel(vid: int, pid: int) -> int | None:
    caps = JoyCaps()
    for i in range(ctypes.windll.winmm.joyGetNumDevs()):
        if ctypes.windll.winmm.joyGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) != 0:
            continue
        if (caps.vid, caps.pid) == (vid, pid) and read(i) is not None:
            return i
    return None


def clutch_axis(samples: list[tuple[int, ...]]) -> tuple[int, int, int] | None:
    """(axis, value released, value pressed) of the pedal in samples that end with it released.
    The axis that moved most, never X (steering). None when nothing moved a quarter of the range."""
    moved = [max(s[a] for s in samples) - min(s[a] for s in samples) for a in range(len(AXES))]
    axis = max(range(1, len(AXES)), key=lambda a: moved[a])
    if moved[axis] < 0x4000:
        return None
    released = samples[-1][axis]
    pressed = max((s[axis] for s in samples), key=lambda v: abs(v - released))
    return axis, released, pressed


def ini_text(vid: int, pid: int, axis: int, released: int, pressed: int) -> str:
    return (
        "; Written by tools/wheel_setup.py. Buttons count from 1; clutch_axis 1 to 6 = X Y Z R U V, 0 = no clutch pedal.\n"
        f"[wheel]\ndevice={vid:04X}:{pid:04X}\nclutch_axis={axis + 1}\nclutch_up={released}\nclutch_down={pressed}\n"
        f"shift_up={UP}\nshift_down={DOWN}\nfirst_gear={FIRST_GEAR}\nreverse={REVERSE}\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--game", type=Path, default=os.environ.get("DSF_GAME_DIR"), help="the game folder")
    parser.add_argument("--device", default="046D:C24F", help="the wheel's vendor:product (default: Logitech G29)")
    args = parser.parse_args(argv)
    if not args.game or not (Path(args.game) / "plugins").is_dir():
        parser.error("no plugins folder: pass --game with the game folder")
    vid, pid = (int(x, 16) for x in args.device.split(":"))
    device = find_wheel(vid, pid)
    if device is None:
        print(f"No wheel {args.device} found. Is it plugged in?")
        return 1
    print(
        "Press the clutch pedal ALL the way down and let go, a few times. Touch nothing else. (10 seconds)", flush=True
    )
    samples = []
    end = time.monotonic() + 10
    while time.monotonic() < end:
        state = read(device)
        if state and not silent(state[0]):
            samples.append(state[0])
        time.sleep(0.01)
    found = clutch_axis(samples) if samples else None
    if found is None:
        print("No pedal moved. Nothing was written; run this again.")
        return 1
    target = Path(args.game) / "plugins" / "dsfcars-wheel.ini"
    target.write_text(ini_text(vid, pid, *found), encoding="ascii")
    print(f"Clutch: axis {AXES[found[0]]}, {found[1]} released, {found[2]} pressed. Written to {target}")
    print("Now press the clutch again, move the lever through its gears and pull the paddles. (30 seconds)", flush=True)
    names = {FIRST_GEAR + i: f"gear {i + 1}" for i in range(6)} | {
        REVERSE: "reverse",
        UP: "paddle up",
        DOWN: "paddle down",
    }
    last, clutch, end = 0, 0, time.monotonic() + 30
    while time.monotonic() < end:
        state = read(device)
        if state:
            for button in range(1, 33):
                if state[1] & ~last & 1 << (button - 1):
                    print("  " + names.get(button, f"button {button} (not used)"), flush=True)
            last = state[1]
            now = 0 if silent(state[0]) else pressed_percent(state[0][found[0]], found[1], found[2])
            if abs(now - clutch) >= 25 or (now != clutch and now in (0, 100)):
                clutch = now
                print(f"  clutch {clutch}%", flush=True)
        time.sleep(0.01)
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

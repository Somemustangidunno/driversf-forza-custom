"""Set up a steering wheel's clutch pedal and lever for the plugin's [gearbox] (tools/asi/src/mod_gearbox.cpp).

A Logitech G29 needs no setup: this only shows its pedals, gears and paddles as you use them, to check them. For another
wheel it first finds the clutch (press it when it asks). It writes dsfcars-wheel.ini in the game's plugins folder, and what
it showed beside it as dsfcars-wheel.log. No questions to answer; Windows only.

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
    target = Path(args.game) / "plugins" / "dsfcars-wheel.ini"
    with target.with_suffix(".log").open("w", encoding="utf-8") as log:

        def say(text: str) -> None:
            print(text, flush=True)
            log.write(text + "\n")
            log.flush()

        return setup(device, vid, pid, target, say)


def setup(device: int, vid: int, pid: int, target: Path, say) -> int:
    if (vid, pid) == G29:
        found, pedals = (G29_PEDALS["clutch"], RELEASED, PRESSED), G29_PEDALS
    else:
        say(
            "Press the clutch ALL the way down and let go, a few times. Nothing else, and end with it released. (10 seconds)"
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
            say("No pedal moved. Nothing was written; run this again.")
            return 1
        pedals = {"clutch": found[0]}
    target.write_text(ini_text(vid, pid, *found), encoding="ascii")
    say(f"Written to {target}")
    say(f"Press each pedal ({', '.join(pedals)}), move the lever through its gears and pull the paddles. (40 seconds)")
    names = {FIRST_GEAR + i: f"gear {i + 1}" for i in range(6)} | {
        REVERSE: "reverse",
        UP: "paddle up",
        DOWN: "paddle down",
    }
    last, shown, end = 0, dict.fromkeys(pedals, 0), time.monotonic() + 40
    while time.monotonic() < end:
        state = read(device)
        if state and not silent(state[0]):
            for button in range(1, 33):
                if state[1] & ~last & 1 << (button - 1):
                    say("  " + names.get(button, f"button {button} (not used)"))
            last = state[1]
            for pedal, axis in pedals.items():
                now = pressed_percent(state[0][axis], found[1], found[2])
                if abs(now - shown[pedal]) >= 25 or (now != shown[pedal] and now in (0, 100)):
                    shown[pedal] = now
                    say(f"  {pedal} {now}%")
        time.sleep(0.01)
    say("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

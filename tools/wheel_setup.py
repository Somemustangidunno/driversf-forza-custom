"""Set up a steering wheel for Driver: San Francisco with the plugin's real gearboxes (tools/asi/src/mod_gearbox.cpp).

It asks for one control after the other (turn the wheel, press the gas, pull a paddle ...) and writes
  plugins/dsfcars-wheel.ini          pedals, paddles, lever and handbrake, for the plugin
  Input/0x<vendor>/0x<product>/      the game's own buttons for the wheel, when the game has none for it
  plugins/dsfcars-wheel-report.txt   all of it in one file: send it in and the wheel is set up by itself for everybody
A Logitech G29 needs no setup, and a wheel with a file in tools/wheels gets that one: both are only checked. A shifter or a
handbrake with a cable of its own is found too. Windows only.

    wheel-setup.cmd                            (or: python tools/wheel_setup.py --game "E:/Driver San Francisco")
    wheel-setup.cmd --new                      ask for everything, also when the wheel is known
    wheel-setup.cmd --author-controls          G29: the mod author's buttons and force feedback (dsfforza/build/wheelcontrols.py)
    wheel-setup.cmd --game-controls            G29: the game's own again
"""

from __future__ import annotations

import argparse
import configparser
import ctypes
import os
import re
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

AXES = "XYZRUV"
STEERING = 0  # X on every wheel
MOVED = 0x4000  # a quarter of an axis: less is noise or a brushed pedal
G29 = "046D:C24F"
G29_VALUES = {
    "device": G29,
    "clutch_axis": 2,  # its report: byte 8, the gas is byte 6 (Z) and the brake byte 7 (R)
    "clutch_up": 65535,
    "clutch_down": 0,
    "shift_up": 5,
    "shift_down": 6,
    "first_gear": 13,
    "reverse": 19,
}
G29_PEDALS = {"gas": (2, 65535, 0), "brake": (3, 65535, 0)}  # only shown: the game reads them itself
PROFILES = Path(__file__).resolve().parent / "wheels"
MARK = "# Written by tools/wheel_setup.py"

# What the game's buttons are asked as: (key, the question, the game's actions). Taken in the G29's file, which the game brings.
BUTTONS = (
    ("confirm", "the button for YES / confirm", "Menu_Select Movie_Skip Dare_Accept MissionPreivew_Accept MissionPreview_Skip MissionComplete_Continue"),
    ("back", "the button for NO / back", "Menu_Cancel Dare_Cancel MissionPreview_Reject MissionComplete_Retry"),
    ("handbrake", "the HANDBRAKE button (also with a handbrake lever)", "Vehicle_HandBrake"),
    ("ram", "the button for RAM", "Activate_Ram"),
    ("boost", "the button for BOOST", "Activate_Boost"),
    ("shift", "the button to SHIFT (leave the car, and enter one)", "Zap_In Zap_In_Alt"),
    ("cancel", "the button to LOOK BACK (and to cancel a shift)", "Camera_LookBack Zap_Cancel"),
    ("return", "the button to RETURN to your car while shifting", "Zap_Return"),
    ("up", "the button to go UP while shifting", "Zap_Up"),
    ("down", "the button to go DOWN while shifting", "Zap_Down"),
    ("swap", "the button to SWAP cars", "Car_Swap1 Car_Swap2 Zap_Swap"),
    ("throw", "the button to THROW a car while shifting", "Zap_Attack"),
    ("use", "the button for FOCUS (and opening a boot)", "Focus Open_Trunk HeliCam_Scan_Vehicle"),
    ("map", "the button to zoom the MAP", "Zoom_Minimap"),
)  # fmt: skip
PADDLES = {  # the actions the paddles have beside the gears, as (down, up) or the other way round
    "Zap_Move_BackForward": ("shift_down", "shift_up"),
    "HeliCam_Move_BackForward": ("shift_down", "shift_up"),
    "Vehicle_Detach_Waggle_Horz": ("shift_up", "shift_down"),
}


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


State = tuple[tuple[int, ...], int]  # the six axes, the buttons
Snapshot = dict[str, State]  # {"VID:PID": its state}


class Devices:
    """Every connected game controller, through winmm as the plugin reads them."""

    def __init__(self) -> None:
        self.index: dict[str, int] = {}
        self.names: dict[str, str] = {}
        caps, winmm = JoyCaps(), ctypes.windll.winmm
        for i in range(winmm.joyGetNumDevs()):
            if winmm.joyGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0 and self._read(i) is not None:
                key = f"{caps.vid:04X}:{caps.pid:04X}"
                if key not in self.index:
                    self.index[key] = i
                    self.names[key] = self._name(caps)

    @staticmethod
    def _name(caps: JoyCaps) -> str:
        """The name in the registry (winmm itself only says "Microsoft PC-joystick driver")."""
        import winreg

        path = rf"System\CurrentControlSet\Control\MediaProperties\PrivateProperties\Joystick\OEM\VID_{caps.vid:04X}&PID_{caps.pid:04X}"
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(root, path) as key:
                    return str(winreg.QueryValueEx(key, "OEMName")[0])
            except OSError:
                continue
        return caps.name

    @staticmethod
    def _read(device: int) -> State | None:
        info = JoyInfoEx(size=ctypes.sizeof(JoyInfoEx), flags=0xFF)
        if ctypes.windll.winmm.joyGetPosEx(device, ctypes.byref(info)) != 0:
            return None
        return tuple(getattr(info, a) for a in AXES), info.buttons

    def read(self) -> Snapshot:
        states = ((key, self._read(i)) for key, i in self.index.items())
        return {key: state for key, state in states if state is not None and (state[1] or not silent(state[0]))}


def silent(axes: tuple[int, ...]) -> bool:
    """Windows gives the middle of every axis until the device has sent its first report."""
    return set(axes[:4]) == {0x7FFF}


def pressed_percent(value: int, released: int, pressed: int) -> int:
    return round(100 * min(max((value - released) / (pressed - released), 0), 1))


def moved_axis(samples: list[tuple[int, ...]], skip: tuple[int, ...] = ()) -> tuple[int, int, int] | None:
    """(axis, value released, value pressed) of the control in samples that begin and end with it released: the axis that moved most.
    None when nothing moved a quarter of the range."""
    span = [max(s[a] for s in samples) - min(s[a] for s in samples) if a not in skip else 0 for a in range(len(AXES))]
    axis = max(range(len(AXES)), key=lambda a: span[a])
    if span[axis] < MOVED:
        return None
    released = samples[-1][axis]
    return axis, released, max((s[axis] for s in samples), key=lambda v: abs(v - released))


@dataclass
class Asker:
    """Asks for a control and watches the devices until it was used."""

    read: Callable[[], Snapshot]
    say: Callable[[str], None]
    skipped: Callable[[], bool] = lambda: False  # Enter was pressed
    clock: Callable[[], float] = time.monotonic
    wait: Callable[[float], None] = time.sleep

    def button(self, question: str, seconds: float = 20) -> tuple[str, int] | None:
        """(device, 1-based button) of the next press, None when there was none."""
        self.say(f"Press {question}.")
        end, before = self.clock() + seconds, {k: s[1] for k, s in self.read().items()}
        while self.clock() < end and not self.skipped():
            for device, (_, buttons) in self.read().items():
                new = buttons & ~before.get(device, buttons)
                before[device] = buttons
                if new:
                    found = (new & -new).bit_length()
                    self.say(f"  button {found}")
                    self.wait(0.3)
                    return device, found
            self.wait(0.01)
        self.say("  skipped")
        return None

    def axis(
        self, question: str, skip: dict[str, tuple[int, ...]], seconds: float = 20
    ) -> tuple[str, int, int, int] | None:
        """(device, axis, released, pressed) of the control that was moved and let go again."""
        self.say(f"{question}.")
        samples: dict[str, list[tuple[int, ...]]] = {}
        end, still = self.clock() + seconds, None
        while self.clock() < end and not self.skipped():
            for device, (axes, _) in self.read().items():
                if not silent(axes):
                    samples.setdefault(device, []).append(axes)
            best = None
            for device, s in samples.items():
                hit = moved_axis([s[0], *s], skip.get(device, ()))
                if hit and (best is None or abs(hit[2] - hit[1]) > abs(best[3] - best[2])):
                    best = (device, *hit)
            now = self.clock()
            if best is not None:
                device, axis, released, pressed = best
                start = samples[device][0][axis]
                if abs(released - start) > abs(pressed - start) / 8:  # not let go yet
                    still = None
                elif still is None:
                    still = now
                elif now - still > 1.0:
                    self.say(f"  axis {AXES[axis]}, {released} released, {pressed} pressed")
                    return best
            self.wait(0.01)
        self.say("  skipped")
        return None


@dataclass
class Setup:
    values: dict[str, object] = field(default_factory=dict)  # [wheel], as the plugin reads it
    buttons: dict[str, int] = field(default_factory=dict)  # BUTTONS' keys: 1-based, 0 for none
    notes: list[str] = field(default_factory=list)


def interview(ask: Asker, game_knows: Callable[[str], bool]) -> Setup | None:
    """Every control of an unknown wheel. game_knows: whether the game has a file for the device."""
    out = Setup()
    found = ask.axis("Turn the STEERING WHEEL to the right and back to the middle", {})
    if found is None:
        ask.say("No wheel moved. Is it plugged in? Nothing was written.")
        return None
    wheel = found[0]
    out.values["device"] = wheel
    if found[1] != STEERING:
        out.notes.append(f"steers on axis {AXES[found[1]]}, not X: the game cannot steer with it")
    known = game_knows(wheel)
    skip = {wheel: (found[1],)}
    for pedal, question in (("gas", "GAS"), ("brake", "BRAKE"), ("clutch", "CLUTCH")):
        extra = " (Enter if the wheel has none)" if pedal == "clutch" else ""
        hit = ask.axis(f"Press the {question} pedal all the way down and let go{extra}", skip)
        if hit is None:
            if pedal == "clutch":
                out.values["clutch_axis"] = 0
            else:
                out.notes.append(f"no {pedal} pedal found")
            continue
        device, axis, released, pressed = hit
        if device != wheel:
            out.notes.append(f"the {pedal} pedal is a device of its own ({device}): not supported yet")
            continue
        if pedal == "clutch" or not known:  # a wheel the game knows has its pedals right
            out.values |= {f"{pedal}_axis": axis + 1, f"{pedal}_up": released, f"{pedal}_down": pressed}
        if pedal == "brake" and axis == out.values.get("gas_axis", 0) - 1:
            out.notes.append("gas and brake share one axis (combined pedals): pressing both does nothing")
        if pedal != "gas":  # the brake may share the gas pedal's axis, the clutch no other
            skip[wheel] += (axis,)
    for key, question in (("shift_up", "the RIGHT paddle (gear up)"), ("shift_down", "the LEFT paddle (gear down)")):
        hit = ask.button(question)
        if hit and hit[0] == wheel:
            out.values[key] = hit[1]
        else:
            out.values[key] = 0
            out.notes.append(f"no {key} on the wheel")
    first = ask.button("the lever into FIRST gear (Enter if you have none)")
    if first:
        second = ask.button("the lever into SECOND gear")
        reverse = ask.button("the lever into REVERSE")
        out.values["first_gear"] = first[1]
        out.values["reverse"] = reverse[1] if reverse else 0
        if first[0] != wheel:
            out.values["shifter"] = first[0]
        if second != (first[0], first[1] + 1):
            out.notes.append(f"the gears are not one button after the other: {first}, {second}")
    else:
        out.values |= {"first_gear": 0, "reverse": 0}
    lever = ask.axis("Pull the HANDBRAKE LEVER and let go (Enter if you have none)", skip)
    if lever:
        device, axis, released, pressed = lever
        out.values |= {"handbrake_axis": axis + 1, "handbrake_up": released, "handbrake_down": pressed}
        if device != wheel:
            out.values["handbrake"] = device
    if not known:
        ask.say("Now the game's buttons. Enter skips one you do not want; two may be the same button.")
        for key, question, _ in BUTTONS:
            hit = ask.button(question)
            out.buttons[key] = hit[1] if hit and hit[0] == wheel else 0
    return out


def ini_text(setup: Setup) -> str:
    lines = [
        "; Written by tools/wheel_setup.py. Buttons count from 1; axes 1 to 6 = X Y Z R U V, 0 = none; up and down: released and pressed.",
        *(f"; {note}" for note in setup.notes),
        "[wheel]",
        *(f"{k}={v}" for k, v in setup.values.items()),
    ]
    if setup.buttons:
        lines += ["", "[buttons]", *(f"{k}={v}" for k, v in setup.buttons.items())]
    return "\n".join(lines) + "\n"


def read_setup(text: str) -> Setup:
    ini = configparser.ConfigParser()
    ini.read_string(text)
    buttons = {k: int(v) for k, v in ini["buttons"].items()} if ini.has_section("buttons") else {}
    return Setup(dict(ini["wheel"].items()), buttons)


def profile(device: str, folder: Path = PROFILES) -> Setup | None:
    path = folder / (device.replace(":", "_") + ".ini")
    return read_setup(path.read_text(encoding="utf-8")) if path.is_file() else None


def input_folder(game: Path, device: str) -> Path:
    vid, pid = device.lower().split(":")
    return Path(game) / "Input" / f"0x{vid}" / f"0x{pid}"


def control_set(template: str, setup: Setup) -> str:
    """The game's control file of the G29 with this wheel's buttons in it. The pedals stay the G29's: the plugin puts the wheel's there."""
    use = {action: setup.buttons.get(key, 0) for key, _, actions in BUTTONS for action in actions.split()}
    out, action, turn = [], "", 0
    for line in template.replace("\r\n", "\n").split("\n"):
        if m := re.match(r"\s*ACTION\s+(\S+)", line):
            action, turn = m[1], 0
        elif m := re.match(r"(\s*)BUTTON_DI_\d+\s*$", line):
            if action in PADDLES:
                button = int(setup.values.get(PADDLES[action][turn], 0))
                turn += 1
            else:
                button = use.get(action, 0)
            line = f"{m[1]}BUTTON_DI_{button:02d}" if 1 <= button <= 32 else f"{m[1]}NULL"
        out.append(line)
    return "\r\n".join([MARK + " from the G29's file", *out])


def write(game: Path, out: Path, setup: Setup, say: Callable[[str], None]) -> None:
    """The plugin's file, and the game's for a wheel it has none for. `out`: where to write, the game folder but for a test."""
    ini = out / "plugins" / "dsfcars-wheel.ini"
    ini.parent.mkdir(parents=True, exist_ok=True)
    ini.write_text(ini_text(Setup(setup.values, {}, setup.notes)), encoding="ascii", errors="replace")
    say(f"Written: {ini}")
    if not setup.buttons:
        return
    folder, source = input_folder(out, str(setup.values["device"])), input_folder(game, G29)
    target = folder / "ControlSet3.txt"
    if target.is_file() and not target.read_text(encoding="latin-1").startswith(MARK):
        say(f"Left as it is (the game's own): {target}")
        return
    if not (source / "ControlSet3.txt").is_file():
        say(f"The game's G29 file is missing ({source}): the buttons were not written.")
        return
    folder.mkdir(parents=True, exist_ok=True)
    text = control_set((source / "ControlSet3.txt").read_text(encoding="latin-1"), setup)
    target.write_bytes(text.encode("latin-1"))
    if not (folder / "ForceFeedback.ini").is_file():
        shutil.copyfile(source / "ForceFeedback.ini", folder / "ForceFeedback.ini")
    say(f"Written: {folder}")


def check(ask: Asker, setup: Setup, seconds: float = 40) -> None:
    """Shows the pedals, gears and paddles as they are used."""
    v = {k: int(x) for k, x in setup.values.items() if k not in ("device", "shifter", "handbrake")}
    wheel, shifter = str(setup.values["device"]), str(setup.values.get("shifter", setup.values["device"]))
    pedals = {
        p: (v[f"{p}_axis"] - 1, v[f"{p}_up"], v[f"{p}_down"]) for p in ("gas", "brake", "clutch") if v.get(f"{p}_axis")
    }
    if wheel == G29:
        pedals = G29_PEDALS | pedals
    names = {(shifter, v["first_gear"] + i): f"gear {i + 1}" for i in range(6)} if v.get("first_gear") else {}
    names |= {(wheel, v[k]): label for k, label in (("shift_up", "paddle up"), ("shift_down", "paddle down")) if k in v}
    if v.get("reverse"):
        names[(shifter, v["reverse"])] = "reverse"
    ask.say(f"Now try it: each pedal, the lever through its gears, the paddles. ({seconds:.0f} seconds, Enter ends it)")
    last: dict[str, int] = {}
    shown = dict.fromkeys(pedals, 0)
    end = ask.clock() + seconds
    while ask.clock() < end and not ask.skipped():
        for device, (axes, buttons) in ask.read().items():
            for button in range(1, 33):
                if buttons & ~last.get(device, buttons) & 1 << (button - 1):
                    ask.say("  " + names.get((device, button), f"button {button}"))
            last[device] = buttons
            if device != wheel or silent(axes):
                continue
            for pedal, (axis, up, down) in pedals.items():
                now = pressed_percent(axes[axis], up, down)
                if abs(now - shown[pedal]) >= 25 or (now != shown[pedal] and now in (0, 100)):
                    shown[pedal] = now
                    ask.say(f"  {pedal} {now}%")
        ask.wait(0.01)


def enter_pressed() -> bool:
    import msvcrt

    hit = False
    while msvcrt.kbhit():
        hit |= msvcrt.getwch() in "\r\n"
    return hit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, prog="wheel-setup"
    )
    parser.add_argument("--game", type=Path, default=os.environ.get("DSF_GAME_DIR"), help="the game folder")
    parser.add_argument("--new", action="store_true", help="ask for every control, also of a wheel that is known")
    parser.add_argument("--out", type=Path, help="write into this folder and not into the game (to try the tool)")
    layout = parser.add_mutually_exclusive_group()
    layout.add_argument(
        "--author-controls",
        action="store_true",
        help="Logitech G29: the mod author's controls, and nothing else is set up (handbrake 1, ram 8, boost 7, map 12: the paddles only "
        "shift; softer effects)",
    )
    layout.add_argument("--game-controls", action="store_true", help="Logitech G29: the game's own controls again")
    args = parser.parse_args(argv)
    if not args.game or not (Path(args.game) / "plugins").is_dir():
        parser.error("no plugins folder: pass --game with the game folder")
    if args.author_controls or args.game_controls:
        return controls(Path(args.game), author=args.author_controls)
    game, out = Path(args.game), args.out or Path(args.game)
    report = out / "plugins" / "dsfcars-wheel-report.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []

    def say(text: str) -> None:
        print(text, flush=True)
        lines.append(text)

    devices = Devices()
    for key, name in devices.names.items():
        say(f"Found {key} {name}")
    if not devices.index:
        say("No wheel found. Is it plugged in and switched on?")
        return 1
    ask = Asker(devices.read, say, enter_pressed)
    setup = None
    if not args.new:
        known = [(key, Setup(dict(G29_VALUES)) if key == G29 else profile(key)) for key in devices.index]
        setup = next((s for _, s in known if s), None)
    if setup is not None:
        say(f"{setup.values['device']} is a wheel this tool knows: nothing to set up.")
        if setup.values["device"] == G29:
            say("Boost and ram are on the paddles too. For the mod author's buttons: wheel-setup.cmd --author-controls")
    else:
        # with --out nothing in the game counts as known, so the whole of it can be tried on any wheel
        setup = interview(
            ask, lambda key: not args.out and input_folder(game, key).is_dir() and not ours(input_folder(game, key))
        )
        if setup is None:
            return 1
    write(game, out, setup, say)
    check(ask, setup)
    for note in setup.notes:
        say(f"Note: {note}")
    log = "".join(f"; {line}\n" for line in lines)
    report.write_text(ini_text(setup) + "\n; --- what was shown ---\n" + log, encoding="utf-8")
    print(f"Done. To have this wheel supported for everybody, send in this file: {report}")
    return 0


def controls(game: Path, *, author: bool) -> int:
    """--author-controls and --game-controls."""
    from dsfforza.build import wheelcontrols

    try:
        done = wheelcontrols.apply(game) if author else wheelcontrols.restore(game)
    except (wheelcontrols.WheelControlsError, OSError) as error:
        print(f"Nothing was changed: {error}")
        return 1
    if author:
        print(
            "The mod author's G29 controls are in: handbrake 1 (X), ram 8, boost 7, map 12, effects at 35%."
            if done
            else "They are in already."
        )
        print("The game's own come back with: wheel-setup.cmd --game-controls")
    else:
        print(
            "The game's own G29 controls are back."
            if done
            else "The author's controls were not in: nothing to put back."
        )
    return 0


def ours(folder: Path) -> bool:
    path = folder / "ControlSet3.txt"
    return path.is_file() and path.read_text(encoding="latin-1").startswith(MARK)


if __name__ == "__main__":
    sys.exit(main())

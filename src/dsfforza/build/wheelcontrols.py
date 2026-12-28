"""The mod author's Logitech G29 controls, on top of the game's own file: ram, boost and the map off the shift paddles and their neighbours, the
handbrake on X, softer effects. The game gives the paddles (5 and 6) to boost and ram too, which the plugin's gearbox shifts with.

    wheel-setup.cmd --author-controls      # or: uv run dsff install --author-controls
    wheel-setup.cmd --game-controls        # the game's own back
"""

from __future__ import annotations

import re
from pathlib import Path

FOLDER = Path("Input") / "0x046d" / "0xc24f"  # the G29
CONTROLS, FEEDBACK = "ControlSet3.txt", "ForceFeedback.ini"
KEPT = ".before-author-controls"  # the game's own files, beside ours
BUTTONS = {"Vehicle_HandBrake": 1, "Activate_Ram": 8, "Activate_Boost": 7, "Zoom_Minimap": 12}  # the game's: 7, 6, 5, 8
EFFECT_STRENGTH = 35  # the game's: 50


class WheelControlsError(Exception):
    pass


def with_buttons(text: str) -> str:
    """The game's control file with BUTTONS in it, all else as it was."""
    for action, button in BUTTONS.items():
        pattern = (
            rf"(^ACTION[ \t]+{action}[ \t]*\r?\n[ \t]*BUTTON[ \t]*\r?\n[ \t]*)(?:BUTTON_DI_\d+|NULL)(?=[ \t]*\r?$)"
        )
        text, found = re.subn(pattern, rf"\g<1>BUTTON_DI_{button:02d}", text, flags=re.M)
        if found != 1:
            raise WheelControlsError(f"{CONTROLS} has no {action} as the game's own file has it")
    return text


def with_feedback(text: str) -> str:
    text, found = re.subn(r"(?m)^(Effect_Strength=)\d+", rf"\g<1>{EFFECT_STRENGTH}", text)
    if found != 1:
        raise WheelControlsError(f"{FEEDBACK} has no Effect_Strength")
    return text


def apply(game: Path) -> bool:
    """The controls written into the game's G29 files, the files kept beside them; False when they are as wanted already."""
    folder, new = Path(game) / FOLDER, {}
    for name, change in ((CONTROLS, with_buttons), (FEEDBACK, with_feedback)):
        path = folder / name
        if not path.is_file():
            raise WheelControlsError(f"the game has no G29 file {path}")
        old = path.read_bytes()
        changed = change(old.decode("latin-1")).encode("latin-1")
        if changed != old:
            new[path] = (old, changed)
    for path, (old, changed) in new.items():
        kept = path.with_name(path.name + KEPT)
        if not kept.exists():  # the first time only: the player's own files, not ours
            kept.write_bytes(old)
        path.write_bytes(changed)
    return bool(new)


def restore(game: Path) -> bool:
    """The files apply kept, back in their place; False when there are none."""
    kept = [p for p in (Path(game) / FOLDER / (name + KEPT) for name in (CONTROLS, FEEDBACK)) if p.is_file()]
    for path in kept:
        path.replace(path.with_name(path.name.removesuffix(KEPT)))
    return bool(kept)

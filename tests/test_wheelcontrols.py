"""The mod author's G29 controls: only their own settings change, and the game's files come back."""

import tempfile
import unittest
from pathlib import Path

from dsfforza.build import wheelcontrols as wc

EOL = bytes((13, 10))


def action(name: str, *buttons: str, kind: str = "BUTTON", gap: str = " ") -> list[str]:
    return [f"ACTION{gap}{name}", f" {kind}", *(f" {b}" for b in buttons), "END", ""]


GAME = EOL.join(
    line.encode("ascii")
    for line in (
        *action("Menu_Select", "BUTTON_DI_04"),
        *action("Vehicle_HandBrake", "BUTTON_DI_07"),
        *action("Activate_Ram", "BUTTON_DI_06", gap="  "),
        *action("Activate_Boost", "BUTTON_DI_05"),
        *action("Zoom_Minimap", "BUTTON_DI_08"),
        *action("Zap_Move_BackForward", "BUTTON_DI_06", "BUTTON_DI_05", kind="AXIS"),
    )
)
FEEDBACK = EOL.join((b"SelfCentering_Strength=50", b"Effect_Strength=50", b"GlobalEnable=1", b""))


class WheelControls(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.game = Path(tmp.name)
        self.folder = self.game / wc.FOLDER
        self.folder.mkdir(parents=True)
        (self.folder / wc.CONTROLS).write_bytes(GAME)
        (self.folder / wc.FEEDBACK).write_bytes(FEEDBACK)

    def test_sets_its_own_settings_and_no_other(self):
        self.assertTrue(wc.apply(self.game))
        got = (self.folder / wc.CONTROLS).read_bytes().split(EOL)
        changed = [b.strip() for a, b in zip(GAME.split(EOL), got, strict=True) if a != b]
        self.assertEqual(changed, [b"BUTTON_DI_01", b"BUTTON_DI_08", b"BUTTON_DI_07", b"BUTTON_DI_12"])
        self.assertEqual(
            (self.folder / wc.FEEDBACK).read_bytes(), FEEDBACK.replace(b"Effect_Strength=50", b"Effect_Strength=35")
        )
        self.assertFalse(wc.apply(self.game))

    def test_the_games_files_come_back(self):
        wc.apply(self.game)
        self.assertTrue(wc.restore(self.game))
        self.assertEqual((self.folder / wc.CONTROLS).read_bytes(), GAME)
        self.assertEqual((self.folder / wc.FEEDBACK).read_bytes(), FEEDBACK)
        self.assertEqual(len(list(self.folder.iterdir())), 2)
        self.assertFalse(wc.restore(self.game))

    def test_an_unknown_file_changes_nothing(self):
        (self.folder / wc.FEEDBACK).write_bytes(b"other=1")
        with self.assertRaises(wc.WheelControlsError):
            wc.apply(self.game)
        self.assertEqual((self.folder / wc.CONTROLS).read_bytes(), GAME)


if __name__ == "__main__":
    unittest.main()

"""dsff install --patches-only: the patches into a game that is set up, no car touched (the SFPD fork)."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dsfforza.build import felonypatch, install, install_ops, speedpatch, wheelcontrols


class PatchesOnly(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.game = Path(folder.name)
        (self.game / "Driver.exe").write_bytes(b"exe")
        self.guard = self.game / "guard.asi"
        self.guard.write_bytes(b"guard")

    def run_it(self, *extra, named=(), felony=(), running=False):
        out = io.StringIO()
        with (
            mock.patch.object(felonypatch, "problems", return_value=list(felony)),
            mock.patch.object(felonypatch, "apply", return_value=["a.lua"]) as patched,
            mock.patch.object(speedpatch, "problems", return_value=[]),
            mock.patch.object(speedpatch, "apply", return_value=[]) as uncapped,
            mock.patch.object(install_ops, "game_running", return_value=running),
            mock.patch.object(install_ops, "crash_guard_file", return_value=self.guard),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
        ):
            code = install.main(["--patches-only", *named, "--game", str(self.game), *extra])
        return code, patched.called, uncapped.called, out.getvalue()

    def test_all_three(self):
        code, patched, uncapped, out = self.run_it()
        self.assertEqual((code, patched, uncapped), (0, True, True))
        self.assertEqual((self.game / "plugins" / "dsf_replayguard.asi").read_bytes(), b"guard")
        self.assertIn("already the latest", out)

    def test_only_the_ones_named(self):
        self.assertEqual(self.run_it(named=["speed"])[:3], (0, False, True))
        self.assertFalse((self.game / "plugins").exists())
        self.assertEqual(self.run_it(named=["crash-guard"])[:3], (0, False, False))
        self.assertTrue((self.game / "plugins" / "dsf_replayguard.asi").is_file())

    def test_the_wheel_controls_only_when_named(self):
        with mock.patch.object(wheelcontrols, "apply", return_value=True) as controls:
            self.run_it()
            controls.assert_not_called()
            self.assertEqual(self.run_it(named=["controls"])[:3], (0, False, False))
            controls.assert_called_once_with(self.game)

    def chosen(self, *answers):
        with mock.patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(io.StringIO()):
            return install.choose_options(install.build_parser())

    def test_the_menu_picks_them_one_by_one(self):
        patches = ["m5"]
        self.assertEqual(self.chosen(*patches, ""), ["--patches-only", "felony", "menu", "speed", "crash-guard"])
        self.assertEqual(self.chosen(*patches, "1 2 5", ""), ["--patches-only", "speed", "crash-guard", "controls"])
        self.assertEqual(
            self.chosen(*patches, "1 2 3 4", "", "3", ""), ["--patches-only", "speed"]
        )  # none chosen: it asks again
        self.assertEqual(self.chosen("m9", "m", "m1", ""), [])  # an unknown one is ignored

    def test_one_that_cannot_be_done_leaves_the_others(self):
        code, patched, uncapped, out = self.run_it(felony=["Felony Rework is not installed"])
        self.assertEqual((code, patched, uncapped), (1, False, True))
        self.assertIn("not installed", out)

    def test_a_dry_run_and_a_running_game_change_nothing(self):
        self.assertEqual(self.run_it("--dry-run")[:3], (0, False, False))
        self.assertEqual(self.run_it(running=True)[:3], (1, False, False))
        self.assertFalse((self.game / "plugins").exists())


if __name__ == "__main__":
    unittest.main()

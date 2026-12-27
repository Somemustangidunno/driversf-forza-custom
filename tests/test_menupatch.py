"""dsff install --menu-extras: the mod menu patched from its own file, put back exactly, and left alone when it is not the one we know (the SFPD fork)."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from dsfforza.build import car_id_table, felonypatch, install, install_ops, menupatch, speedpatch


def menu_file(which: str) -> bytes:
    """A file that has what the patch looks for (which: old) or leaves (new), where it looks for it, with the menu's CRLF."""
    lines: list[str] = []
    for hunk in felonypatch.patches(menupatch.MENU.patches)[0].hunks:
        at = hunk.start if which == "old" else hunk.new_start
        lines += [f"-- {i}" for i in range(len(lines), at - 1)] + getattr(hunk, which)
    return "\r\n".join([*lines, ""]).encode("utf-8")


class MenuExtras(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.game = Path(folder.name)
        (self.game / "Driver.exe").write_bytes(b"exe")
        self.menu = self.game / menupatch.MENU.marker
        self.table = self.game / car_id_table.TABLE
        stats = self.game / "Common" / "LuaScripts" / "vehiclestats" / "vehiclestats.lua"
        stats.parent.mkdir(parents=True)
        stats.write_text(
            'vehicleStats = {\n  [7] = {\n    Picture1 = "Old_Car",\n    Year = "1970"\n  }\n}\n', encoding="utf-8"
        )
        added = self.game / "Common" / "UserLuaScripts" / "dsfcars" / "packages.lua"
        added.parent.mkdir(parents=True)
        added.write_text('[1000] = { host = 1, key = "police.fm4.X", media = "X", name = "New Car", ', encoding="utf-8")

    def test_there_and_back(self):
        self.menu.write_bytes(menu_file("old"))
        self.assertEqual(menupatch.apply(self.game), ["Common/UserLuaScripts/mo_mods.lua"])
        patched = self.menu.read_bytes()
        self.assertIn(b"Suspect by ID", patched)
        self.assertNotIn(b"\n", patched.replace(b"\r\n", b""))
        self.assertEqual(
            self.table.read_text(encoding="utf-8").splitlines()[1:],
            ["   7  base game OLD CAR (1970)", "1000  police    NEW CAR"],
        )
        self.assertEqual(menupatch.apply(self.game), [])
        menupatch.restore(self.game)
        self.assertEqual(self.menu.read_bytes(), menu_file("old"))
        self.assertFalse(self.table.exists())

    def installed(self, *, asked: bool) -> str:
        run = install.Run.__new__(install.Run)
        run.args = SimpleNamespace(menu_extras=asked)
        run.reporter = SimpleNamespace(stage=lambda *_a: None)
        run.summary = SimpleNamespace(notes=[])
        with mock.patch.object(install, "log"):
            said = run.menu_extras(self.game)
        self.notes = run.summary.notes
        return said

    def test_only_when_asked_then_kept_up(self):
        self.menu.write_bytes(menu_file("old"))
        self.assertEqual(self.installed(asked=False), "")
        self.assertEqual(self.menu.read_bytes(), menu_file("old"))
        self.assertIn("extras", self.installed(asked=True))
        self.table.unlink()
        self.installed(asked=False)  # a later install: the list of its cars
        self.assertTrue(self.table.exists())

    def test_no_menu_or_another_version_does_not_stop_the_install(self):
        self.assertIn("NOT added", self.installed(asked=True))
        self.assertIn("not installed", self.notes[0])
        self.menu.write_bytes(b"another menu\r\n")
        self.assertIn("NOT added", self.installed(asked=True))
        self.assertEqual(self.menu.read_bytes(), b"another menu\r\n")

    def test_patches_only(self):
        """With the menu it gets the extras; without it that is said and is no failure."""
        for there in (False, True):
            if there:
                self.menu.write_bytes(menu_file("old"))
            out = io.StringIO()
            with (
                mock.patch.object(felonypatch, "problems", return_value=[]),
                mock.patch.object(felonypatch, "apply", wraps=felonypatch.apply) as patched,
                mock.patch.object(speedpatch, "problems", return_value=["no"]),
                mock.patch.object(install_ops, "game_running", return_value=False),
                contextlib.redirect_stdout(out),
            ):
                patched.side_effect = lambda _game, mod=None: mock.DEFAULT if mod else []
                install.main(["--patches-only", "--no-crash-guard", "--game", str(self.game)])
            self.assertIn("mo_mods.lua" if there else "the mod menu is not installed", out.getvalue())


if __name__ == "__main__":
    unittest.main()

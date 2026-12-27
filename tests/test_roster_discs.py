"""The main and the police build don't read the FM3 discs: a disc's car goes before a DLC pack's, so FM3's Porsches took the
place of the FM4 pack's (2026-12-27)."""

from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from dsfforza.build import forza_roster, install


class RosterDiscs(unittest.TestCase):
    def test_fm3_is_left_to_its_own_build(self):
        discs = [forza_roster.Disc(Path(f"{g}.iso"), g) for g in ("FH1", "FM3", "FM4")]
        run = SimpleNamespace(isos=[d.path for d in discs], args=SimpleNamespace(list=None, car=None))
        owner = next(c for c in vars(install).values() if isinstance(c, type) and "roster_isos" in vars(c))
        with mock.patch.object(forza_roster, "identify_all", return_value=discs):
            self.assertEqual(owner.roster_isos(run), [Path("FH1.iso"), Path("FM4.iso")])
            run.args.car = ["POR_911Turbo_82"]
            self.assertEqual(owner.roster_isos(run), run.isos)


if __name__ == "__main__":
    unittest.main()

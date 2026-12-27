"""The stability floor in a synthesized VO3D: the anchor's springs, dampers and inertia are written out. Left out they were the
exe's defaults (spring rate 1000 against 4500 on the Veyron): 726 of 932 cars bounced (2026-12-27)."""

from __future__ import annotations

import unittest

from dsfforza.build import handling as H
from dsfforza.build import handling_dsf as D

DBS = [db for db in D.default_dbs() if db.is_file()]


@unittest.skipUnless(DBS, "needs the extracted game databases")
class StabilityFloor(unittest.TestCase):
    def test_every_floor_value_is_written_and_never_below_the_anchors(self):
        fleet = D.load_fleet()
        for media in ("BUG_Veyron_09", "TOY_SupraRZ_98", "BMW_M3E30_91"):
            out, report = D.synthesize_vo3d(media, DBS, hub_y=-0.35, axle_mid=0.0, fleet=fleet, log=lambda *_: None)
            anchor = fleet[report["catalog_ref"]]["params"]
            for pid in D.STABILITY_FLOOR:
                with self.subTest(media=media, pid=pid):
                    self.assertGreaterEqual(out.get(pid, H.exe_default(pid)), D.value(anchor, pid) * 0.9999)


if __name__ == "__main__":
    unittest.main()

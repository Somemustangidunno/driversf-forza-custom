"""Hand-set plates (plates.PLATE_PLACEMENT): what the table says reaches the placement (the SFPD fork)."""

import unittest
from unittest import mock

import numpy as np

from dsfforza.convert import plates


class PlateByHand(unittest.TestCase):
    def test_no_recess_reaches_the_window_search(self):
        """The rebase onto v1.0.2 dropped the argument: the F430's plate went up to its badge."""
        host = plates.HostPlate("rear", (0.0, 0.5, 0.0), (0.26, 0.122), (0, 0), 0)

        class ReachedError(Exception):
            pass

        for allowed in (True, False):
            with (
                mock.patch.object(plates, "depth_map", return_value=mock.Mock(depth=np.zeros((4, 4)))),
                mock.patch.object(plates, "_plan_pocket", return_value=None),
                mock.patch.object(plates, "window_search", side_effect=ReachedError) as search,
                self.assertRaises(ReachedError),
            ):
                plates.plan_end([], "rear", host, 0.5, 0.0, 0.9, allow_recess=allowed)
            self.assertEqual(search.call_args.args[-1], allowed)

    def test_the_table(self):
        known = {"height", "no_recess", "at", "scale", "out", "lean", "panel"}
        for media, ends in plates.PLATE_PLACEMENT.items():
            self.assertEqual(media, media.lower())
            for end, how in ends.items():
                self.assertIn(end, ("front", "rear"), media)
                self.assertLessEqual(set(how), known, media)
                # no_recess alone follows the host car, which another build may change: a fixed place instead
                self.assertNotIn("no_recess", how, media)
        self.assertTrue(plates.has_no_plates("KOE_CCGT_08"))
        self.assertNotIn("koe_ccgt_08", plates.PLATE_PLACEMENT)


if __name__ == "__main__":
    unittest.main()

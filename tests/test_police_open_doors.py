"""Police paint on cars that are unlike the rest: no side windows, stripes stuck on the doors, ribs under the badge."""

import unittest

import numpy as np

from dsfforza.convert import police


class Bridge(unittest.TestCase):
    def test_the_badge_is_flat_over_the_ribs(self):
        def ribs(_sign, z, y):
            return (
                0.9
                + 0.1 * np.asarray(z)
                + np.where(np.abs(((np.asarray(y) + 0.025) % 0.05) - 0.025) < 0.006, 0.05, 0.0)
            )

        z, y = np.linspace(-0.1, 0.1, 21), np.linspace(0, 0.2, 21)
        at = police._bridged(ribs, 0.035, (-0.1, 0.1, 0.0, 0.2))
        np.testing.assert_allclose(at(1, z, y), 0.95 + 0.1 * z, atol=1e-6)


class OpenCar(unittest.TestCase):
    def test_the_window_stands_on_the_drawn_door(self):
        g = police._open_window([[-0.4, 0.1], [0.6, 0.1], [0.7, 0.7], [-0.4, 0.68]])
        self.assertEqual((g[:, 2].min(), g[:, 2].max(), g[:, 1].min()), (-0.4, 0.7, 0.7))

    def test_nothing_to_drop_changes_nothing(self):
        sections = [object()]
        self.assertIs(police.drop_pieces(sections, ()), sections)


if __name__ == "__main__":
    unittest.main()

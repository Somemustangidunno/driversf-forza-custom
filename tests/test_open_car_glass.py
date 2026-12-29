"""Hot Pursuit's open cars: the borrowed cockpit gets the car's own windscreen, and colours that belong to a panel stay (stripes.FIXED_PANEL_CARS)."""

import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from dsfforza.convert import nfs_hp, stripes
from dsfforza.formats import carbin

ZERO = (0.0, 0.0, 0.0)


def section(name, points, lods=(0, 1), material="window"):
    s = carbin.Section(name, ZERO, ZERO, ZERO)
    vertices = [carbin.Vertex(tuple(p), (0.0, 0.0), (0.0, 0.0), (0.0, 1.0, 0.0)) for p in points]
    for lod in lods:
        (s.lod_vertices if lod else s.lod0_vertices).extend(vertices)
        s.subsections.append(carbin.SubSection(material, lod, 4, (0.0, 1.0, 0.0, 1.0) * 2, [0, 1, 2, 0, 2, 3]))
    return s


class OpenCarGlass(unittest.TestCase):
    def test_the_cockpit_has_the_cars_own_windscreen(self):
        own = section("glassF", [(-0.7, 0.8, -1.2), (0.7, 0.8, -1.2), (0.6, 1.1, -0.5), (-0.6, 1.1, -0.5)])
        closed = section("glassF", [(-0.7, 0.9, -1.1), (0.7, 0.9, -1.1), (0.6, 1.2, -0.3), (-0.6, 1.2, -0.3)], (0,))
        side = section("glassLF", [(-0.8, 0.9, -1.1), (-0.8, 0.9, 0.1), (-0.8, 1.2, 0.0), (-0.8, 1.2, -0.3)], (0,))
        with (
            mock.patch("dsfforza.convert.cockpit.geometry.load_cockpit", return_value=[closed, side]),
            mock.patch.object(nfs_hp, "cabin_shift", return_value=np.zeros(3)),
            mock.patch.object(Path, "iterdir", return_value=iter(())),
        ):
            sections = nfs_hp.cabin(Path("x"), Path("y"), "z", [own], open_top=True)
        glass = [s for s in sections if any(sub.lod == 0 and sub.indices for sub in s.subsections)]
        self.assertEqual([s.name for s in glass], ["glassF"])
        self.assertEqual([v.position for v in glass[0].lod0_vertices], [v.position for v in own.lod0_vertices])

    def test_the_r8s_blades_take_no_colour_of_the_paint(self):
        self.assertIsNone(stripes.per_paint("none", "AUD_R8_08", [], None))
        self.assertIn("aud_r8_08", stripes.STRIPE_COLOUR_CARS)


if __name__ == "__main__":
    unittest.main()

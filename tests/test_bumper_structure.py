"""The structure behind a bumper goes with the bumper, but a moving part (an active wing's arm) stays on its own panel."""

import unittest
from types import SimpleNamespace

import numpy as np

from dsfforza.convert.damage import hierarchy_gen
from dsfforza.convert.damage.core import Box
from dsfforza.convert.damage.plan import DamagePlan

CHASSIS, FRONT, REAR, WING = (0, 0), (8, 8), (9, 9), (21, 23)


class BumperStructure(unittest.TestCase):
    def panel(self, *, moving: bool):
        sub = SimpleNamespace(lod=1, exposed="rear", tri_array=lambda: np.array([[0, 1, 2]]))
        arm = SimpleNamespace(name="winga_arm2", subsections=[sub])
        plan = DamagePlan.__new__(DamagePlan)
        plan.independent = SimpleNamespace(sections={"winga_arm2": WING}) if moving else None
        plan._first = lambda roles: REAR if roles == (36,) else None
        out = {(id(sub), 0): WING if moving else CHASSIS}
        plan._bumper_structure([arm], 1, out)
        return out[(id(sub), 0)]

    def test_structure_goes_with_the_bumper(self):
        self.assertEqual(self.panel(moving=False), REAR)

    def test_a_moving_part_keeps_its_panel(self):
        self.assertEqual(self.panel(moving=True), WING)

    def test_the_rear_bumpers_frame_is_no_front_bumper(self):
        """bumperFrameR begins like bumperFa: with it the front bumper reached to the car's rear and took the doors (2026-12-28)."""

        def section(name, z):
            points = np.array([[-0.8, 0, z], [0.8, 0, z], [0, 0.6, z + 0.2]], float)
            sub = SimpleNamespace(lod=1, exposed=None, tri_array=lambda: np.array([[0, 1, 2]]))
            pool = [SimpleNamespace(position=tuple(p)) for p in points]
            return SimpleNamespace(name=name, subsections=[sub], vertices_for=lambda _sub: pool), points

        made = {
            name: section(name, z)
            for name, z in (("bumperFa", -2.2), ("body", 0.0), ("bumperRa", 2.0), ("bumperFrameR", 2.1))
        }
        plan = DamagePlan.__new__(DamagePlan)
        plan.independent = None
        plan._first = lambda roles: {(35,): FRONT, (36,): REAR}[roles]
        door = made["body"][0].subsections[0]
        out = {(id(door), 0): CHASSIS}
        plan._bumper_structure([s for s, _ in made.values()], 1, out)
        self.assertEqual(out[(id(door), 0)], CHASSIS)

        tris = {name.lower(): points[None] for name, (_, points) in made.items()}
        panels, _ = hierarchy_gen._detect_exterior_panels(tris, None, Box((-1, 0, -2.5), (1, 1.2, 2.5)))
        self.assertLess(panels[35].hi[2], -1.5)
        self.assertGreater(panels[36].lo[2], 1.5)


class NamedByPlace(unittest.TestCase):
    def sections(self, front_z: float, rear_z: float):
        from dsfforza.formats.carbin import Section, Vertex

        def one(name, z):
            pool = [Vertex((x, 0.0, z), (0.0, 0.0), (0.0, 0.0), (0.0, 1.0, 0.0)) for x in (0.0, 1.0, 2.0)]
            return Section(name, (0, 0, 0), (0, 0, 0), (0, 0, 0), lod_vertices=pool)

        return [one("bumperFrameF", front_z), one("body", 0.0), one("bumperFrameR", rear_z)]

    def test_swapped_frames(self):
        from dsfforza.convert.forza2dsf.car import named_by_place

        self.assertEqual(
            [s.name for s in named_by_place(self.sections(2.0, -2.0))], ["bumperFrameR", "body", "bumperFrameF"]
        )
        right = self.sections(-2.0, 2.0)
        self.assertIs(named_by_place(right), right)


if __name__ == "__main__":
    unittest.main()

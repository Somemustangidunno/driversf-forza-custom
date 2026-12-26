"""The structure behind a bumper goes with the bumper, but a moving part (an active wing's arm) stays on its own panel."""

import unittest
from types import SimpleNamespace

import numpy as np

from dsfforza.convert.damage.plan import DamagePlan

CHASSIS, REAR, WING = (0, 0), (9, 9), (21, 23)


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


if __name__ == "__main__":
    unittest.main()

"""A car with power to spare stops at the top speed it is fitted to, instead of creeping past it through the governor's headroom."""

import unittest
from unittest import mock

from dsfforza.build import handling_sim as hs


class Hold(unittest.TestCase):
    def fit(self, power: float, target: float):
        def top(params):  # drag-limited by the power, and by the governor's fade a little above its start
            governor = params.get(160, 1e9) / hs.H.dsf_top_speed(hs._ForzaTop(1.0))
            return min(power * params.get(18, 1.0) / params.get(509, 1.0), governor * 0.98)

        with (
            mock.patch.object(hs, "shown_top_speed", top),
            mock.patch.object(hs, "accessor", lambda p: lambda k: p.get(k, 0.0)),
        ):
            return hs.fit_top_speed({18: 1.0, 509: 1.0, 160: 1e9}, target)[1]

    def test_too_fast(self):
        self.assertAlmostEqual(self.fit(300, 235)["after"], 235, delta=1.0)

    def test_already_there(self):
        self.assertNotIn("governor", self.fit(236, 235))


class ForzaTopSpeed(unittest.TestCase):
    def test_the_speed_the_car_reaches(self):
        top = hs.H.forza_top_speed
        self.assertAlmostEqual(top(175.0, 83.869), 187.6, 1)  # FH1's Corvette Grand Sport: listed too low
        self.assertEqual(top(200.0, 85.0), 200.0)  # simulated lower: the listed one
        self.assertEqual(top(111.0, 147.0), 111.0)  # FH1's Corolla DX: a broken simulation
        self.assertEqual(top(155.0, None), 155.0)


if __name__ == "__main__":
    unittest.main()

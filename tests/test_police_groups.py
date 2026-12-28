"""Every group of the police list has places in the resident deal, and the deal fits the pot."""

import re
import unittest

from dsfforza import REPO
from dsfforza.build import port_batch

LUA = (REPO / "tools" / "game" / "lua" / "dsfcars" / "register.lua").read_text(encoding="utf-8")


class PoliceGroups(unittest.TestCase):
    def setUp(self):
        quota = LUA[LUA.index("	quota = {") : LUA.index("	categories = {")]
        order = LUA[LUA.index("	categories = {") : LUA.index("local function quotaSlots")]
        self.quota = {
            pool: {k: int(n) for k, n in re.findall(r"(\w+) = (\d+)", body)}
            for pool, body in re.findall(r"(\w+) = \{ (.*?) \}", quota)
        }
        self.order = {pool: re.findall(r'"(\w+)"', body) for pool, body in re.findall(r"(\w+) = \{ (.*?) \}", order)}

    def test_every_group_is_dealt(self):
        used = {(p, c) for m, p in port_batch.police_pools().items() if (c := port_batch.police_categories().get(m))}
        self.assertEqual(used, {(p, c) for p, cs in self.quota.items() for c in cs})
        self.assertEqual({p: set(c) for p, c in self.order.items()}, {p: set(c) for p, c in self.quota.items()})

    def test_the_deal_fits(self):
        self.assertLessEqual(sum(sum(c.values()) for c in self.quota.values()) + 2, 24)


if __name__ == "__main__":
    unittest.main()

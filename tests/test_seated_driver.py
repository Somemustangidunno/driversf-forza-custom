"""The driver Forza models into a traffic car's seat is left out; the seat stays."""

import dataclasses
import unittest
from types import SimpleNamespace

from dsfforza.convert.forza2dsf.materials import without_seated_driver


@dataclasses.dataclass
class Sub:
    lod: int
    indices: list
    index_type: int = 4

    def triangles(self):
        return [tuple(self.indices[i : i + 3]) for i in range(0, len(self.indices), 3)]


@dataclasses.dataclass
class Seat:
    name: str
    points: list
    subsections: list

    def vertices_for(self, _sub):
        return [SimpleNamespace(position=p) for p in self.points]


def strip(count, x):
    """`count` triangles joined edge to edge, as points and indices."""
    points = [(x, 0.1 * (i // 2), 0.1 * (i % 2)) for i in range(count + 2)]
    return points, [i for n in range(count) for i in (n, n + 1, n + 2)]


def seat(name, *counts):
    points, indices = [], []
    for k, count in enumerate(counts):
        p, i = strip(count, k * 1.0)
        indices += [j + len(points) for j in i]
        points += p
    return Seat(name, points, [Sub(1, indices)])


class SeatedDriver(unittest.TestCase):
    def test_the_figure_goes_and_the_seat_stays(self):
        left, right = without_seated_driver([seat("seatL", 6, 40), seat("seatR", 6)])
        self.assertEqual((len(left.subsections[0].triangles()), len(right.subsections[0].triangles())), (6, 6))

    def test_two_like_seats_are_left_alone(self):
        seats = [seat("seatL", 6), seat("seatR", 6)]
        self.assertEqual([id(s) for s in without_seated_driver(seats)], [id(s) for s in seats])


if __name__ == "__main__":
    unittest.main()

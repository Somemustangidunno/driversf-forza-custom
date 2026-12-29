"""A stripe colour per paint (the SFPD fork): the palette entry's slot and the choice of paints."""

import unittest

from dsfforza.convert import paint, stripes


def colour(sequence, rgb, *, metallic=False, striped=True, stripe=None):
    return paint.ForzaColour(sequence, rgb, metallic, "x", {}, striped, stripe)


SLOT = "g_vec4TintColour1_Alpha"
RED, WHITE, BLACK = (200, 10, 10), (250, 250, 250), (5, 5, 5)


class StripePerPaint(unittest.TestCase):
    def test_the_2007_gt500_has_no_grey_stripe_and_none_in_its_paint(self):
        for rgb, stripe in stripes.PAINT_STRIPES["she_gt500_07"].items():
            self.assertNotEqual(((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255), stripe)
            self.assertIn(stripe, ((0xF6, 0xF6, 0xF6), (0x01, 0x0F, 0x58)))

    def test_other_cars_keep_the_vanilla_slot(self):
        for metallic in (False, True):
            params = paint.shade(colour(1, RED, metallic=metallic, striped=False))
            self.assertEqual(params[SLOT], (0.0, float(metallic), 0.0, 1.0))
            self.assertIsNone(paint.entry_stripe(params))
            self.assertEqual(paint.is_metallic(params), metallic)

    def test_stripe_is_shaded_as_a_paint_and_keeps_the_metallic_flag(self):
        for metallic in (False, True):
            params = paint.shade(colour(1, RED, metallic=metallic, stripe=WHITE))
            as_paint = paint.shade(colour(2, WHITE, striped=False))["g_vec3TintColour2"]
            self.assertEqual(paint.entry_stripe(params), tuple(as_paint[:3]))
            self.assertEqual(paint.is_metallic(params), metallic)

    def test_paint_without_a_stripe_hides_the_mask(self):
        params = paint.shade(colour(1, RED))
        self.assertEqual(paint.entry_stripe(params), tuple(params["g_vec3TintColour2"][:3]))

    def test_every_paint_comes_before_a_second_stripe(self):
        cars = [colour(1, RED, stripe=WHITE), colour(2, RED, stripe=BLACK), colour(3, BLACK, stripe=WHITE)]
        self.assertEqual([c.sequence for c in paint.pick_colours(cars, 2)], [1, 3])
        self.assertEqual([c.sequence for c in paint.pick_colours(cars, 3)], [1, 2, 3])


if __name__ == "__main__":
    unittest.main()

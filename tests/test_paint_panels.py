"""The SFPD fork's panels on the shared paint: police white doors and neutral racing stripes keep their own texel, on the
accelerated encoder as on the Python one (the merge of upstream v1.0.2 drew both in the body paint, which no other test saw)."""

from dsfforza.convert.forza2dsf import geometry, materials


def _mode(material):
    return geometry._resolve_uv_encode_mode(
        None,
        False,
        wheel=False,
        disc=False,
        do_tyre=False,
        role=None,
        all_tag_none=True,
        shown=None,
        is_plate=False,
        is_paint=True,
        is_trim=False,
        is_chrome=False,
        paint_uv_val=(0.5, 0.5),
        grey_uv=materials.stripe_uv(material),
        tyre_uv_corners=None,
    )[:2]


def test_panels_and_stripes_keep_their_texel():
    assert _mode("body") == (1, (0.5, 0.5))
    assert _mode(materials.PANEL_TECHNIQUE) == (1, materials.PANEL_UV)
    assert _mode("dsf_stripe~FFFFFF") == (1, materials.STRIPE_GREYS[255])

"""Which look a built car has: one record per design, resolved once per conversion and passed on (no module-level state, no media-name sets).

The Shelby GT500 (2010) files make five different cars: the plain GT500, the SFPD cop (the Super Snake as a police car), the Super Snake, Jack
Rourke's Super Snake and (from the Forza Horizon 1 files) the 2013 GT500. They share the model, not the code paths: what each one does to the
body, its textures and its stripes is a field of its `Design`, looked up by (media, variant, police) in `resolve`. Everything that used to ask
"is this media for_shelbygt500_10?" (the old stripe_text.FINE_MASK/AUTO, super_snake.MEDIA, damage MIRROR_WHOLE sets) asks the design.

A `Context` is a design plus the state of one conversion: the body the 3D stripes are laid on and the stripe masks drawn so far. AtlasCache takes
one; without it the car gets its plain design.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Design:
    id: str
    media: str = ""  # the Forza car the files are (lower case); "" for cars without a design of their own
    stripe: str | None = (
        None  # the side stripe design stripe_text draws into the nodamage mask: "supersnake", "jack", "gtx1" (stripe_text.LETTERED: the lettering redrawn from the finer atlas) or "copy2010" (the 2010 GT500's design laid on by position: the 2013 has none of its own) (none: the stock mask)
    )
    fine_mask: bool = False  # the stripe mask is read from the 2048 `nodamage_lod0` atlas (its lettering is finer); the other textures from the 1024 one
    badges: bool = False  # the Super Snake's badge art goes into the atlas's free pocket (super_snake.patch_atlas)
    mirror_whole: bool = False  # the mirrors stay whole in a crash (damage plan: no foot of the mirror left on the door). The DB9's: the part of its mirror that touches the body is a stalk root
    # that points up, which hung in the air where the mirror had come off. The 2010 GT500's: an attempt at its right mirror swinging round the door in a crash (it did not help)
    # What a police build of the design is (the SFPD Super Snake is the 2010 GT500 with 750 hp instead of 550, research/custom-cars.md):
    garage_name: str = ""  # its garage name
    torque: float = 1.0  # engine torque factor (VO3D p18) on top of port_car.POLICE_BOOST
    top_speed: float | None = (
        None  # mph before the police boost (the Super Snake: 725 hp reaches 200 in NFS; this has 750), not the GT500's 198
    )
    extra_kg: float = 0.0  # mass added to the GT500's


PLAIN = Design("")

_GT500 = "for_shelbygt500_10"
DESIGNS = {
    d.id: d
    for d in (
        Design("gt500", _GT500, fine_mask=True, mirror_whole=True),
        Design(
            "copsnake",
            _GT500,
            fine_mask=True,
            badges=True,
            mirror_whole=True,
            garage_name="Ford Shelby GT500 Super Snake (2010)",
            torque=750 / 550,
            top_speed=211.0,
            extra_kg=20 * 0.45359,
        ),
        Design("supersnake", _GT500, stripe="supersnake", fine_mask=True, badges=True, mirror_whole=True),
        Design("jack", _GT500, stripe="jack", fine_mask=True, badges=True, mirror_whole=True),
        Design("gt500_13", "for_shelbygt500_13", stripe="copy2010"),
        Design("db9", "ast_db9_05", mirror_whole=True),
        Design("gtx1", "for_gtx1_06", stripe="gtx1"),
        Design("ford_gt", "for_gt_05", stripe="ford_gt", fine_mask=True),
    )
}
_PLAIN_OF = {d.media: d for d in DESIGNS.values() if d.id in ("gt500", "gt500_13", "db9", "gtx1", "ford_gt")}


def resolve(media: str, variant: str | None = None, police: bool | str | None = None) -> Design:
    """The design of a build: a variant's own, the cop's for the GT500's police build, else the media's plain one (PLAIN: none)."""
    media = media.lower()
    if variant:
        return DESIGNS[variant]
    if police and media == _GT500:
        return DESIGNS["copsnake"]
    return _PLAIN_OF.get(media, PLAIN)


def cop(media: str) -> Design | None:
    """The design of the police build of `media` when it is a different model of its car (the Super Snake cop), else None."""
    d = DESIGNS["copsnake"]
    return d if media.lower() == d.media else None


@dataclass
class Context:
    """A design and what one conversion of it has built: `body`, the sections the 3D stripes and decals are laid on (None: none), and `fine`,
    the stripe masks drawn so far {family: (the mask at the 2048 size, {strip box: its finer mask})} (stripe_text.hires_mask reads it)."""

    design: Design = PLAIN
    body: list | None = None
    fine: dict = field(default_factory=dict)

    @classmethod
    def for_media(cls, media: str) -> Context:
        return cls(resolve(media))

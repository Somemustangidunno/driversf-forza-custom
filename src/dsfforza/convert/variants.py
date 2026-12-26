"""Cars made from another car's Forza files: the Shelby GT500 Super Snakes (research/custom-cars.md).

A variant is built like the car it comes from (`port_car --variant ID`, `port_batch build --variant ID`, `install --super-snakes`) with its own name,
engine, mass and top speed, the Super Snake's badges (super_snake.py) and the side stripe design of stripe_text.py; it is a garage car, `<id>.<game>.<media>`
as a package, beside the civilian GT500. The SFPD Super Snake is the police build of the GT500 (port_car.POLICE_*), not this.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

KG_PER_LB = 0.45359


@dataclass(frozen=True)
class Variant:
    id: str
    media: str  # the Forza car it is built from (lower case)
    name: str  # the garage name
    torque: float  # engine torque factor (VO3D p18): power over the GT500's 550 hp
    extra_kg: float  # mass added to the GT500's
    top_speed: float  # mph the handling is fitted to
    stripe_variant: str  # stripe_text's side stripe design
    stripe_colour: tuple[int, int, int]  # the stripes' colour
    white_body: bool = False  # the body paint is a flat white (not the player's colour)
    badges: bool = True  # super_snake.apply: the Super Snake's badges in place of the stock cobras
    parts_add: tuple[str, ...] = ()  # Forza model sections of an upgrade variant added (hoodd: the Ford hood)
    parts_drop: tuple[str, ...] = ()  # and the stock ones they replace (hooda)
    wheel_dark: float | None = (
        None  # the rims' light texels scaled by this (dsf_materials.WHEEL_LIGHT_DARKEN): black wheels
    )
    wheel_zip: str | None = (
        None  # another car's wheel archive (media/wheels/<wheel_zip>.zip on the disc): TSW_Hockenheim_R
    )
    black_front: bool = False  # the lower front panel a flat black (super_snake.black_front)
    media_out: str = (
        ""  # the garage car's own media name (package key, picture, ID): the files it is made from keep the GT500's
    )
    # the nameplate's model name, the generation of the car it is made from after it; the game shows about 40 letters
    plate: str = "GT500 SUPER SNAKE"


VARIANTS = {
    "supersnake": Variant(
        "supersnake",
        "for_shelbygt500_10",
        "Ford Shelby GT500 Super Snake (2010)",
        750 / 550,
        20 * KG_PER_LB,
        216.0,  # (the user, 2026-12-27: between the 211 it was meant to do and the 234 it did)
        "supersnake",
        (240, 240, 240),
        media_out="FOR_ShelbyGT500Super_10",
    ),
    "jack": Variant(
        "jack",
        "for_shelbygt500_10",
        "Ford Shelby GT500 Super Snake BAD ASP (Jack Rourke)",
        850 / 550,
        40 * KG_PER_LB,
        253.0,  # what it does in the game (the user, 2026-12-27; it was fitted to 235 and crept past): felony level 6
        "jack",
        (59, 59, 64),
        white_body=True,
        parts_add=("hoodd", "skirtLb", "skirtRb"),  # the Ford street hood and the thin skirts
        parts_drop=("hooda",),
        wheel_zip="TSW_Hockenheim_R",
        wheel_dark=0.12,
        black_front=True,
        media_out="FOR_ShelbyGT500SuperASP_10",
        plate="SUPER SNAKE BAD ASP",
    ),
}


def plate_model(car: dict, model: str) -> str:
    """The model name a car's nameplate and garage picture read: a variant's own, and a car named for the Super Snake (the cop GT500) that
    after the model's; the generation ("(S-197 FACELIFT)") stays last."""
    base, generation = re.fullmatch(r"(.*?)((?: \([^()]*\))?)", model).groups()
    variant = VARIANTS.get((car.get("variant") or {}).get("id"))
    if variant:
        return variant.plate + generation
    return f"{base} SUPER SNAKE{generation}" if "Super Snake" in car.get("name", "") else model


def get(variant_id: str | None) -> Variant | None:
    if not variant_id:
        return None
    try:
        return VARIANTS[variant_id]
    except KeyError:
        raise SystemExit(f"--variant: no variant {variant_id!r} (one of {', '.join(VARIANTS)})") from None

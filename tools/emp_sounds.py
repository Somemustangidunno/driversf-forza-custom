"""Makes the EMP's sounds (tools/asi/sounds/emp: lock, fire, miss), all of it computed here: nothing recorded, nothing from another game.

python tools/emp_sounds.py [folder]
"""

from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np

RATE = 32000
FOLDER = Path(__file__).resolve().parent / "asi" / "sounds" / "emp"
LOCK = 5.0  # s, roadblocks.lua's FelonyRework_empLock


def _time(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * RATE)) / RATE


def _sweep(hz: np.ndarray) -> np.ndarray:
    return 2 * np.pi * np.cumsum(hz) / RATE


def _echo(x: np.ndarray, delay: float, gain: float, times: int = 3) -> np.ndarray:
    out = np.concatenate([x, np.zeros(int(delay * RATE) * times)])
    for i in range(1, times + 1):
        at = int(delay * RATE) * i
        out[at : at + len(x)] += x * gain**i
    return out


def lock() -> np.ndarray:
    """Two-tone beeps that come faster until the pulse, over a hum that rises."""
    t = _time(LOCK)
    share = t / LOCK
    beats = np.cumsum(2.5 + 11 * share**1.6) / RATE  # beeps so far
    phase = beats % 1
    gate = np.clip(phase / 0.04, 0, 1) * np.clip((0.55 - phase) / 0.06, 0, 1)
    pitch = np.where(np.floor(beats) % 2 == 0, 1180.0, 1480.0) * (1 + 0.18 * share)
    beep = np.tanh(2.2 * np.sin(_sweep(pitch))) * gate
    hum = np.sin(_sweep(70 + 160 * share**2)) * (1 + 0.6 * np.sin(_sweep(9 + 22 * share)))
    return 0.55 * beep + 0.35 * hum * (0.3 + 0.7 * share) * np.clip(t / 0.15, 0, 1)


def fire() -> np.ndarray:
    """A crack, a falling discharge and sparks that die out."""
    noise = np.random.default_rng(1).normal(size=int(1.9 * RATE))
    t = _time(1.9)
    crack = noise * np.exp(-t * 38)
    fall = np.tanh(3 * np.sin(_sweep(60 + 1900 * np.exp(-t * 7)) + 2.5 * np.sin(_sweep(113 + 0 * t)))) * np.exp(
        -t * 3.2
    )
    boom = np.sin(_sweep(38 + 70 * np.exp(-t * 9))) * np.exp(-t * 2.6)
    sparks = (
        noise * (np.random.default_rng(2).random(len(t) // 640 + 1).repeat(640)[: len(t)] > 0.72) * np.exp(-t * 2.4)
    )
    return _echo(0.7 * crack + 0.5 * fall + 0.8 * boom + 0.13 * sparks, 0.085, 0.35)


def miss() -> np.ndarray:
    """The charge runs down: a tone that falls away in steps."""
    t = _time(1.1)
    pitch = 900 * 2 ** (-np.floor(t / 0.14) * 0.45) * np.exp(-t * 0.5)
    return np.tanh(1.8 * np.sin(_sweep(pitch))) * np.exp(-t * 2.2) * (0.6 + 0.4 * np.cos(2 * np.pi * t / 0.14))


def main(argv: list[str]) -> int:
    folder = Path(argv[0]) if argv else FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    for name, make, level in (("lock", lock, 0.45), ("fire", fire, 0.8), ("miss", miss, 0.5)):
        x = make()
        fade = int(0.02 * RATE)
        x[-fade:] *= np.linspace(1, 0, fade)
        data = (x / np.abs(x).max() * level * 32767).astype("<i2").tobytes()
        with wave.open(str(folder / f"{name}.wav"), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(data)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

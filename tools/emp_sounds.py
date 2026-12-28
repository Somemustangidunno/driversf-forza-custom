"""Makes the EMP's sounds (tools/asi/sounds/emp: lock, fire, miss), all of it computed here: nothing recorded, nothing from another game.

python tools/emp_sounds.py [folder]
"""

from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np

RATE = 44100
FOLDER = Path(__file__).resolve().parent / "asi" / "sounds" / "emp"
LOCK = 5.0  # s, roadblocks.lua's FelonyRework_empLock


def _time(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * RATE)) / RATE


def _sine(hz: np.ndarray) -> np.ndarray:
    return np.sin(2 * np.pi * np.cumsum(hz) / RATE)


def _noise(length: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).normal(size=(length, 2))


def _band(x: np.ndarray, low: float, high: float) -> np.ndarray:
    """Only low to high Hz of x, with soft edges."""
    hz = np.maximum(np.fft.rfftfreq(len(x), 1 / RATE), 1.0)
    keep = 1 / np.sqrt((1 + (low / hz) ** 6) * (1 + (hz / high) ** 6))
    return np.fft.irfft(np.fft.rfft(x, axis=0) * keep[:, None], len(x), axis=0)


def _room(x: np.ndarray, seconds: float, amount: float, seed: int) -> np.ndarray:
    """x with the street around it: a tail of filtered noise, another one for each ear."""
    t = _time(seconds)
    tail = _band(_noise(len(t), seed) * np.exp(-t * 6 / seconds)[:, None], 250, 5000)
    tail /= np.sqrt((tail**2).sum(axis=0))
    size = 2 ** int(np.ceil(np.log2(len(x) + len(t))))
    wet = np.fft.irfft(np.fft.rfft(x, size, axis=0) * np.fft.rfft(tail, size, axis=0), size, axis=0)
    return x + amount * wet[: len(x)]


def _both(x: np.ndarray, pan: float = 0.0) -> np.ndarray:
    return x[:, None] * np.array([1 - max(pan, 0), 1 + min(pan, 0)])


def _add(out: np.ndarray, x: np.ndarray, at: int) -> None:
    n = min(len(x), len(out) - at)
    if n > 0:
        out[at : at + n] += x[:n]


def lock() -> np.ndarray:
    """A warning that closes in: pulses of a hard, metallic tone, faster and higher until they run together, over a charge that builds."""
    t = _time(LOCK)
    share = t / LOCK
    out = np.zeros((len(t), 2))
    at, count = 0.03, 0
    while at < LOCK - 0.02:
        near = at / LOCK
        s = _time(0.16 - 0.07 * near)
        hz = 1250 * 2 ** (0.75 * near**1.5)
        ring = np.sin(2 * np.pi * hz * s + (2.4 * np.exp(-s * 40)) * np.sin(2 * np.pi * hz * 2.76 * s))
        ring += 0.35 * np.sin(2 * np.pi * hz * 1.5 * s)
        blip = ring * np.exp(-s * (26 + 14 * near)) * np.clip(s / 0.0015, 0, 1)
        _add(out, _both(blip * (0.55 + 0.45 * near), 0.3 if count % 2 else -0.3), int(at * RATE))
        at += 1 / (2.6 + 13 * near**1.7)
        count += 1
    whine = _sine(320 + 1500 * share**2.2) * (0.6 + 0.4 * _sine(11 + 30 * share)) * share**1.6
    hum = np.tanh(2 * _sine(55 + 45 * share)) * (0.25 + 0.75 * share)
    crackle = _band(_noise(len(t), 3), 2500, 9000)
    step = 300  # samples a crackle lasts at least
    often = np.random.default_rng(4).random(len(t) // step + 1).repeat(step)[: len(t)] < 0.04 + 0.3 * share
    crackle *= (often * share)[:, None]
    out += _both(0.16 * whine + 0.14 * hum) + 0.10 * crackle
    return _room(out, 0.35, 0.22, 5)


def fire() -> np.ndarray:
    """The discharge: a snap, a zap that falls through three octaves, a thump in the chest, then arcs that crawl and die out."""
    t = _time(2.5)
    noise = _noise(len(t), 1)
    snap = noise * np.exp(-t * 160)[:, None]
    crack = _band(noise, 1200, 14000) * np.exp(-t * 17)[:, None] + _band(noise, 200, 1600) * np.exp(-t * 9)[:, None]
    swing = 95 + 2600 * np.exp(-t * 13)
    zap = np.tanh(3.5 * np.sin(2 * np.pi * np.cumsum(swing) / RATE + 3.2 * np.exp(-t * 5) * _sine(swing * 1.41)))
    thump = np.tanh(1.8 * _sine(36 + 105 * np.exp(-t * 14))) * np.exp(-t * 4.2) * np.clip(t / 0.003, 0, 1)
    arcs = np.zeros((len(t), 2))
    rng = np.random.default_rng(2)
    at = 0.10
    while at < 1.75:
        s = _time(rng.uniform(0.02, 0.11))
        teeth = np.abs(np.sin(np.pi * rng.uniform(95, 190) * s)) ** 7  # the buzz of an arc that strikes again and again
        burst = _band(_noise(len(s), int(rng.integers(1 << 30))), 1800, 11000)[:, 0] * teeth * np.sin(np.pi * s / s[-1])
        _add(arcs, _both(burst * np.exp(-at * 1.7), rng.uniform(-0.8, 0.8)), int(at * RATE))
        at += rng.uniform(0.02, 0.09) * (1 + 1.5 * at)
    out = 0.6 * snap + 0.55 * crack + 1.9 * arcs
    out += _both(0.75 * zap * np.exp(-t * 5.5) + 0.62 * thump)
    return np.tanh(1.3 * _room(out, 0.9, 0.30, 6))


def miss() -> np.ndarray:
    """The charge lets go: the tone sinks and stutters slower and slower, with a last few sparks."""
    t = _time(1.9)
    sink = 62 + 620 * np.exp(-t * 3.4)
    tone = np.tanh(2.2 * (_sine(sink) + 0.5 * _sine(sink * 1.007) + 0.3 * _sine(sink * 2.02)))
    beat = np.cumsum(4.5 + 26 * np.exp(-t * 2.6)) / RATE
    stutter = 0.3 + 0.7 * np.clip(1.6 * np.cos(np.pi * (beat % 1)) ** 2 - 0.2, 0, 1)
    air = _band(_noise(len(t), 7), 300, 2600) * np.exp(-t * 4.5)[:, None]
    out = _both(0.62 * tone * stutter * np.exp(-t * 2.0) * np.clip(t / 0.004, 0, 1)) + 0.45 * air
    rng = np.random.default_rng(8)
    for at in (0.04, 0.17, 0.29, 0.52, 0.86):
        s = _time(0.05)
        spark = _band(_noise(len(s), int(rng.integers(1 << 30))), 2500, 11000)[:, 0] * np.exp(-s * 90)
        _add(out, _both(1.1 * spark * np.exp(-at), rng.uniform(-0.7, 0.7)), int(at * RATE))
    return np.tanh(2.6 * _room(out, 0.6, 0.25, 9))


def main(argv: list[str]) -> int:
    folder = Path(argv[0]) if argv else FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    # the lock-on repeats for five seconds under engines and sirens: well below the shot
    for name, make, level in (("lock", lock, 0.32), ("fire", fire, 0.8), ("miss", miss, 0.55)):
        x = make()
        fade = int(0.03 * RATE)
        x[-fade:] *= np.linspace(1, 0, fade)[:, None]
        data = (x / np.abs(x).max() * level * 32767).astype("<i2").tobytes()
        with wave.open(str(folder / f"{name}.wav"), "wb") as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(data)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Synthesised sound effects for the Jungle game.

No binary assets: every effect is generated once at first use from a
mathematical formula and written to a temporary WAV file, then played with
``QSoundEffect``. Effects are tiny (a few tenths of a second) and the cache
lives only for the process lifetime (``tempfile.mkdtemp``).
"""

import math
import os
import struct
import tempfile
import wave

from PyQt6.QtCore import QUrl
from PyQt6.QtMultimedia import QSoundEffect

_SAMPLE_RATE = 44100


def _write_wav(path: str, samples) -> None:
    frames = b"".join(
        struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767)) for s in samples
    )
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(_SAMPLE_RATE)
        wf.writeframes(frames)


def _envelope(i: int, total: int, attack: float = 0.005,
              release: float = 0.18) -> float:
    """Simple attack/decay envelope; ``attack``/``release`` are fractions."""
    t = i / total
    if t < attack:
        return t / attack
    tail = (1.0 - t) / max(1e-6, 1.0 - attack)
    return min(1.0, tail / max(1e-6, release) if release < 1.0 else tail) ** 1.6


def _tone(freq: float, duration: float, volume: float = 0.35,
          harmonics=((1.0, 1.0),), vibrato: float = 0.0):
    total = int(_SAMPLE_RATE * duration)
    out = []
    for i in range(total):
        t = i / _SAMPLE_RATE
        vibrato_mult = 1.0 + (0.004 * math.sin(2 * math.pi * 6 * t) if vibrato else 0.0)
        sample = 0.0
        for harmonic, amp in harmonics:
            sample += amp * math.sin(2 * math.pi * freq * harmonic * vibrato_mult * t)
        sample *= volume * _envelope(i, total)
        out.append(sample)
    return out


def _noise_burst(duration: float, volume: float = 0.3, lowpass: float = 0.35):
    """Deterministic pseudo-noise (LCG) thud for captures."""
    total = int(_SAMPLE_RATE * duration)
    out = []
    state = 0x2545F491
    prev = 0.0
    for i in range(total):
        state = (1103515245 * state + 12345) & 0x7FFFFFFF
        raw = (state / 0x7FFFFFFF) * 2.0 - 1.0
        prev = prev + lowpass * (raw - prev)  # crude low-pass -> thud
        out.append(prev * volume * _envelope(i, total, attack=0.001,
                                             release=0.6))
    return out


def _concat(*chunks):
    out = []
    for chunk in chunks:
        out.extend(chunk)
    return out


def _mix(*chunks):
    length = max(len(c) for c in chunks)
    out = [0.0] * length
    for chunk in chunks:
        for i, s in enumerate(chunk):
            out[i] += s
    peak = max(1.0, max(abs(s) for s in out))
    return [s / peak for s in out]


def _synthesize():
    """Return dict name -> list of samples."""
    move = _tone(660, 0.09, 0.30, ((1.0, 1.0), (2.0, 0.25)))
    select = _tone(880, 0.05, 0.16, ((1.0, 1.0),))
    invalid = _concat(_tone(140, 0.09, 0.28, ((1.0, 1.0), (2.0, 0.3))),
                      _tone(120, 0.12, 0.28, ((1.0, 1.0), (2.0, 0.3))))
    capture = _mix(_noise_burst(0.16, 0.55),
                   _tone(180, 0.16, 0.35, ((1.0, 1.0), (0.5, 0.5))))
    win = _concat(_tone(523.25, 0.16, 0.30),   # C5
                  _tone(659.25, 0.16, 0.30),   # E5
                  _tone(783.99, 0.16, 0.30),   # G5
                  _tone(1046.5, 0.34, 0.34))   # C6
    draw = _concat(_tone(392.0, 0.22, 0.28),
                   _tone(392.0, 0.30, 0.24))
    turn = _tone(988, 0.05, 0.12, ((1.0, 1.0),))
    return {
        'move': move,
        'select': select,
        'invalid': invalid,
        'capture': capture,
        'win': win,
        'draw': draw,
        'turn': turn,
    }


class SoundBank:
    """Lazily synthesises and plays the effect set."""

    def __init__(self):
        self._dir = tempfile.mkdtemp(prefix="jungle_sfx_")
        self._effects = {}
        self._enabled = True

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)

    def is_enabled(self) -> bool:
        return self._enabled

    def _effect(self, name: str) -> QSoundEffect:
        effect = self._effects.get(name)
        if effect is not None:
            return effect
        samples = _synthesize()[name]
        path = os.path.join(self._dir, f"{name}.wav")
        _write_wav(path, samples)
        effect = QSoundEffect()
        effect.setSource(QUrl.fromLocalFile(path))
        effect.setVolume(0.9)
        self._effects[name] = effect
        return effect

    def play(self, name: str) -> None:
        if not self._enabled:
            return
        try:
            self._effect(name).play()
        except Exception:
            # Audio output is best-effort; never break the game over sound.
            pass

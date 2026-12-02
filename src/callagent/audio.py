"""Loudness of the live call audio, for the sound wave in the interface.

Twilio forks the call audio to us as 8 kHz mu-law, 20 ms per frame, one track per side.
We never store or forward the audio; each frame is reduced to one loudness number.
"""

from __future__ import annotations

import base64
import math


def _decode_table() -> list[int]:
    table = []
    for byte in range(256):
        u = ~byte & 0xFF
        sample = (((u & 0x0F) << 3) + 0x84) << ((u >> 4) & 0x07)
        sample -= 0x84
        table.append(-sample if u & 0x80 else sample)
    return table


_LINEAR = _decode_table()
_SQUARES = [s * s for s in _LINEAR]


def loudness(payload_b64: str) -> float:
    """Map one frame to 0..1, where 0 is silence and 1 is a loud voice."""
    try:
        frame = base64.b64decode(payload_b64)
    except (ValueError, TypeError):
        return 0.0
    if not frame:
        return 0.0
    rms = math.sqrt(sum(_SQUARES[b] for b in frame) / len(frame))
    if rms < 1:
        return 0.0
    decibels = 20 * math.log10(rms / 32768)
    # -52 dB (line noise) maps to 0, -12 dB (close, loud speech) maps to 1.
    return max(0.0, min(1.0, (decibels + 52) / 40))

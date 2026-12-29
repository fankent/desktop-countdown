"""A small, dependency-free completion chime.

The WAV is synthesized in memory (three soft bell notes: C5 - E5 - G5) and
played through the Windows multimedia API. No audio asset ships with the app.
"""

from __future__ import annotations

import io
import math
import sys
import threading
import wave
from functools import lru_cache

SAMPLE_RATE = 44_100

# (frequency, start offset in seconds, decay duration in seconds)
_NOTES = (
    (523.25, 0.00, 0.85),  # C5
    (659.25, 0.16, 0.85),  # E5
    (783.99, 0.32, 1.05),  # G5
)


def _render_chime() -> bytes:
    total_seconds = max(start + length for _, start, length in _NOTES) + 0.06
    count = int(total_seconds * SAMPLE_RATE)
    samples = [0.0] * count

    for freq, start, length in _NOTES:
        first = int(start * SAMPLE_RATE)
        note_count = min(count - first, int((length + 0.05) * SAMPLE_RATE))
        for i in range(note_count):
            t = i / SAMPLE_RATE
            attack = min(1.0, t / 0.012)
            envelope = attack * math.exp(-t * 5.2)
            tone = (
                math.sin(2.0 * math.pi * freq * t)
                + 0.26 * math.sin(2.0 * math.pi * freq * 2.0 * t) * math.exp(-t * 3.0)
                + 0.08 * math.sin(2.0 * math.pi * freq * 3.0 * t) * math.exp(-t * 7.0)
            )
            samples[first + i] += 0.30 * envelope * tone

    peak = max(1e-9, max(abs(value) for value in samples))
    scale = 0.80 * 32767.0 / peak
    frames = bytearray()
    for value in samples:
        # Short fade-out on the final 20 ms avoids a click at the end.
        frames += int(value * scale).to_bytes(2, "little", signed=True)

    fade = int(0.020 * SAMPLE_RATE)
    for i in range(fade):
        index = len(frames) - 2 * (i + 1)
        if index < 0:
            break
        original = int.from_bytes(frames[index:index + 2], "little", signed=True)
        frames[index:index + 2] = int(original * (1.0 - i / fade)).to_bytes(2, "little", signed=True)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(bytes(frames))
    return buffer.getvalue()


@lru_cache(maxsize=1)
def chime_bytes() -> bytes:
    return _render_chime()


def _play_blocking() -> None:
    if sys.platform != "win32":
        return
    try:
        import winsound

        winsound.PlaySound(chime_bytes(), winsound.SND_MEMORY | winsound.SND_NODEFAULT)
    except Exception:
        try:
            import winsound

            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass


def play_finish_chime(enabled: bool = True) -> None:
    """Play the chime on a daemon thread so the UI never blocks."""
    if not enabled:
        return
    threading.Thread(target=_play_blocking, name="countdown-chime", daemon=True).start()

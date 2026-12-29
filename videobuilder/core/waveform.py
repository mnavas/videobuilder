"""Small loudness envelopes of audio files, for drawing waveforms."""
from __future__ import annotations

import array
import shutil
import subprocess
from typing import Optional

from .proc import QUIET

PEAKS_PER_SECOND = 20
_RATE = 2000          # decode at a low sample rate: plenty for an envelope
_cache: dict[str, Optional[list[float]]] = {}


def peaks(path: str) -> Optional[list[float]]:
    """0..1 peak level per 1/PEAKS_PER_SECOND s of the file's audio, or None."""
    if path in _cache:
        return _cache[path]
    result: Optional[list[float]] = None
    if shutil.which("ffmpeg"):
        try:
            raw = subprocess.run(
                ["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(_RATE),
                 "-f", "s16le", "-"], capture_output=True, timeout=60, **QUIET).stdout
            samples = array.array("h"); samples.frombytes(raw[: len(raw) // 2 * 2])
            step = _RATE // PEAKS_PER_SECOND
            vals = [max(abs(x) for x in samples[i:i + step]) / 32768.0
                    for i in range(0, len(samples), step) if samples[i:i + step]]
            if vals:
                top = max(vals) or 1.0
                result = [v / top for v in vals]
        except Exception:
            result = None
    _cache[path] = result
    return result

"""Canonical PCM WAV helpers used by the stub engine and duration checks."""

from __future__ import annotations

import struct
from dataclasses import dataclass

_PCM_HEADER = 44
_PERIOD = 32


@dataclass(frozen=True)
class WavInfo:
    sample_rate: int
    channels: int
    bits_per_sample: int
    pcm_nbytes: int
    duration_ms: int

    @property
    def file_nbytes(self) -> int:
        return _PCM_HEADER + self.pcm_nbytes


def pack_wav(pcm: bytes, sample_rate: int, channels: int = 1, sampwidth: int = 2) -> bytes:
    """Pack 16-bit PCM into a 44-byte canonical WAV header."""

    if channels != 1 or sampwidth != 2:
        raise ValueError("only 16-bit mono PCM is supported")
    data_size = len(pcm)
    byte_rate = sample_rate * channels * sampwidth
    block_align = channels * sampwidth
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        sample_rate,
        byte_rate,
        block_align,
        sampwidth * 8,
        b"data",
        data_size,
    )
    return header + pcm


def render_stub_wav(text: str, sample_rate: int = 16000, ms_per_char: int = 100) -> bytes:
    """Deterministic tone. Duration is ``ms_per_char`` milliseconds per character."""

    if not text:
        raise ValueError("text is empty")
    if ms_per_char < 1:
        raise ValueError("ms_per_char must be positive")
    duration_ms = ms_per_char * len(text)
    n_samples = sample_rate * duration_ms // 1000
    high = struct.pack("<h", 8000)
    low = struct.pack("<h", -8000)
    pattern = high * (_PERIOD // 2) + low * (_PERIOD // 2)
    reps, rem = divmod(n_samples, _PERIOD)
    pcm = pattern * reps + pattern[: rem * 2]
    return pack_wav(pcm, sample_rate)


def parse_wav(data: bytes) -> WavInfo:
    """Read a canonical 44-byte PCM WAV header and report duration from the data size."""

    if len(data) < _PCM_HEADER:
        raise ValueError("wav is smaller than a PCM header")
    if data[0:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("not a RIFF WAVE file")
    if data[12:16] != b"fmt ":
        raise ValueError("missing fmt chunk")
    audio_format, channels, sample_rate, _byte_rate, _block_align, bits = struct.unpack_from(
        "<HHIIHH", data, 20
    )
    if audio_format != 1:
        raise ValueError("only PCM WAV is supported")
    if data[36:40] != b"data":
        raise ValueError("missing data chunk at the canonical offset")
    pcm_nbytes = struct.unpack_from("<I", data, 40)[0]
    if pcm_nbytes < 0 or len(data) < _PCM_HEADER + pcm_nbytes:
        raise ValueError("wav data chunk is truncated")
    if channels < 1 or bits < 8 or bits % 8 != 0 or sample_rate < 1:
        raise ValueError("invalid wav format")
    bytes_per_frame = channels * (bits // 8)
    if bytes_per_frame == 0 or pcm_nbytes % bytes_per_frame != 0:
        raise ValueError("pcm size is not a whole number of frames")
    n_frames = pcm_nbytes // bytes_per_frame
    duration_ms = n_frames * 1000 // sample_rate
    return WavInfo(
        sample_rate=sample_rate,
        channels=channels,
        bits_per_sample=bits,
        pcm_nbytes=pcm_nbytes,
        duration_ms=duration_ms,
    )


def iter_chunks(data: bytes, size: int):
    if size < 1:
        raise ValueError("chunk size must be positive")
    for offset in range(0, len(data), size):
        yield data[offset : offset + size]

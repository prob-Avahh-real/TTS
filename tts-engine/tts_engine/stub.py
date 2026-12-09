"""Deterministic stub engine. No weights, no network, no GPU."""

from __future__ import annotations

from pathlib import Path

from . import BaseTTSEngine
from .wavutil import WavInfo, iter_chunks, parse_wav, render_stub_wav


class StubEngine(BaseTTSEngine):
    """Emit a stable PCM WAV. One character lasts ``ms_per_char`` milliseconds."""

    engine_type = "fake"
    model_type = "fake"

    def __init__(
        self,
        sample_rate: int = 16000,
        ms_per_char: int = 100,
        chunk_size: int = 1024,
    ):
        super().__init__("fake")
        self.sample_rate = sample_rate
        self.ms_per_char = ms_per_char
        self.chunk_size = chunk_size
        self._is_initialized = True

    def render(self, text: str, sample_rate: int | None = None) -> bytes:
        return render_stub_wav(
            text,
            sample_rate=self.sample_rate if sample_rate is None else sample_rate,
            ms_per_char=self.ms_per_char,
        )

    def synthesize(
        self,
        text: str,
        output_path: str,
        sample_rate: int | None = None,
        **kwargs,
    ) -> str:
        data = self.render(text, sample_rate=sample_rate)
        path = Path(output_path)
        if path.parent and str(path.parent) not in ("", "."):
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return str(path)

    def synthesize_stream(self, text: str, sample_rate: int | None = None, **kwargs):
        data = self.render(text, sample_rate=sample_rate)
        info: WavInfo = parse_wav(data)
        return info, iter_chunks(data, self.chunk_size)

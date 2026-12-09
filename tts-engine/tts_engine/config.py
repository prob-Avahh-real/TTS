"""Explicit service configuration.

Model files are never inferred from the working directory. Local weights
come from process environment variables or CLI flags. ``XTTS_CATALOG_ID``
is a Coqui model catalog identifier, not a filesystem path.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# Coqui catalog id. Callers override it with TTS_XTTS_MODEL or --xtts-model.
XTTS_CATALOG_ID = "tts_models/multilingual/multi-dataset/xtts_v2"

ENV_PIPER_MODEL = "TTS_PIPER_MODEL_PATH"
ENV_PIPER_CONFIG = "TTS_PIPER_CONFIG_PATH"
ENV_KOKORO_MODEL = "TTS_KOKORO_MODEL_PATH"
ENV_XTTS_MODEL = "TTS_XTTS_MODEL"


def _env(name: str) -> str | None:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return None
    return value


@dataclass(frozen=True)
class ServiceConfig:
    """Server-side configuration. Request bodies cannot set filesystem paths."""

    piper_model_path: str | None = None
    piper_config_path: str | None = None
    kokoro_model_path: str | None = None
    xtts_model: str | None = None
    chunk_size: int = 1024

    @classmethod
    def from_env(
        cls,
        *,
        piper_model_path: str | None = None,
        piper_config_path: str | None = None,
        kokoro_model_path: str | None = None,
        xtts_model: str | None = None,
        chunk_size: int | None = None,
    ) -> "ServiceConfig":
        """CLI flags override environment variables. Nothing is invented."""

        return cls(
            piper_model_path=piper_model_path or _env(ENV_PIPER_MODEL),
            piper_config_path=piper_config_path or _env(ENV_PIPER_CONFIG),
            kokoro_model_path=kokoro_model_path or _env(ENV_KOKORO_MODEL),
            xtts_model=xtts_model or _env(ENV_XTTS_MODEL),
            chunk_size=1024 if chunk_size is None else chunk_size,
        )

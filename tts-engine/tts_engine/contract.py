"""HTTP/CLI synthesize contract.

The request body selects an engine and the text to speak. Filesystem paths
are not request fields; they belong to ``ServiceConfig``.
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_TEXT_CHARS = 5000
SAMPLE_RATES = (8000, 16000, 22050, 24000, 44100)
ENGINES = ("edge", "piper", "kokoro", "xtts", "fake")
ALLOWED_FIELDS = frozenset({"text", "engine", "language", "voice", "sample_rate"})

SYNTHESIZE_REQUEST_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "brynn-tts/synthesize.request.schema.json",
    "title": "SynthesizeRequest",
    "type": "object",
    "additionalProperties": False,
    "required": ["text", "engine"],
    "properties": {
        "text": {"type": "string", "minLength": 1, "maxLength": MAX_TEXT_CHARS},
        "engine": {"type": "string", "enum": list(ENGINES)},
        "language": {"type": "string", "minLength": 1, "default": "zh"},
        "voice": {"type": ["string", "null"]},
        "sample_rate": {
            "type": "integer",
            "enum": list(SAMPLE_RATES),
            "default": 16000,
        },
    },
}

RESPONSE_HEADERS = {
    "Content-Type": "audio/wav",
    "Transfer-Encoding": "chunked",
    "X-Audio-Duration-Ms": "duration of the PCM payload in milliseconds",
    "X-Audio-Sample-Rate": "sample rate of the PCM payload",
    "X-Audio-Engine": "engine that produced the audio",
    "X-Job-Id": "synthesis job id",
}


class ContractError(ValueError):
    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class SynthesizeRequest:
    text: str
    engine: str
    language: str
    voice: str | None
    sample_rate: int


def parse_synthesize_request(payload: dict) -> SynthesizeRequest:
    """Validate a JSON object against the synthesize contract."""

    if not isinstance(payload, dict):
        raise ContractError("body must be a JSON object", field="body")
    unknown = sorted(set(payload) - ALLOWED_FIELDS)
    if unknown:
        raise ContractError(
            "unknown field: " + ", ".join(unknown),
            field=unknown[0],
        )

    text = payload.get("text")
    if not isinstance(text, str) or text.strip() == "":
        raise ContractError("text is required", field="text")
    if len(text) > MAX_TEXT_CHARS:
        raise ContractError(
            f"text exceeds {MAX_TEXT_CHARS} characters",
            field="text",
        )

    engine = payload.get("engine")
    if not isinstance(engine, str) or engine not in ENGINES:
        raise ContractError(
            "engine must be one of: " + ", ".join(ENGINES),
            field="engine",
        )

    language = payload.get("language", "zh")
    if not isinstance(language, str) or language.strip() == "":
        raise ContractError("language must be a non-empty string", field="language")
    if len(language) > 32:
        raise ContractError("language is too long", field="language")

    voice = payload.get("voice")
    if voice is not None and (not isinstance(voice, str) or voice.strip() == ""):
        raise ContractError("voice must be a non-empty string", field="voice")

    sample_rate = payload.get("sample_rate", 16000)
    if (
        isinstance(sample_rate, bool)
        or not isinstance(sample_rate, int)
        or sample_rate not in SAMPLE_RATES
    ):
        raise ContractError(
            "unsupported sample_rate",
            field="sample_rate",
        )

    return SynthesizeRequest(
        text=text,
        engine=engine,
        language=language,
        voice=voice,
        sample_rate=sample_rate,
    )

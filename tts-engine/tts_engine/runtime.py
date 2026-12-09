"""Synthesis job state machine and the shared CLI/HTTP execution path."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import uuid
from enum import Enum
from pathlib import Path

from .config import ServiceConfig, XTTS_CATALOG_ID
from .contract import SynthesizeRequest
from .wavutil import WavInfo, iter_chunks, parse_wav


class JobState(str, Enum):
    RECEIVED = "received"
    VALIDATED = "validated"
    SYNTHESIZING = "synthesizing"
    STREAMING = "streaming"
    COMPLETED = "completed"
    REJECTED = "rejected"
    FAILED = "failed"


_ALLOWED: dict[JobState, set[JobState]] = {
    JobState.RECEIVED: {JobState.VALIDATED, JobState.REJECTED},
    JobState.VALIDATED: {JobState.SYNTHESIZING, JobState.REJECTED, JobState.FAILED},
    JobState.SYNTHESIZING: {JobState.STREAMING, JobState.FAILED},
    JobState.STREAMING: {JobState.COMPLETED, JobState.FAILED},
    JobState.COMPLETED: set(),
    JobState.REJECTED: set(),
    JobState.FAILED: set(),
}


class InvalidTransition(RuntimeError):
    pass


class EngineConfigError(Exception):
    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


class EngineUnavailable(Exception):
    pass


def log_event(event: str, **fields: object) -> None:
    record = {"event": event, **fields}
    print(json.dumps(record, ensure_ascii=False, default=str), file=sys.stderr)


class SynthesisJob:
    """Explicit states for one synthesize call. No boolean flag soup."""

    def __init__(self, text: str, engine: str):
        self.id = uuid.uuid4().hex[:12]
        self.text = text
        self.engine = engine
        self.state = JobState.RECEIVED
        self.history: list[JobState] = [JobState.RECEIVED]
        self.error: str | None = None
        log_event("job_transition", job_id=self.id, state=self.state.value, engine=engine)

    def transition(self, new: JobState, **fields: object) -> None:
        if new not in _ALLOWED[self.state]:
            raise InvalidTransition(
                f"cannot move from {self.state.value} to {new.value}"
            )
        self.state = new
        self.history.append(new)
        if new in (JobState.FAILED, JobState.REJECTED):
            self.error = str(fields.get("error", "")) or None
        log_event(
            "job_transition",
            job_id=self.id,
            state=new.value,
            engine=self.engine,
            **fields,
        )


def _synth_kwargs(request: SynthesizeRequest) -> dict:
    kwargs: dict = {"language": request.language}
    if request.voice:
        kwargs["voice"] = request.voice
    if request.engine == "fake":
        kwargs["sample_rate"] = request.sample_rate
    return kwargs


def resolve_engine(request: SynthesizeRequest, config: ServiceConfig):
    """Build an engine from the request name plus server configuration."""

    from tts_engine import create_engine

    if request.engine == "fake":
        return create_engine(
            "fake",
            sample_rate=request.sample_rate,
            chunk_size=config.chunk_size,
        )
    if request.engine == "edge":
        return create_engine("edge")
    if request.engine == "piper":
        if not config.piper_model_path:
            raise EngineConfigError(
                "Piper requires TTS_PIPER_MODEL_PATH or --piper-model. "
                "The service does not look for a model file in the working directory.",
                field="engine",
            )
        return create_engine(
            "piper",
            model_path=config.piper_model_path,
            config_path=config.piper_config_path,
            voice=request.voice,
        )
    if request.engine == "kokoro":
        if not config.kokoro_model_path:
            raise EngineConfigError(
                "Kokoro requires TTS_KOKORO_MODEL_PATH or --kokoro-model.",
                field="engine",
            )
        return create_engine(
            "kokoro",
            model_path=config.kokoro_model_path,
            voice=request.voice,
        )
    if request.engine == "xtts":
        model = config.xtts_model or XTTS_CATALOG_ID
        return create_engine("xtts", model_name=model)
    raise EngineConfigError(
        f"unsupported engine: {request.engine}",
        field="engine",
    )


def stream_from_engine(engine, request: SynthesizeRequest, config: ServiceConfig):
    kwargs = _synth_kwargs(request)
    if hasattr(engine, "synthesize_stream"):
        return engine.synthesize_stream(request.text, **kwargs)

    fd, raw_path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    path = Path(raw_path)
    try:
        engine.synthesize(request.text, str(path), **kwargs)
        data = path.read_bytes()
    finally:
        path.unlink(missing_ok=True)
    info = parse_wav(data)
    return info, iter_chunks(data, config.chunk_size)


def open_synthesis(request: SynthesizeRequest, config: ServiceConfig):
    """Move a job to STREAMING and return ``(WavInfo, chunks, job)``."""

    job = SynthesisJob(request.text, request.engine)
    try:
        job.transition(JobState.VALIDATED)
        engine = resolve_engine(request, config)
        job.transition(JobState.SYNTHESIZING)
        info, chunks = stream_from_engine(engine, request, config)
        job.transition(JobState.STREAMING)
    except EngineConfigError as exc:
        job.transition(JobState.REJECTED, error=str(exc))
        raise
    except Exception as exc:
        if job.state not in (JobState.FAILED, JobState.REJECTED, JobState.COMPLETED):
            job.transition(JobState.FAILED, error=str(exc))
        raise EngineUnavailable(str(exc)) from exc
    return info, chunks, job


def synthesize_to_bytes(request: SynthesizeRequest, config: ServiceConfig) -> bytes:
    """Run the job to completion and refuse a duration/byte mismatch."""

    info, chunks, job = open_synthesis(request, config)
    try:
        data = b"".join(chunks)
        parsed = parse_wav(data)
    except Exception as exc:
        job.transition(JobState.FAILED, error=str(exc))
        raise EngineUnavailable(str(exc)) from exc
    if (
        parsed.duration_ms != info.duration_ms
        or parsed.pcm_nbytes != info.pcm_nbytes
        or len(data) != info.file_nbytes
    ):
        job.transition(JobState.FAILED, error="audio duration does not match wav bytes")
        raise EngineUnavailable("audio duration does not match wav bytes")
    job.transition(
        JobState.COMPLETED,
        bytes=len(data),
        duration_ms=parsed.duration_ms,
    )
    return data

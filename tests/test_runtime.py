"""Synthesis job transitions and explicit Piper paths."""

from pathlib import Path

import pytest

from tts_engine.piper import resolve_piper_paths
from tts_engine.runtime import InvalidTransition, JobState, SynthesisJob


def test_job_reaches_completed_only_along_the_happy_path():
    job = SynthesisJob("hi", "fake")
    assert job.state is JobState.RECEIVED
    job.transition(JobState.VALIDATED)
    job.transition(JobState.SYNTHESIZING)
    job.transition(JobState.STREAMING)
    job.transition(JobState.COMPLETED)
    assert [state.value for state in job.history] == [
        "received",
        "validated",
        "synthesizing",
        "streaming",
        "completed",
    ]
    with pytest.raises(InvalidTransition):
        job.transition(JobState.FAILED)


def test_rejected_job_cannot_start_synthesis():
    job = SynthesisJob("hi", "piper")
    job.transition(JobState.REJECTED, error="missing model")
    assert job.error == "missing model"
    with pytest.raises(InvalidTransition):
        job.transition(JobState.SYNTHESIZING)


def test_piper_paths_require_an_explicit_model(tmp_path: Path):
    with pytest.raises(ValueError, match="TTS_PIPER_MODEL_PATH"):
        resolve_piper_paths(None, None)
    model = tmp_path / "voice.onnx"
    model.write_bytes(b"onnx")
    sidecar = Path(str(model) + ".json")
    sidecar.write_text("{}", encoding="utf-8")
    other = tmp_path / "other.json"
    other.write_text("{}", encoding="utf-8")
    assert resolve_piper_paths(str(model), None) == (str(model), str(sidecar))
    assert resolve_piper_paths(str(model), str(other)) == (str(model), str(other))

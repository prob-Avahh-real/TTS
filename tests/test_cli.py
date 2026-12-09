"""CLI help and fake-engine smoke. No model download."""

import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

from tts_engine.cli import main
from tts_engine.wavutil import parse_wav

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "stub_hi.wav"


def test_help_lists_the_two_commands(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    output = capsys.readouterr().out
    assert "synthesize" in output
    assert "serve" in output
    assert "/synthesize" in output


def test_module_help_smoke():
    proc = subprocess.run(
        [sys.executable, "-m", "tts_engine", "--help"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert "synthesize" in proc.stdout
    assert "serve" in proc.stdout


def _installed_script() -> str:
    found = shutil.which("brynn-tts")
    candidates = [Path(found)] if found else []
    scripts = sysconfig.get_path("scripts")
    if scripts:
        candidates.append(Path(scripts) / "brynn-tts")
    candidates.append(Path.home() / ".local" / "bin" / "brynn-tts")
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise AssertionError(f"brynn-tts entry point was not installed; looked at {candidates}")


def test_console_script_help():
    script = _installed_script()
    proc = subprocess.run([script, "--help"], check=False, capture_output=True, text=True)
    assert proc.returncode == 0
    assert "synthesize" in proc.stdout
    assert "serve" in proc.stdout
    assert "/synthesize" in proc.stdout
    detail = subprocess.run(
        [script, "synthesize", "--help"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert detail.returncode == 0
    assert "fake" in detail.stdout
    assert "--piper-model" in detail.stdout


def test_synthesize_smoke_with_fake_engine(tmp_path):
    destination = tmp_path / "out.wav"
    code = main(
        [
            "synthesize",
            "--text",
            "hi",
            "--engine",
            "fake",
            "--output",
            str(destination),
        ]
    )
    assert code == 0
    audio = destination.read_bytes()
    assert audio == FIXTURE.read_bytes()
    assert parse_wav(audio).duration_ms == 200


def test_synthesize_subprocess_smoke(tmp_path):
    destination = tmp_path / "nested" / "out.wav"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "tts_engine",
            "synthesize",
            "--text",
            "hi",
            "--engine",
            "fake",
            "--output",
            str(destination),
        ],
        check=False,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr.decode()
    assert destination.read_bytes() == FIXTURE.read_bytes()


def test_piper_without_a_configured_model_exits(tmp_path, monkeypatch):
    monkeypatch.delenv("TTS_PIPER_MODEL_PATH", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "zh_CN-xiaoyan-medium.onnx").write_bytes(b"x")
    code = main(
        [
            "synthesize",
            "--text",
            "hi",
            "--engine",
            "piper",
            "--output",
            str(tmp_path / "out.wav"),
        ]
    )
    assert code == 2
    assert not (tmp_path / "out.wav").exists()

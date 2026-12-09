"""Duration and PCM byte length against the committed stub fixture."""

from pathlib import Path

from tts_engine.stub import StubEngine
from tts_engine.wavutil import parse_wav, render_stub_wav

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "stub_hi.wav"


def test_fixture_duration_matches_pcm_bytes():
    data = FIXTURE.read_bytes()
    info = parse_wav(data)
    assert data[:4] == b"RIFF"
    assert info.sample_rate == 16000
    assert info.channels == 1
    assert info.bits_per_sample == 16
    assert info.duration_ms == 200
    assert info.pcm_nbytes == info.sample_rate * info.duration_ms // 1000 * 2
    assert info.pcm_nbytes == 6400
    assert len(data) == 44 + info.pcm_nbytes
    assert len(data) == info.file_nbytes


def test_stub_engine_matches_fixture_and_scales_with_text():
    engine = StubEngine()
    assert engine.render("hi") == FIXTURE.read_bytes()
    short = parse_wav(engine.render("a"))
    longer = parse_wav(engine.render("abcd"))
    assert short.duration_ms == 100
    assert longer.duration_ms == 400
    assert longer.pcm_nbytes == short.pcm_nbytes * 4
    assert engine.render("hi") == render_stub_wav("hi")


def test_sample_rate_changes_bytes_not_the_stated_duration():
    info = parse_wav(StubEngine(sample_rate=8000).render("hi"))
    assert info.sample_rate == 8000
    assert info.duration_ms == 200
    assert info.pcm_nbytes == 8000 * 200 // 1000 * 2
    assert info.file_nbytes == 44 + info.pcm_nbytes

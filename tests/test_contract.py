"""POST /synthesize contract tests. The fake engine needs no weights."""

import json
import socket
from pathlib import Path

import pytest

from tts_engine.config import ServiceConfig, XTTS_CATALOG_ID
from tts_engine.contract import (
    ALLOWED_FIELDS,
    ENGINES,
    SYNTHESIZE_REQUEST_SCHEMA,
    parse_synthesize_request,
)
from tts_engine.runtime import EngineConfigError, open_synthesis
from tts_engine.wavutil import parse_wav

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "stub_hi.wav"


def _post(port, payload=None, raw=None):
    import http.client

    body = raw if raw is not None else json.dumps(payload).encode("utf-8")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request(
        "POST",
        "/synthesize",
        body=body,
        headers={"Content-Type": "application/json", "Content-Length": str(len(body))},
    )
    response = conn.getresponse()
    data = response.read()
    status = response.status
    headers = {key.lower(): value for key, value in response.getheaders()}
    conn.close()
    return status, headers, data


def _read_chunked(port, payload):
    body = json.dumps(payload).encode("utf-8")
    request = (
        "POST /synthesize HTTP/1.1\r\n"
        f"Host: 127.0.0.1:{port}\r\n"
        "Content-Type: application/json\r\n"
        f"Content-Length: {len(body)}\r\n"
        "Connection: close\r\n"
        "\r\n"
    ).encode("ascii") + body
    sock = socket.create_connection(("127.0.0.1", port), timeout=5)
    sock.sendall(request)
    data = b""
    while b"\r\n\r\n" not in data:
        packet = sock.recv(4096)
        assert packet, "connection closed before headers"
        data += packet
    header, rest = data.split(b"\r\n\r\n", 1)
    frames = 0
    audio = b""
    while True:
        while b"\r\n" not in rest:
            more = sock.recv(4096)
            assert more, "connection closed inside a chunk"
            rest += more
        line, rest = rest.split(b"\r\n", 1)
        size = int(line, 16)
        if size == 0:
            break
        frames += 1
        while len(rest) < size + 2:
            more = sock.recv(4096)
            assert more, "connection closed inside chunk data"
            rest += more
        audio += rest[:size]
        rest = rest[size + 2 :]
    sock.close()
    return header, audio, frames


def test_schema_locks_the_request_boundary():
    assert SYNTHESIZE_REQUEST_SCHEMA["required"] == ["text", "engine"]
    assert set(SYNTHESIZE_REQUEST_SCHEMA["properties"]) == ALLOWED_FIELDS
    assert SYNTHESIZE_REQUEST_SCHEMA["additionalProperties"] is False
    assert list(ENGINES) == SYNTHESIZE_REQUEST_SCHEMA["properties"]["engine"]["enum"]
    assert "piper_model_path" not in ALLOWED_FIELDS
    for prop in SYNTHESIZE_REQUEST_SCHEMA["properties"].values():
        default = prop.get("default")
        if isinstance(default, str):
            assert not default.startswith("/")
            assert "onnx" not in default


def test_request_validation_errors():
    with pytest.raises(Exception) as missing:
        parse_synthesize_request({})
    assert missing.value.field == "text"
    with pytest.raises(Exception) as no_engine:
        parse_synthesize_request({"text": "hi"})
    assert no_engine.value.field == "engine"
    with pytest.raises(Exception):
        parse_synthesize_request({"text": "hi", "engine": "nope"})
    with pytest.raises(Exception) as injected:
        parse_synthesize_request(
            {"text": "hi", "engine": "fake", "piper_model_path": "/tmp/voice.onnx"}
        )
    assert injected.value.field == "piper_model_path"


def test_post_synthesize_streams_wav(server):
    port = server.server_address[1]
    header, audio, frames = _read_chunked(port, {"text": "hi", "engine": "fake"})
    assert header.startswith(b"HTTP/1.1 200")
    assert b"Content-Type: audio/wav" in header
    assert b"Transfer-Encoding: chunked" in header
    assert b"X-Audio-Duration-Ms: 200" in header
    assert b"X-Audio-Sample-Rate: 16000" in header
    assert b"X-Audio-Engine: fake" in header
    assert frames >= 2
    info = parse_wav(audio)
    assert info.duration_ms == 200
    assert info.pcm_nbytes == 6400
    assert len(audio) == info.file_nbytes
    assert audio == FIXTURE.read_bytes()


def test_post_rejects_bad_contract(server):
    port = server.server_address[1]
    status, _headers, body = _post(port, {})
    payload = json.loads(body)
    assert status == 400
    assert payload["code"] == "invalid_request"
    assert payload["field"] == "text"

    status, _headers, body = _post(port, raw=b"not-json")
    assert status == 400
    assert json.loads(body)["field"] == "body"

    status, _headers, body = _post(port, {"text": "hi", "engine": "piper"})
    payload = json.loads(body)
    assert status == 400
    assert "TTS_PIPER_MODEL_PATH" in payload["error"]


def test_health(server):
    import http.client

    port = server.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", "/health")
    response = conn.getresponse()
    body = json.loads(response.read())
    conn.close()
    assert response.status == 200
    assert body["status"] == "ok"


def test_piper_does_not_guess_a_model_in_the_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "zh_CN-xiaoyan-medium.onnx").write_bytes(b"not-a-real-model")
    request = parse_synthesize_request({"text": "hi", "engine": "piper"})
    with pytest.raises(EngineConfigError, match="TTS_PIPER_MODEL_PATH"):
        open_synthesis(request, ServiceConfig())


def test_xtts_default_is_a_catalog_id(monkeypatch):
    seen = {}

    def fake_create(engine_type, **kwargs):
        seen["engine"] = engine_type
        seen["kwargs"] = kwargs
        from tts_engine.stub import StubEngine

        return StubEngine()

    monkeypatch.setattr("tts_engine.create_engine", fake_create)
    request = parse_synthesize_request({"text": "hi", "engine": "xtts"})
    _info, _chunks, job = open_synthesis(request, ServiceConfig())
    assert seen["engine"] == "xtts"
    assert seen["kwargs"]["model_name"] == XTTS_CATALOG_ID
    assert not XTTS_CATALOG_ID.startswith("/")
    from tts_engine.runtime import JobState

    job.transition(JobState.COMPLETED)

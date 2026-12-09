"""HTTP contract: POST /synthesize streams a WAV body."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import ServiceConfig
from .contract import RESPONSE_HEADERS, ContractError, parse_synthesize_request
from .runtime import EngineConfigError, EngineUnavailable, JobState, log_event, open_synthesis

MAX_BODY_BYTES = 1_000_000


class SynthesizeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    config = ServiceConfig()

    def log_message(self, fmt: str, *args) -> None:
        log_event("http_access", message=fmt % args, path=self.path)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/health":
            self._send_json(200, {"status": "ok", "service": "brynn-tts"})
            return
        self._send_json(404, {"error": "not found", "code": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        if path != "/synthesize":
            self._send_json(404, {"error": "not found", "code": "not_found"})
            return
        try:
            payload = self._read_json()
            request = parse_synthesize_request(payload)
        except ContractError as exc:
            self._send_json(
                400,
                {"error": str(exc), "code": "invalid_request", "field": exc.field},
            )
            return
        try:
            info, chunks, job = open_synthesis(request, self.config)
        except EngineConfigError as exc:
            self._send_json(
                400,
                {"error": str(exc), "code": "invalid_request", "field": exc.field},
            )
            return
        except EngineUnavailable as exc:
            self._send_json(
                503,
                {"error": str(exc), "code": "engine_unavailable"},
            )
            return

        self.send_response(200)
        self.send_header("Content-Type", RESPONSE_HEADERS["Content-Type"])
        self.send_header("X-Audio-Duration-Ms", str(info.duration_ms))
        self.send_header("X-Audio-Sample-Rate", str(info.sample_rate))
        self.send_header("X-Audio-Engine", request.engine)
        self.send_header("X-Job-Id", job.id)
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Connection", "close")
        self.end_headers()
        written = 0
        try:
            for chunk in chunks:
                self._write_chunk(chunk)
                written += len(chunk)
            self._write_chunk(b"")
            self.wfile.flush()
        except Exception as exc:
            job.transition(JobState.FAILED, error=str(exc))
            log_event("stream_failed", job_id=job.id, error=str(exc))
            self.close_connection = True
            return
        if written != info.file_nbytes:
            job.transition(
                JobState.FAILED,
                error=f"wrote {written} bytes, expected {info.file_nbytes}",
            )
        else:
            job.transition(
                JobState.COMPLETED,
                bytes=written,
                duration_ms=info.duration_ms,
            )
        self.close_connection = True

    def _read_json(self) -> dict:
        length_header = self.headers.get("Content-Length")
        if length_header is None:
            raise ContractError("Content-Length is required", field="body")
        try:
            length = int(length_header)
        except ValueError as exc:
            raise ContractError("invalid Content-Length", field="body") from exc
        if length < 0 or length > MAX_BODY_BYTES:
            raise ContractError("body is too large", field="body")
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ContractError("body must be JSON", field="body") from exc
        if not isinstance(payload, dict):
            raise ContractError("body must be a JSON object", field="body")
        return payload

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def _write_chunk(self, chunk: bytes) -> None:
        self.wfile.write(f"{len(chunk):X}\r\n".encode("ascii"))
        self.wfile.write(chunk)
        self.wfile.write(b"\r\n")


def make_server(host: str, port: int, config: ServiceConfig) -> ThreadingHTTPServer:
    class Handler(SynthesizeHandler):
        pass

    Handler.config = config
    return ThreadingHTTPServer((host, port), Handler)

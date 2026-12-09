"""Single CLI: ``brynn-tts synthesize`` and ``brynn-tts serve``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import ServiceConfig
from .contract import ENGINES, ContractError, parse_synthesize_request
from .http_api import make_server
from .runtime import EngineConfigError, EngineUnavailable, log_event, synthesize_to_bytes


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="brynn-tts",
        description=(
            "Shared multi-engine TTS service. "
            "POST /synthesize streams audio/wav. "
            "Local model paths come from flags or TTS_* environment variables, "
            "never from the working directory."
        ),
    )
    commands = parser.add_subparsers(dest="command", required=True)

    synthesize = commands.add_parser(
        "synthesize",
        help="Synthesize text to a WAV file or stdout",
    )
    synthesize.add_argument("--text", required=True, help="Text to speak")
    synthesize.add_argument(
        "--engine",
        required=True,
        choices=list(ENGINES),
        help="Engine name. Use fake for a deterministic stub with no weights.",
    )
    synthesize.add_argument("--language", default="zh")
    synthesize.add_argument("--voice", default=None)
    synthesize.add_argument("--sample-rate", type=int, default=16000)
    synthesize.add_argument(
        "--output",
        required=True,
        help="Output WAV path, or - for stdout",
    )
    _add_model_flags(synthesize)

    serve = commands.add_parser(
        "serve",
        help="Serve POST /synthesize as a chunked WAV response",
    )
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)
    serve.add_argument("--chunk-size", type=int, default=1024)
    _add_model_flags(serve)
    return parser


def _add_model_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--piper-model",
        default=None,
        help="Piper .onnx file (overrides TTS_PIPER_MODEL_PATH)",
    )
    parser.add_argument(
        "--piper-config",
        default=None,
        help="Piper .onnx.json file (overrides TTS_PIPER_CONFIG_PATH)",
    )
    parser.add_argument(
        "--kokoro-model",
        default=None,
        help="Kokoro weights (overrides TTS_KOKORO_MODEL_PATH)",
    )
    parser.add_argument(
        "--xtts-model",
        default=None,
        help="XTTS catalog id or explicit path (overrides TTS_XTTS_MODEL)",
    )


def _config_from_args(args: argparse.Namespace) -> ServiceConfig:
    return ServiceConfig.from_env(
        piper_model_path=args.piper_model,
        piper_config_path=args.piper_config,
        kokoro_model_path=args.kokoro_model,
        xtts_model=args.xtts_model,
        chunk_size=getattr(args, "chunk_size", None),
    )


def cmd_synthesize(args: argparse.Namespace) -> int:
    config = _config_from_args(args)
    try:
        request = parse_synthesize_request(
            {
                "text": args.text,
                "engine": args.engine,
                "language": args.language,
                "voice": args.voice,
                "sample_rate": args.sample_rate,
            }
        )
        audio = synthesize_to_bytes(request, config)
    except (ContractError, EngineConfigError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except EngineUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3

    if args.output == "-":
        sys.stdout.buffer.write(audio)
        return 0
    destination = Path(args.output)
    if destination.parent and str(destination.parent) not in ("", "."):
        destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(audio)
    log_event("wrote_audio", path=str(destination), bytes=len(audio))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    config = _config_from_args(args)
    if config.chunk_size < 1:
        print("error: --chunk-size must be positive", file=sys.stderr)
        return 2
    server = make_server(args.host, args.port, config)
    host, port = server.server_address[:2]
    log_event("serve_start", host=host, port=port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "synthesize":
        return cmd_synthesize(args)
    if args.command == "serve":
        return cmd_serve(args)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())

# brynn-tts

Shared multi-engine Python TTS service. One CLI, and one HTTP contract: `POST /synthesize` streams a PCM WAV body.

Engines: `edge`, `piper`, `kokoro`, `xtts`, and `fake`. `fake` is a deterministic stub for tests and smoke runs. It does not download weights and does not use a GPU.

## Install

```bash
python -m pip install -e ".[dev]"
brynn-tts --help
```

Optional engine extras: `.[edge]`, `.[piper]`, `.[xtts]`. The core package does not install those weights or frameworks.

## Configuration

Local model files are never taken from the working directory. Set them on the process:

| Variable | Flag | Used by |
| --- | --- | --- |
| `TTS_PIPER_MODEL_PATH` | `--piper-model` | Piper `.onnx` file |
| `TTS_PIPER_CONFIG_PATH` | `--piper-config` | Piper `.onnx.json` sidecar |
| `TTS_KOKORO_MODEL_PATH` | `--kokoro-model` | Kokoro weights |
| `TTS_XTTS_MODEL` | `--xtts-model` | XTTS catalog id or an explicit path |

If `TTS_XTTS_MODEL` is unset, XTTS uses the Coqui catalog id `tts_models/multilingual/multi-dataset/xtts_v2`. That value is not a filesystem path.

Request JSON cannot carry filesystem paths.

## CLI

```bash
brynn-tts synthesize --text "hi" --engine fake --output out.wav
brynn-tts serve --host 127.0.0.1 --port 8080
```

`--output -` writes WAV bytes to stdout.

## HTTP

`POST /synthesize`

```json
{"text": "hi", "engine": "fake", "language": "zh", "sample_rate": 16000}
```

`text` and `engine` are required. `engine` is `edge`, `piper`, `kokoro`, `xtts`, or `fake`. `language` defaults to `zh`. `sample_rate` defaults to `16000` and must be one of `8000`, `16000`, `22050`, `24000`, `44100`. The `fake` engine honors `sample_rate`. Its duration is 100 ms per character.

Success:

- `200`
- `Content-Type: audio/wav`
- `Transfer-Encoding: chunked`
- `X-Audio-Duration-Ms`, `X-Audio-Sample-Rate`, `X-Audio-Engine`, `X-Job-Id`

The body is canonical 16-bit mono PCM WAV. Invalid JSON or a missing field returns `400` with `{"error","code":"invalid_request","field"}`. A missing engine dependency returns `503` with `code` `engine_unavailable`.

`GET /health` returns `{"status":"ok","service":"brynn-tts"}`.

Piper and Kokoro refuse to run until the matching model path is configured. A `.onnx` file sitting in the current directory is not picked up.

## Tests

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
```

The suite covers the HTTP contract, CLI help and a fake-engine synthesize, and WAV duration against `tests/fixtures/stub_hi.wav`. It does not need a GPU or a downloaded model.

Each synthesize call moves through `received → validated → synthesizing → streaming → completed` (or `rejected` / `failed`).

## Layout

- `tts-engine/tts_engine/` — factory (`create_engine`), engines, CLI, HTTP server
- `ai_prod/eardrop/` — TTS audio comparison tool
- `tests/` — offline contract, CLI, and duration tests

Engine-level notes remain in `tts-engine/README.md`.

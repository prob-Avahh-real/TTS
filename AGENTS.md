# TTS

Python multi-engine TTS service (`brynn-tts`): Edge-TTS, Piper, Kokoro, and XTTS-v2 behind `create_engine`, plus a CLI and `POST /synthesize`. `ai_prod/eardrop` compares TTS audio. The unrelated Go experiment has been removed.

## 用途与 Target 判定

| 平台 | 需要? | 方式 |
|------|-------|------|
| 移动端 | 不适用 | Python 语音合成服务，供其它项目通过 CLI / HTTP 调用 |
| 智能硬件 | 不适用 | 服务端音频合成，非穿戴固件 |

## 命令

```bash
python -m pip install -e ".[dev]"
brynn-tts --help
python -m pytest -q
```

Optional engines: `pip install -e ".[edge]"`, `.[piper]`, or `.[xtts]`. Model files come from `TTS_PIPER_MODEL_PATH`, `TTS_KOKORO_MODEL_PATH`, or `TTS_XTTS_MODEL`.

## Harness / Loop（助手）

- Guide = 本文件；Sensor = 仓库根目录 `tests/`（契约、CLI、时长）。`tts-engine/tests/` 仍是带 mock 的引擎单测
- 新增 TTS 后端统一走 `create_engine`；本地模型路径只来自配置，不写死在工作目录
- 离线测试使用 `fake` 引擎，不下载权重、不申请 GPU

## 验证环 / Done

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
```

**Done 示例**：`pytest` 通过；`POST /synthesize` 对 `fake` 引擎返回分块 WAV，时长与 PCM 字节数一致。

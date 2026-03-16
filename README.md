# http_semantic_api

A lightweight HTTP semantic inference service.

Chinese documentation: [README.zh-CN.md](README.zh-CN.md)

Testing guide: [TESTING.md](TESTING.md)

## Overview

This project contains three runtime layers:

1. Model inference
2. Optional structure memory
3. Optional manual feedback overlay

Decision flow:

1. Normalize input HTTP into model text
2. Run the checkpoint and get `score` and `margin`
3. Build `struct_key` from method, host, path, and query signature
4. Apply memory adjustment when enough history exists
5. Apply pending manual feedback when matched

## Layout

- `src/http_semantic_api/`: application code
- `config/settings.example.toml`: single config template
- `examples/`: request and response samples
- `data/`: optional local memory and feedback files
- `models/`: place your exported checkpoint here

## Quick start

1. Create a Python 3.11+ environment.
2. Install dependencies:

```bash
pip install -e .
```
3. Copy `config/settings.example.toml` to `config/settings.toml`.
   `config/settings.toml` is intended for local runtime only and should not be committed.
4. Put your checkpoint at `models/http_semantic_model.pt`.
5. Start the service:

```bash
python3 -m http_semantic_api.main
```

If you prefer `uvicorn` directly:

```bash
uvicorn http_semantic_api.main:app --host 0.0.0.0 --port 8000
```

## Runtime Requirements

- Python 3.11+
- `torch`
- `fastapi`
- `uvicorn`

## API

`POST /v1/http/score`

Request body accepts either:

- `raw_http`: full HTTP request text
- or structured fields: `method`, `url`, `http_version`, `headers`, `body`

Recommended usage:

- use `raw_http` if you already have a reconstructed HTTP request
- use structured fields if you are integrating from an application layer

Response includes:

- normalized request text
- score
- margin
- threshold
- verdict
- structure memory and feedback fields when enabled

Example request:

```bash
curl -X POST http://127.0.0.1:8000/v1/http/score \
  -H 'Content-Type: application/json' \
  --data @examples/predict-example.json
```

Example response: [predict-response-example.json](examples/predict-response-example.json)

Health check:

```bash
curl http://127.0.0.1:8000/healthz
```

Memory lookup:

```bash
curl "http://127.0.0.1:8000/v1/memory/lookup?method=POST&host=example.local&url=/api/login?redirect=%2Fadmin"
```

Feedback upsert:

```bash
curl -X POST http://127.0.0.1:8000/v1/feedback \
  -H 'Content-Type: application/json' \
  -d '{"http_method":"POST","http_host":"example.local","http_url":"/api/login?redirect=%2Fadmin","label":1,"weight":24.0,"note":"manual confirm"}'
```

## Config

Use `config/settings.example.toml` as the canonical template. For local runtime, create your own `config/settings.toml`.

Main sections:

- `[app]`: API host and port
- `[model]`: checkpoint path, threshold, device, CPU tuning
- `[memory]`: memory enable flag, storage path, learning thresholds
- `[feedback]`: feedback enable flag, storage path, reload interval

See [settings.example.toml](config/settings.example.toml).

## Detection Evaluation

Do not evaluate the model with only one request.

Prepare labeled samples such as:

- benign requests
- SQL injection
- XSS
- path traversal
- command execution

For detailed local validation, see [TESTING.md](TESTING.md).

## Docker

Build:

```bash
docker build -t http-semantic-api .
```

Run:

```bash
docker run --rm -p 8000:8000 \
  -v $(pwd)/config/settings.toml:/app/config/settings.toml:ro \
  -v $(pwd)/models:/app/models:ro \
  http-semantic-api
```

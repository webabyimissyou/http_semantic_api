# Testing Guide

This document describes how to test `http_semantic_api` as a standalone inference service.

## Test Goals

There are three different levels of testing:

1. Service startup
2. Inference correctness at the API level
3. Detection behavior on your own samples

## 1. Startup Test

Use a Python environment that already has `torch`, `fastapi`, and `uvicorn`.

Example command:

```bash
cd /path/to/http_semantic_api
PYTHONPATH=./src \
python -m uvicorn http_semantic_api.main:app --host 127.0.0.1 --port 8000
```

If port `8000` is busy, change it to another port such as `18000`.

Expected result:

- the process starts successfully
- the model file is loaded
- there is no exception during startup

Notes:

- `config/settings.example.toml` is the template
- `config/settings.toml` is the local runtime file
- the local `settings.toml` should not be committed in normal usage

Health check:

```bash
curl http://127.0.0.1:8000/healthz
```

Expected fields:

- `ok: true`
- `loaded: true`
- `memory_enabled`
- `feedback_enabled`

## 2. API Inference Test

The repository already includes an example request:

- [predict-example.json](examples/predict-example.json)

Run:

```bash
cd /path/to/http_semantic_api
curl -X POST http://127.0.0.1:8000/v1/http/score \
  -H 'Content-Type: application/json' \
  --data @examples/predict-example.json
```

Check these response fields:

- `verdict`
- `score`
- `margin`
- `normalized_http`
- `struct_key`

Expected behavior:

- HTTP status is `200`
- response is valid JSON
- `normalized_http` is not empty
- `score` is between `0` and `1`
- `margin > 0` means attack
- `margin <= 0` means benign

Example response is available here:

- [predict-response-example.json](examples/predict-response-example.json)

## 3. Detection Behavior Test

This is the most important test if you want to evaluate model quality.

Prepare your own labeled samples and send them one by one to `/v1/http/score`.

Recommended minimum sample groups:

1. Benign page access
2. SQL injection
3. XSS
4. Path traversal
5. Command execution payload

You should record:

- expected label
- predicted `verdict`
- predicted `score`
- predicted `margin`

Then count:

- TP: attack sample predicted as attack
- TN: benign sample predicted as benign
- FP: benign sample predicted as attack
- FN: attack sample predicted as benign

## 4. Memory Test

The structure-memory feature adjusts the model margin using accumulated structure statistics.

Lookup one structure:

```bash
curl "http://127.0.0.1:8000/v1/memory/lookup?method=POST&host=example.local&url=/api/login?redirect=%2Fadmin"
```

Check:

- `struct_key`
- `memory.total_w`
- `memory.attack_rate`
- `memory.confidence`

Then score the same request again and inspect:

- `memory_delta`
- `memory_total`
- `memory_attack_rate`
- `memory_confidence`

If `memory_total` is below the configured minimum count, `memory_delta` may stay `0`.

## 5. Feedback Test

Write a manual feedback record:

```bash
curl -X POST http://127.0.0.1:8000/v1/feedback \
  -H 'Content-Type: application/json' \
  -d '{"http_method":"POST","http_host":"example.local","http_url":"/api/login?redirect=%2Fadmin","label":1,"weight":24.0,"note":"manual confirm"}'
```

List feedback records:

```bash
curl http://127.0.0.1:8000/v1/feedback
```

Score the same request again and check:

- `feedback_used`
- `feedback_label`
- `feedback_weight`

Expected behavior:

- `feedback_used` becomes `true`
- the response reflects the manual feedback weight

Commit learned feedback:

```bash
curl -X POST http://127.0.0.1:8000/v1/feedback/commit \
  -H 'Content-Type: application/json' \
  -d '{"struct_keys":["POST|example.local|/api/login|q:redirect"],"cleanup":false,"model_version":"test","learned_note":"manual review"}'
```

## 6. Common Problems

### `ModuleNotFoundError: No module named 'torch'`

Your Python environment does not include PyTorch. Use an environment that already has `torch`, or install it first.

### Startup succeeds but port bind fails

This is usually an environment issue, not a model-loading issue. Try another port.

### `loaded: false`

The application did not finish startup. Check:

- model path in the local `config/settings.toml`
- file existence of `models/http_semantic_model.pt`
- Python environment dependencies

### `memory_delta` is always `0`

Possible reasons:

- memory is disabled
- memory file is empty
- the current structure key has too little accumulated weight
- configured `min_count` is too high

### `feedback_used` is always `false`

Possible reasons:

- feedback is disabled
- feedback file is empty
- the stored `struct_key` does not match the request
- the feedback record status is not `pending`

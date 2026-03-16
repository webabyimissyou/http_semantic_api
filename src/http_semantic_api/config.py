from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = ROOT / "config" / "settings.toml"


@dataclass(frozen=True)
class AppConfig:
    name: str
    host: str
    port: int


@dataclass(frozen=True)
class ModelConfig:
    path: Path
    threshold: float
    device: str
    max_len_override: int
    cpu_threads: int
    cpu_interop_threads: int
    cpu_quantize: bool


@dataclass(frozen=True)
class MemoryConfig:
    enabled: bool
    path: Path
    autosave_every: int
    autosave_interval_sec: int
    max_keys: int
    weight: float
    min_count: int
    max_abs_delta: float
    learn_min_abs_margin: float


@dataclass(frozen=True)
class FeedbackConfig:
    enabled: bool
    path: Path
    reload_sec: int


@dataclass(frozen=True)
class Settings:
    app: AppConfig
    model: ModelConfig
    memory: MemoryConfig
    feedback: FeedbackConfig


def _as_int(value: object, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _as_float(value: object, default: float) -> float:
    try:
        return float(value)
    except Exception:
        return default


def load_settings(config_path: str | os.PathLike[str] | None = None) -> Settings:
    path = Path(config_path or os.environ.get("HTTP_SEMANTIC_API_CONFIG") or DEFAULT_CONFIG_PATH).expanduser()
    payload = {}
    if path.exists():
        payload = tomllib.loads(path.read_text(encoding="utf-8"))

    app_cfg = dict(payload.get("app") or {})
    model_cfg = dict(payload.get("model") or {})
    memory_cfg = dict(payload.get("memory") or {})
    feedback_cfg = dict(payload.get("feedback") or {})

    app = AppConfig(
        name=str(app_cfg.get("name") or "http-semantic-api"),
        host=str(app_cfg.get("host") or "0.0.0.0"),
        port=_as_int(app_cfg.get("port"), 8000),
    )
    model = ModelConfig(
        path=(ROOT / str(model_cfg.get("path") or "models/http_semantic_model.pt")).resolve(),
        threshold=_as_float(model_cfg.get("threshold"), 0.41),
        device=str(model_cfg.get("device") or "auto"),
        max_len_override=max(0, _as_int(model_cfg.get("max_len_override"), 0)),
        cpu_threads=max(0, _as_int(model_cfg.get("cpu_threads"), 0)),
        cpu_interop_threads=max(0, _as_int(model_cfg.get("cpu_interop_threads"), 0)),
        cpu_quantize=bool(model_cfg.get("cpu_quantize", False)),
    )
    memory = MemoryConfig(
        enabled=bool(memory_cfg.get("enabled", True)),
        path=(ROOT / str(memory_cfg.get("path") or "data/http_structure_memory.json")).resolve(),
        autosave_every=max(1, _as_int(memory_cfg.get("autosave_every"), 100)),
        autosave_interval_sec=max(1, _as_int(memory_cfg.get("autosave_interval_sec"), 60)),
        max_keys=max(1000, _as_int(memory_cfg.get("max_keys"), 200000)),
        weight=_as_float(memory_cfg.get("weight"), 0.35),
        min_count=max(1, _as_int(memory_cfg.get("min_count"), 3)),
        max_abs_delta=_as_float(memory_cfg.get("max_abs_delta"), 0.8),
        learn_min_abs_margin=_as_float(memory_cfg.get("learn_min_abs_margin"), 0.8),
    )
    feedback = FeedbackConfig(
        enabled=bool(feedback_cfg.get("enabled", True)),
        path=(ROOT / str(feedback_cfg.get("path") or "data/http_structure_feedback.jsonl")).resolve(),
        reload_sec=max(1, _as_int(feedback_cfg.get("reload_sec"), 10)),
    )
    return Settings(app=app, model=model, memory=memory, feedback=feedback)

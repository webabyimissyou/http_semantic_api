from __future__ import annotations

import json
import math
import os
import re
import threading
import time
import urllib.parse
from typing import Any

from .config import MemoryConfig


def _now_ts() -> int:
    return int(time.time())


def _normalize_path(path: str) -> str:
    x = str(path or "/")
    if not x.startswith("/"):
        x = "/" + x
    segs = []
    for seg in x.split("/"):
        s = seg.strip().lower()
        if not s:
            continue
        if re.fullmatch(r"[0-9]+", s):
            segs.append(":num")
            continue
        if re.fullmatch(r"[0-9a-f]{8,}", s):
            segs.append(":hex")
            continue
        if re.fullmatch(r"[a-z0-9_-]{20,}", s):
            segs.append(":id")
            continue
        s = re.sub(r"\d+", "0", s)
        segs.append(s)
    return "/" + "/".join(segs)


def build_struct_key(method: str, host: str, url: str) -> str:
    method = str(method or "GET").upper().strip() or "GET"
    host = str(host or "").strip().lower()
    url = str(url or "/")
    try:
        ps = urllib.parse.urlsplit(url)
        path = _normalize_path(ps.path or "/")
        qsl = urllib.parse.parse_qsl(ps.query, keep_blank_values=True)
        qkeys = sorted({str(k).lower() for k, _ in qsl if k})
    except Exception:
        path = _normalize_path(url)
        qkeys = []
    qsig = ",".join(qkeys[:24])
    return f"{method}|{host}|{path}|q:{qsig}"


class HTTPStructureMemory:
    def __init__(self, config: MemoryConfig):
        self.path = str(config.path)
        self.autosave_every = int(config.autosave_every)
        self.autosave_interval_sec = int(config.autosave_interval_sec)
        self.max_keys = int(config.max_keys)
        self.lock = threading.Lock()
        self.data: dict[str, dict[str, float]] = {}
        self.updates_since_save = 0
        self.last_save_ts = 0
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self.path):
            self.data = {}
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                obj = json.load(f)
            if isinstance(obj, dict):
                items = obj.get("items")
                if isinstance(items, dict):
                    self.data = {str(k): dict(v) for k, v in items.items() if isinstance(v, dict)}
                else:
                    self.data = {str(k): dict(v) for k, v in obj.items() if isinstance(v, dict)}
        except Exception:
            self.data = {}

    def _save_unlocked(self) -> None:
        tmp = self.path + ".tmp"
        payload = {"saved_at": _now_ts(), "items": self.data}
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        os.replace(tmp, self.path)
        self.updates_since_save = 0
        self.last_save_ts = _now_ts()

    def maybe_save(self) -> None:
        with self.lock:
            if self.updates_since_save >= self.autosave_every:
                self._save_unlocked()
                return
            if _now_ts() - self.last_save_ts >= self.autosave_interval_sec and self.updates_since_save > 0:
                self._save_unlocked()

    def query(self, key: str) -> dict[str, float]:
        with self.lock:
            rec = dict(self.data.get(key, {}))
        total_w = float(rec.get("total_w", 0.0))
        attack_w = float(rec.get("attack_w", 0.0))
        attack_rate = attack_w / total_w if total_w > 1e-9 else 0.5
        confidence = min(1.0, math.log1p(max(total_w, 0.0)) / math.log1p(200.0))
        return {
            "total_w": total_w,
            "attack_w": attack_w,
            "attack_rate": attack_rate,
            "confidence": confidence,
            "last_seen": float(rec.get("last_seen", 0.0)),
        }

    def observe(self, key: str, label: int, weight: float = 1.0) -> None:
        w = max(float(weight), 0.0)
        y = 1 if int(label) == 1 else 0
        if w <= 0:
            return
        with self.lock:
            rec = self.data.get(key)
            if rec is None:
                rec = {"total_w": 0.0, "attack_w": 0.0, "last_seen": 0.0}
                self.data[key] = rec
            rec["total_w"] = float(rec.get("total_w", 0.0)) + w
            rec["attack_w"] = float(rec.get("attack_w", 0.0)) + (w if y == 1 else 0.0)
            rec["last_seen"] = float(_now_ts())
            self.updates_since_save += 1

            if len(self.data) > self.max_keys:
                n_drop = max(1, int(self.max_keys * 0.05))
                oldest = sorted(self.data.items(), key=lambda kv: float(kv[1].get("last_seen", 0.0)))[:n_drop]
                for k, _ in oldest:
                    self.data.pop(k, None)
        self.maybe_save()

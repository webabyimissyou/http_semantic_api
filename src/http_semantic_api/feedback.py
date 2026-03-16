from __future__ import annotations

import json
import os
import threading
import time
from hashlib import sha1
from typing import Any

from .config import FeedbackConfig
from .memory import build_struct_key


_FILE_LOCK = threading.Lock()


def _parse_label(v: Any) -> int | None:
    if isinstance(v, bool):
        return 1 if v else 0
    if isinstance(v, (int, float)):
        return 1 if float(v) > 0 else 0
    s = str(v or "").strip().lower()
    if s in {"1", "attack", "malicious", "攻击"}:
        return 1
    if s in {"0", "normal", "benign", "正常"}:
        return 0
    return None


def _parse_status(v: Any) -> str:
    s = str(v or "").strip().lower()
    if s in {"learned", "archived"}:
        return s
    return "pending"


def build_struct_key_from_obj(obj: dict[str, Any]) -> str:
    k = str((obj or {}).get("struct_key") or "").strip()
    if k:
        return k
    return build_struct_key(
        method=(obj or {}).get("http_method") or "GET",
        host=(obj or {}).get("http_host") or "",
        url=(obj or {}).get("http_url") or "/",
    )


def _normalize_record(obj: dict[str, Any], now_ts: float | None = None) -> dict[str, Any] | None:
    if not isinstance(obj, dict):
        return None
    key = build_struct_key_from_obj(obj)
    if not key:
        return None
    label = _parse_label(obj.get("label"))
    if label is None:
        return None
    try:
        weight = float(obj.get("weight", 24.0))
    except Exception:
        weight = 24.0
    if weight <= 0:
        return None
    now_ts = float(now_ts or time.time())
    method = str(obj.get("http_method") or "GET").strip().upper()
    host = str(obj.get("http_host") or "").strip().lower()
    url = str(obj.get("http_url") or "/").strip()
    note = str(obj.get("note") or "").strip()
    status = _parse_status(obj.get("status"))
    updated_at = float(obj.get("updated_at", now_ts))
    enabled = obj.get("enabled", True) is not False
    if status != "pending":
        enabled = False
    learned_at = obj.get("learned_at")
    try:
        learned_at = float(learned_at) if learned_at is not None else None
    except Exception:
        learned_at = None
    return {
        "id": sha1(key.encode("utf-8")).hexdigest()[:16],
        "struct_key": key,
        "http_method": method,
        "http_host": host,
        "http_url": url,
        "label": label,
        "weight": weight,
        "note": note,
        "status": status,
        "enabled": enabled,
        "learned_at": learned_at,
        "model_version": str(obj.get("model_version") or "").strip(),
        "learned_note": str(obj.get("learned_note") or "").strip(),
        "updated_at": updated_at,
    }


class HTTPStructureFeedbackStore:
    def __init__(self, config: FeedbackConfig) -> None:
        self.path = str(config.path)
        self.reload_sec = max(int(config.reload_sec), 1)
        self.lock = threading.Lock()
        self.items: dict[str, dict[str, Any]] = {}
        self.last_load_ts = 0.0
        self.last_mtime = 0.0
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._load(force=True)

    def _load(self, force: bool = False) -> None:
        now = time.time()
        if not force and (now - self.last_load_ts) < self.reload_sec:
            return
        self.last_load_ts = now
        if not os.path.exists(self.path):
            with self.lock:
                self.items = {}
                self.last_mtime = 0.0
            return
        try:
            mtime = os.path.getmtime(self.path)
        except Exception:
            return
        if (not force) and mtime <= self.last_mtime:
            return

        loaded: dict[str, dict[str, Any]] = {}
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                for line_no, line in enumerate(f, start=1):
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        obj = json.loads(s)
                    except Exception:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    if obj.get("enabled", True) is False:
                        continue
                    status = _parse_status(obj.get("status"))
                    if status != "pending":
                        continue
                    expire_at = obj.get("expire_at")
                    if expire_at is not None:
                        try:
                            if float(expire_at) <= now:
                                continue
                        except Exception:
                            continue
                    label = _parse_label(obj.get("label"))
                    if label is None:
                        continue
                    try:
                        weight = float(obj.get("weight", 24.0))
                    except Exception:
                        weight = 24.0
                    if weight <= 0:
                        continue
                    key = build_struct_key_from_obj(obj)
                    if not key:
                        continue
                    loaded[key] = {
                        "label": label,
                        "weight": weight,
                        "note": str(obj.get("note") or ""),
                        "status": status,
                        "line_no": line_no,
                        "updated_at": float(obj.get("updated_at", now)),
                    }
        except Exception:
            return
        with self.lock:
            self.items = loaded
            self.last_mtime = mtime

    def get(self, struct_key: str) -> dict[str, Any] | None:
        self._load(force=False)
        with self.lock:
            v = self.items.get(str(struct_key))
            return dict(v) if isinstance(v, dict) else None

    def force_reload(self) -> None:
        self._load(force=True)

    def list_records(self) -> list[dict[str, Any]]:
        return list_feedback_records(self.path)

    def upsert_record(self, record: dict[str, Any]) -> dict[str, Any]:
        rec = upsert_feedback_record(record, self.path)
        self.force_reload()
        return rec

    def commit_learning(
        self,
        struct_keys: list[str] | None = None,
        ids: list[str] | None = None,
        cleanup: bool = True,
        model_version: str = "",
        learned_note: str = "",
    ) -> dict[str, Any]:
        stat = commit_feedback_learning(
            struct_keys=struct_keys,
            ids=ids,
            cleanup=cleanup,
            model_version=model_version,
            learned_note=learned_note,
            path=self.path,
        )
        self.force_reload()
        return stat


def list_feedback_records(path: str) -> list[dict[str, Any]]:
    if not os.path.exists(path):
        return []
    now_ts = time.time()
    by_key: dict[str, dict[str, Any]] = {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s:
                    continue
                try:
                    obj = json.loads(s)
                except Exception:
                    continue
                rec = _normalize_record(obj, now_ts=now_ts)
                if not rec:
                    continue
                by_key[rec["struct_key"]] = rec
    except Exception:
        return []
    items = list(by_key.values())
    items.sort(key=lambda x: float(x.get("updated_at", 0.0)), reverse=True)
    return items


def save_feedback_records(records: list[dict[str, Any]], path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with _FILE_LOCK:
        dedup: dict[str, dict[str, Any]] = {}
        for r in records:
            rec = _normalize_record(r)
            if not rec:
                continue
            dedup[rec["struct_key"]] = rec
        out_items = list(dedup.values())
        out_items.sort(key=lambda x: float(x.get("updated_at", 0.0)))
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for r in out_items:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        os.replace(tmp, path)


def upsert_feedback_record(record: dict[str, Any], path: str) -> dict[str, Any]:
    now_ts = time.time()
    incoming = _normalize_record(record, now_ts=now_ts)
    if not incoming:
        raise ValueError("invalid feedback record")
    current = list_feedback_records(path)
    by_key = {str(x.get("struct_key")): x for x in current if x.get("struct_key")}
    if by_key.get(incoming["struct_key"]):
        incoming["updated_at"] = now_ts
    by_key[incoming["struct_key"]] = incoming
    save_feedback_records(list(by_key.values()), path)
    return incoming


def commit_feedback_learning(
    struct_keys: list[str] | None = None,
    ids: list[str] | None = None,
    cleanup: bool = True,
    model_version: str = "",
    learned_note: str = "",
    path: str = "",
) -> dict[str, Any]:
    keys_set = {str(x).strip() for x in (struct_keys or []) if str(x).strip()}
    ids_set = {str(x).strip() for x in (ids or []) if str(x).strip()}
    if not keys_set and not ids_set:
        return {"matched": 0, "learned": 0, "cleaned": 0, "total": len(list_feedback_records(path))}
    now_ts = time.time()
    current = list_feedback_records(path)
    next_records: list[dict[str, Any]] = []
    matched = 0
    learned = 0
    cleaned = 0
    for rec in current:
        rec_key = str(rec.get("struct_key") or "").strip()
        rec_id = str(rec.get("id") or "").strip()
        hit = (rec_key and rec_key in keys_set) or (rec_id and rec_id in ids_set)
        if not hit:
            next_records.append(rec)
            continue
        matched += 1
        learned += 1
        if cleanup:
            cleaned += 1
            continue
        new_rec = dict(rec)
        new_rec["status"] = "learned"
        new_rec["enabled"] = False
        new_rec["learned_at"] = now_ts
        new_rec["model_version"] = str(model_version or "")
        new_rec["learned_note"] = str(learned_note or "")
        new_rec["updated_at"] = now_ts
        next_records.append(new_rec)
    save_feedback_records(next_records, path)
    return {"matched": matched, "learned": learned, "cleaned": cleaned, "total": len(next_records)}

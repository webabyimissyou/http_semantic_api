from __future__ import annotations

from typing import Dict


HEADER_ORDER = [
    "Host",
    "User-Agent",
    "Accept",
    "Accept-Encoding",
    "Accept-Language",
    "Accept-Charset",
    "Cache-Control",
    "Pragma",
    "Connection",
    "Content-Type",
    "Content-Length",
    "Referer",
    "Cookie",
    "X-Forwarded-For",
]


def _normalize_header_name(name: str) -> str:
    return "-".join(part.capitalize() for part in str(name or "").split("-") if part)


def build_raw_http(
    raw_http: str | None = None,
    method: str | None = None,
    url: str | None = None,
    http_version: str | None = None,
    headers: Dict[str, str] | None = None,
    body: str | None = None,
) -> str:
    if str(raw_http or "").strip():
        return str(raw_http).replace("\r\n", "\n")

    req_method = str(method or "GET").strip().upper()
    req_url = str(url or "/").strip() or "/"
    req_version = str(http_version or "HTTP/1.1").strip() or "HTTP/1.1"

    header_map = {}
    for key, value in (headers or {}).items():
        key_str = _normalize_header_name(key)
        value_str = str(value or "").strip()
        if key_str and value_str:
            header_map[key_str] = value_str

    lines = [f"{req_method} {req_url} {req_version}"]
    used = set()
    for key in HEADER_ORDER:
        if key in header_map:
            lines.append(f"{key}: {header_map[key]}")
            used.add(key)
    for key in sorted(header_map):
        if key not in used:
            lines.append(f"{key}: {header_map[key]}")

    return "\n".join(lines) + "\n\n" + str(body or "")


def build_model_text(
    raw_http: str | None = None,
    method: str | None = None,
    url: str | None = None,
    http_version: str | None = None,
    headers: Dict[str, str] | None = None,
    body: str | None = None,
    body_text_max: int = 8192,
) -> str:
    text = build_raw_http(
        raw_http=raw_http,
        method=method,
        url=url,
        http_version=http_version,
        headers=headers,
        body=body,
    ).replace("\r\n", "\n")
    if "\n\n" not in text:
        return text
    head, req_body = text.split("\n\n", 1)
    return head + "\n\n" + req_body[:body_text_max]

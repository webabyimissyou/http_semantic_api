from __future__ import annotations

from typing import Dict

from pydantic import BaseModel, Field, model_validator


class ScoreRequest(BaseModel):
    raw_http: str = ""
    method: str = "GET"
    url: str = "/"
    http_version: str = "HTTP/1.1"
    headers: Dict[str, str] = Field(default_factory=dict)
    body: str = ""

    @model_validator(mode="after")
    def validate_payload(self) -> "ScoreRequest":
        if not self.raw_http.strip():
            if not str(self.method).strip():
                raise ValueError("method is required when raw_http is empty")
            if not str(self.url).strip():
                raise ValueError("url is required when raw_http is empty")
        return self


class ScoreResponse(BaseModel):
    verdict: str
    score: float
    margin: float
    threshold: float
    normalized_http: str
    model_kind: str
    device: str
    struct_key: str = ""
    memory_delta: float = 0.0
    memory_total: float = 0.0
    memory_attack_rate: float = 0.5
    memory_confidence: float = 0.0
    feedback_used: bool = False
    feedback_label: int = -1
    feedback_weight: float = 0.0


class FeedbackRecordIn(BaseModel):
    struct_key: str = ""
    http_method: str = "GET"
    http_host: str = ""
    http_url: str = "/"
    label: int | str = 0
    weight: float = 24.0
    note: str = ""
    enabled: bool = True


class FeedbackCommitIn(BaseModel):
    struct_keys: list[str] = Field(default_factory=list)
    ids: list[str] = Field(default_factory=list)
    cleanup: bool = True
    model_version: str = ""
    learned_note: str = ""

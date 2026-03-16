from __future__ import annotations

from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from .config import load_settings
from .feedback import HTTPStructureFeedbackStore
from .memory import HTTPStructureMemory, build_struct_key
from .schemas import FeedbackCommitIn, FeedbackRecordIn, ScoreRequest, ScoreResponse
from .service import SemanticHTTPService


settings = load_settings()
service: SemanticHTTPService | None = None
memory_store: HTTPStructureMemory | None = None
feedback_store: HTTPStructureFeedbackStore | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    del app
    global service, memory_store, feedback_store
    memory_store = HTTPStructureMemory(settings.memory) if settings.memory.enabled else None
    feedback_store = HTTPStructureFeedbackStore(settings.feedback) if settings.feedback.enabled else None
    service = SemanticHTTPService(
        settings.model,
        memory=memory_store,
        feedback=feedback_store,
        memory_weight=settings.memory.weight,
        memory_min_count=settings.memory.min_count,
        memory_max_abs_delta=settings.memory.max_abs_delta,
        memory_learn_min_abs_margin=settings.memory.learn_min_abs_margin,
    )
    yield
    service = None
    memory_store = None
    feedback_store = None


app = FastAPI(title=settings.app.name, lifespan=lifespan)


@app.get("/healthz")
def healthz() -> dict[str, object]:
    return {
        "ok": True,
        "service": settings.app.name,
        "model_path": str(settings.model.path),
        "loaded": service is not None,
        "memory_enabled": memory_store is not None,
        "feedback_enabled": feedback_store is not None,
    }


@app.post("/v1/http/score", response_model=ScoreResponse)
def score_http(request: ScoreRequest) -> ScoreResponse:
    if service is None:
        raise RuntimeError("model is not loaded")
    return service.score(request)


@app.get("/v1/memory/lookup")
def lookup_memory(method: str = "GET", host: str = "", url: str = "/") -> dict[str, object]:
    struct_key = build_struct_key(method, host, url)
    stat = memory_store.query(struct_key) if memory_store is not None else {}
    fb = feedback_store.get(struct_key) if feedback_store is not None else None
    return {"struct_key": struct_key, "memory": stat, "feedback": fb}


@app.get("/v1/feedback")
def list_feedback() -> list[dict[str, object]]:
    if feedback_store is None:
        return []
    return feedback_store.list_records()


@app.post("/v1/feedback")
def upsert_feedback(record: FeedbackRecordIn) -> dict[str, object]:
    if feedback_store is None:
        raise RuntimeError("feedback store is disabled")
    return feedback_store.upsert_record(record.model_dump())


@app.post("/v1/feedback/commit")
def commit_feedback(payload: FeedbackCommitIn) -> dict[str, object]:
    if feedback_store is None:
        raise RuntimeError("feedback store is disabled")
    return feedback_store.commit_learning(
        struct_keys=payload.struct_keys,
        ids=payload.ids,
        cleanup=payload.cleanup,
        model_version=payload.model_version,
        learned_note=payload.learned_note,
    )


def run() -> None:
    uvicorn.run(
        "http_semantic_api.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=False,
    )


if __name__ == "__main__":
    run()

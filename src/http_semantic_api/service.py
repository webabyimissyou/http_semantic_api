from .config import ModelConfig
from .http_text import build_model_text, build_raw_http
from .feedback import HTTPStructureFeedbackStore
from .memory import HTTPStructureMemory, build_struct_key
from .model_loader import SemanticHTTPPipe
from .schemas import ScoreRequest, ScoreResponse


class SemanticHTTPService:
    def __init__(self, model_config: ModelConfig, memory: HTTPStructureMemory | None = None, feedback: HTTPStructureFeedbackStore | None = None, memory_weight: float = 0.35, memory_min_count: int = 3, memory_max_abs_delta: float = 0.8, memory_learn_min_abs_margin: float = 0.8):
        self.config = model_config
        self.pipe = SemanticHTTPPipe(model_config)
        self.memory = memory
        self.feedback = feedback
        self.memory_weight = float(memory_weight)
        self.memory_min_count = int(memory_min_count)
        self.memory_max_abs_delta = float(memory_max_abs_delta)
        self.memory_learn_min_abs_margin = float(memory_learn_min_abs_margin)

    def score(self, request: ScoreRequest) -> ScoreResponse:
        normalized_http = build_raw_http(
            raw_http=request.raw_http,
            method=request.method,
            url=request.url,
            http_version=request.http_version,
            headers=request.headers,
            body=request.body,
        )
        model_text = build_model_text(
            raw_http=request.raw_http,
            method=request.method,
            url=request.url,
            http_version=request.http_version,
            headers=request.headers,
            body=request.body,
        )
        score, margin = self.pipe.score(model_text)
        struct_key = build_struct_key(request.method, request.headers.get("Host", ""), request.url)
        memory_delta = 0.0
        memory_total = 0.0
        memory_attack_rate = 0.5
        memory_confidence = 0.0
        feedback_used = False
        feedback_label = -1
        feedback_weight = 0.0

        if self.memory is not None:
            stat = self.memory.query(struct_key)
            memory_total = float(stat.get("total_w", 0.0))
            attack_w = float(stat.get("attack_w", 0.0))
            memory_attack_rate = float(stat.get("attack_rate", 0.5))
            memory_confidence = float(stat.get("confidence", 0.0))
            if self.feedback is not None:
                fb = self.feedback.get(struct_key)
                if isinstance(fb, dict):
                    feedback_label = 1 if int(fb.get("label", 0)) == 1 else 0
                    feedback_weight = max(float(fb.get("weight", 0.0)), 0.0)
                    if feedback_weight > 0:
                        feedback_used = True
                        memory_total += feedback_weight
                        attack_w += feedback_weight if feedback_label == 1 else 0.0
                        memory_attack_rate = attack_w / memory_total if memory_total > 1e-9 else 0.5
                        import math
                        memory_confidence = min(1.0, math.log1p(max(memory_total, 0.0)) / math.log1p(200.0))
            if memory_total >= float(self.memory_min_count):
                bias = (memory_attack_rate - 0.5) * 2.0
                raw_delta = float(self.memory_weight) * memory_confidence * bias
                memory_delta = max(min(raw_delta, self.memory_max_abs_delta), -self.memory_max_abs_delta)
                margin += memory_delta
            if abs(margin) >= float(self.memory_learn_min_abs_margin):
                self.memory.observe(struct_key, 1 if margin > 0.0 else 0, weight=min(2.0, max(0.2, abs(margin) / 3.0)))

        return ScoreResponse(
            verdict="攻击" if margin > 0.0 else "正常",
            score=score,
            margin=margin,
            threshold=self.pipe.threshold,
            normalized_http=normalized_http,
            model_kind=self.pipe.model_kind,
            device=str(self.pipe.device),
            struct_key=struct_key,
            memory_delta=memory_delta,
            memory_total=memory_total,
            memory_attack_rate=memory_attack_rate,
            memory_confidence=memory_confidence,
            feedback_used=feedback_used,
            feedback_label=feedback_label,
            feedback_weight=feedback_weight,
        )

from __future__ import annotations

import math
from pathlib import Path
from typing import Sequence

import numpy as np
import torch
import torch.nn as nn

from .config import ModelConfig
from .model import CharGRUClassifier
from .runtime import CharVocab, pick_device


class SemanticHTTPPipe:
    expects_raw_http = True
    model_kind = "semantic_step6_pt"

    def __init__(self, config: ModelConfig):
        self.ckpt_path = str(Path(config.path).expanduser().resolve())
        self.threshold = float(config.threshold)
        self.device_name = str(config.device)

        ckpt = torch.load(self.ckpt_path, map_location="cpu")
        vocab = CharVocab.from_json(dict(ckpt["vocab"]))
        cfg = dict(ckpt.get("config", {}))
        model = CharGRUClassifier(
            vocab_size=len(vocab.itos),
            embed_dim=int(cfg.get("embed_dim", 64)),
            hidden_dim=int(cfg.get("hidden_dim", 128)),
            dropout=float(cfg.get("dropout", 0.2)),
            pad_id=vocab.pad_id,
        )
        model.load_state_dict(ckpt["model_state"], strict=False)

        self.vocab = vocab
        base_max_len = int(cfg.get("max_len", 2048))
        self.max_len = int(config.max_len_override or base_max_len)

        if config.cpu_threads > 0:
            torch.set_num_threads(config.cpu_threads)
        if config.cpu_interop_threads > 0:
            try:
                torch.set_num_interop_threads(config.cpu_interop_threads)
            except RuntimeError:
                pass

        self.device = pick_device(self.device_name)
        if self.device.type == "cpu" and config.cpu_quantize:
            model = torch.quantization.quantize_dynamic(model, {nn.Linear, nn.GRU}, dtype=torch.qint8)
        self.model = model.to(self.device).eval()

    def _score_one(self, text: str) -> float:
        text = str(text or "")
        ids = self.vocab.encode(text, max_len=self.max_len)
        x = torch.tensor([ids], dtype=torch.long, device=self.device)
        length = torch.tensor([min(len(text), self.max_len)], dtype=torch.long, device=self.device)
        with torch.inference_mode():
            logits = self.model(x, length)
            return float(torch.sigmoid(logits)[0].item())

    def _scores(self, texts: Sequence[str]) -> np.ndarray:
        return np.asarray([self._score_one(t) for t in texts], dtype=np.float64)

    def decision_function(self, texts: Sequence[str]) -> np.ndarray:
        scores = self._scores(texts)
        eps = 1e-6
        s = np.clip(scores, eps, 1.0 - eps)
        thr = float(np.clip(self.threshold, eps, 1.0 - eps))
        logit = np.log(s / (1.0 - s))
        thr_logit = np.log(thr / (1.0 - thr))
        return logit - thr_logit

    def predict(self, texts: Sequence[str]) -> np.ndarray:
        return (self.decision_function(texts) > 0.0).astype(np.int64)

    def score(self, text: str) -> tuple[float, float]:
        prob = self._score_one(text)
        margin = self._margin_from_score(prob)
        return prob, margin

    def _margin_from_score(self, score: float) -> float:
        eps = 1e-6
        s = min(max(score, eps), 1.0 - eps)
        thr = min(max(self.threshold, eps), 1.0 - eps)
        return math.log(s / (1.0 - s)) - math.log(thr / (1.0 - thr))

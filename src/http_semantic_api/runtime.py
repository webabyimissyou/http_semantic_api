from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List

import torch
from torch import nn


@dataclass
class CharVocab:
    stoi: Dict[str, int]
    itos: List[str]
    pad_id: int = 0
    unk_id: int = 1

    def encode(self, text: str, max_len: int) -> List[int]:
        ids = [self.stoi.get(ch, self.unk_id) for ch in str(text or "")[:max_len]]
        if len(ids) < max_len:
            ids += [self.pad_id] * (max_len - len(ids))
        return ids

    @classmethod
    def from_json(cls, payload: Dict[str, object]) -> "CharVocab":
        itos = [str(x) for x in payload.get("itos", [])]
        stoi = {ch: i for i, ch in enumerate(itos)}
        return cls(stoi=stoi, itos=itos)


class CharGRUClassifier(nn.Module):
    def __init__(
        self,
        vocab_size: int,
        embed_dim: int = 64,
        hidden_dim: int = 128,
        num_layers: int = 1,
        dropout: float = 0.2,
        pad_id: int = 0,
    ) -> None:
        super().__init__()
        self.embedding = nn.Embedding(vocab_size, embed_dim, padding_idx=pad_id)
        self.encoder = nn.GRU(
            input_size=embed_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            bidirectional=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.dropout = nn.Dropout(dropout)
        self.head = nn.Sequential(
            nn.Linear(hidden_dim * 6, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, 1),
        )

    def _encode_features(self, input_ids: torch.Tensor, lengths: torch.Tensor) -> torch.Tensor:
        del lengths
        x = self.embedding(input_ids)
        out, h = self.encoder(x)
        mask = (input_ids != 0).unsqueeze(-1)
        out_masked = out.masked_fill(~mask, 0.0)
        denom = mask.sum(dim=1).clamp_min(1)
        mean_pool = out_masked.sum(dim=1) / denom
        max_pool = out.masked_fill(~mask, -1e9).max(dim=1).values
        max_pool = torch.where(torch.isfinite(max_pool), max_pool, torch.zeros_like(max_pool))
        h_last_f = h[-2]
        h_last_b = h[-1]
        return self.dropout(torch.cat([mean_pool, max_pool, h_last_f, h_last_b], dim=1))

    def forward(self, input_ids: torch.Tensor, lengths: torch.Tensor) -> torch.Tensor:
        feat = self._encode_features(input_ids, lengths)
        return self.head(feat).squeeze(1)


def pick_device(device: str = "auto") -> torch.device:
    if device == "cpu":
        return torch.device("cpu")
    if device == "cuda":
        return torch.device("cuda")
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")

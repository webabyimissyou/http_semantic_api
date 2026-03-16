from __future__ import annotations

import torch
from torch import nn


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
        self.loc_head = nn.Sequential(
            nn.Linear(hidden_dim * 6, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, 4),
        )
        self.sem_head = nn.Sequential(
            nn.Linear(hidden_dim * 6, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, 6),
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
        feat = torch.cat([mean_pool, max_pool, h_last_f, h_last_b], dim=1)
        return self.dropout(feat)

    def forward(self, input_ids: torch.Tensor, lengths: torch.Tensor, return_aux: bool = False):
        feat = self._encode_features(input_ids, lengths)
        logits = self.head(feat).squeeze(1)
        if not return_aux:
            return logits
        loc_logits = self.loc_head(feat)
        sem_logits = self.sem_head(feat)
        return logits, {"payload_loc_logits": loc_logits, "payload_sem_logits": sem_logits, "features": feat}

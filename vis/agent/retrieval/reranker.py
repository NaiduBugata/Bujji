from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, List

from sentence_transformers import CrossEncoder


class CrossEncoderReranker:
    def __init__(
        self,
        model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
        cache_root: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.cache_root = Path(cache_root) if cache_root else None
        self._model: CrossEncoder | None = None

    def _ensure_model(self) -> CrossEncoder:
        if self._model is None:
            start = time.perf_counter()
            if self.cache_root is not None:
                os.environ["HF_HOME"] = str(self.cache_root)
                os.environ["HUGGINGFACE_HUB_CACHE"] = str(self.cache_root / "hub")
                os.environ["TRANSFORMERS_CACHE"] = str(self.cache_root / "transformers")
            self._model = CrossEncoder(self.model_name)
            elapsed = time.perf_counter() - start
            print(f"[FAISS][TIMING] Reranker model load: {elapsed:.3f}s")
        return self._model

    def rerank(self, query: str, candidates: List[Dict[str, Any]], top_k: int = 5) -> List[Dict[str, Any]]:
        if not candidates:
            return []

        print("[FAISS] Reranking results")
        model = self._ensure_model()
        pairs = [(query, item.get("text", "")) for item in candidates]
        predict_start = time.perf_counter()
        scores = model.predict(pairs, show_progress_bar=False)
        predict_elapsed = time.perf_counter() - predict_start
        print(f"[FAISS][TIMING] Rerank predict ({len(pairs)} pairs): {predict_elapsed:.4f}s")

        sort_start = time.perf_counter()
        ranked: List[Dict[str, Any]] = []
        for item, score in zip(candidates, scores):
            updated = dict(item)
            updated["rerank_score"] = float(score)
            ranked.append(updated)

        ranked.sort(
            key=lambda item: (item.get("rerank_score", 0.0), item.get("score", 0.0)),
            reverse=True,
        )
        sort_elapsed = time.perf_counter() - sort_start
        print(f"[FAISS][TIMING] Rerank sort: {sort_elapsed:.4f}s")
        return ranked[:top_k]
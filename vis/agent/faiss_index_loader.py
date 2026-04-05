"""Compatibility wrapper for the TXT-based FAISS engine.

The assistant already imports FaissIndexLoader from this module. This wrapper
preserves that surface while delegating all real work to retrieval.faiss_engine.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from retrieval.faiss_engine import VignanFaissEngine


class FaissIndexLoader:
    def __init__(
        self,
        data_path: Optional[str] = None,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        default_top_k: int = 5,
    ) -> None:
        self.data_path = data_path
        self.model_name = model_name
        self.default_top_k = default_top_k
        self.engine = VignanFaissEngine(
            embedding_model_name=model_name,
            default_top_k=default_top_k,
        )
        self.embedder = None
        self.store = None
        self._loaded = False

    def load(self) -> None:
        self.engine.load()
        self.store = SimpleNamespace(index=self.engine.index)
        self._loaded = True

    def build_index(self, force: bool = False) -> None:
        self.engine.build_index(force=force)
        self.store = SimpleNamespace(index=self.engine.index)
        self._loaded = True

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        if not self._loaded:
            self.load()
        return self.engine.search(query, top_k=top_k)

    def preload_embedding_model(self) -> None:
        """Preload sentence-transformer once at startup to avoid first-query delay."""
        print("[FAISS] Preloading embedding model...")
        self.embedder = self.engine._ensure_embedding_model()
        print("[FAISS] Model ready")
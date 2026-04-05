from __future__ import annotations

import hashlib
import os
import re
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from retrieval.chunker import build_chunks


BASE_DIR = Path(__file__).resolve().parents[1]
PROCESSED_TXT_PATH = BASE_DIR / "knowledge" / "processed" / "knowledge_base.txt"
INDEX_PATH = BASE_DIR / "index" / "vignan_faiss.index"
SIGNATURE_PATH = BASE_DIR / "index" / "vignan_faiss.signature.txt"
EMBEDDINGS_ROOT = BASE_DIR / "embeddings" / "embedding_model"

EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
RERANK_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"
MIN_WORDS = 200
MAX_WORDS = 400
MIN_SENTENCES = 2
MAX_SENTENCES = 10
QUERY_CACHE_SIZE = 256


def _clean_paragraph(text: str) -> str:
    cleaned = (text or "").replace("\xa0", " ").replace("\u200b", " ")
    cleaned = re.sub(r"[\u2022\u25AA\u25CF\u25E6]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _is_heading_like(text: str) -> bool:
    if not text or len(text) > 120:
        return False
    if text.endswith(":"):
        return True
    if not re.search(r"[.!?]", text) and len(text.split()) <= 8:
        return True
    return bool(re.fullmatch(r"[A-Z0-9 ()/&',.:-]+", text))


class VignanFaissEngine:
    def __init__(
        self,
        *,
        processed_txt_path: Path | None = None,
        index_path: Path | None = None,
        signature_path: Path | None = None,
        embedding_model_name: str = EMBEDDING_MODEL_NAME,
        rerank_model_name: str = RERANK_MODEL_NAME,
        default_top_k: int = 5,
    ) -> None:
        self.processed_txt_path = processed_txt_path or PROCESSED_TXT_PATH
        self.index_path = index_path or INDEX_PATH
        self.signature_path = signature_path or SIGNATURE_PATH
        self.embedding_model_name = embedding_model_name
        self.rerank_model_name = rerank_model_name
        self.default_top_k = default_top_k

        self.index: Optional[faiss.Index] = None
        self.chunks: List[str] = []
        self._embedding_model: Optional[SentenceTransformer] = None
        self._query_cache: OrderedDict[tuple[str, int], List[Dict[str, Any]]] = OrderedDict()
        self._loaded = False

    def _ensure_paths(self) -> None:
        self.processed_txt_path.parent.mkdir(parents=True, exist_ok=True)
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        EMBEDDINGS_ROOT.mkdir(parents=True, exist_ok=True)

    def _ensure_knowledge_txt(self) -> None:
        self._ensure_paths()
        if self.processed_txt_path.exists():
            return
        raise FileNotFoundError(
            f"Knowledge text file not found: {self.processed_txt_path}. "
            "Run build_kb.py once before starting the assistant."
        )

    def ensure_knowledge_base(self, force: bool = False) -> Path:
        # Runtime rule: ONLY read prebuilt knowledge_base.txt.
        # No DOCX parsing or merging is performed here.
        self._ensure_knowledge_txt()

        return self.processed_txt_path

    def _load_paragraphs_from_txt(self) -> List[str]:
        self.ensure_knowledge_base()
        text = self.processed_txt_path.read_text(encoding="utf-8")
        print(f"[KB LOADED FROM] {self.processed_txt_path}")
        print(f"[KB LENGTH] {len(text)}")
        return [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]

    def _build_chunk_map(self) -> List[str]:
        paragraphs = self._load_paragraphs_from_txt()
        return build_chunks(
            paragraphs,
            min_words=MIN_WORDS,
            max_words=MAX_WORDS,
            min_sentences=MIN_SENTENCES,
            max_sentences=MAX_SENTENCES,
        )

    def _signature(self) -> str:
        payload = self.processed_txt_path.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        return "\n".join(
            [
                digest,
                self.embedding_model_name,
                self.rerank_model_name,
                str(MIN_WORDS),
                str(MAX_WORDS),
                str(MIN_SENTENCES),
                str(MAX_SENTENCES),
            ]
        )

    def _index_is_fresh(self) -> bool:
        if not self.index_path.exists() or not self.signature_path.exists():
            return False
        return self.signature_path.read_text(encoding="utf-8").strip() == self._signature().strip()

    def _ensure_embedding_model(self) -> SentenceTransformer:
        if self._embedding_model is None:
            print("[FAISS] Loading embeddings")
            start = time.perf_counter()
            os.environ.setdefault("HF_HOME", str(EMBEDDINGS_ROOT.parent))
            self._embedding_model = SentenceTransformer(
                self.embedding_model_name,
                cache_folder=str(EMBEDDINGS_ROOT),
            )
            elapsed = time.perf_counter() - start
            print(f"[FAISS][TIMING] Embedding model load: {elapsed:.3f}s")
        return self._embedding_model

    def build_index(self, force: bool = False) -> None:
        self.ensure_knowledge_base(force=force)
        self.chunks = self._build_chunk_map()
        if not self.chunks:
            raise RuntimeError("No knowledge chunks were produced from knowledge_base.txt")

        model = self._ensure_embedding_model()
        embeddings = model.encode(
            self.chunks,
            batch_size=32,
            show_progress_bar=True,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        vectors = embeddings.astype("float32")
        faiss.normalize_L2(vectors)

        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        faiss.write_index(index, str(self.index_path))
        self.signature_path.write_text(self._signature(), encoding="utf-8")

        self.index = index
        self._loaded = True
        self._query_cache.clear()
        print("[FAISS] Index loaded")

    def load(self) -> None:
        self.ensure_knowledge_base()
        self.chunks = self._build_chunk_map()
        if not self._index_is_fresh():
            self.build_index(force=True)
            return

        start = time.perf_counter()
        self.index = faiss.read_index(str(self.index_path))
        self._loaded = True
        elapsed = time.perf_counter() - start
        print(f"[FAISS][TIMING] Index read: {elapsed:.3f}s ({len(self.chunks)} chunks)")
        print("[FAISS] Index loaded")

    def _ensure_loaded(self) -> None:
        if not self._loaded or self.index is None:
            self.load()

    @staticmethod
    def _chunk_title(chunk: str, chunk_id: int) -> str:
        first_sentence = re.split(r"(?<=[.!?])\s+", chunk, maxsplit=1)[0].strip()
        if len(first_sentence) > 100:
            first_sentence = first_sentence[:97].rstrip() + "..."
        return first_sentence or f"Knowledge Chunk {chunk_id + 1}"

    def search(self, query: str, top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        self._ensure_loaded()
        if self.index is None:
            return []

        total_start = time.perf_counter()
        requested_top_k = max(1, top_k or self.default_top_k)
        cache_key = (query.strip().lower(), requested_top_k)
        if cache_key in self._query_cache:
            self._query_cache.move_to_end(cache_key)
            elapsed = time.perf_counter() - total_start
            print(f"[FAISS][TIMING] Cache hit: {elapsed:.4f}s")
            return list(self._query_cache[cache_key])

        print(f"[FAISS] Searching top {requested_top_k}")
        model = self._ensure_embedding_model()
        emb_start = time.perf_counter()
        query_vector = model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=True,
        ).astype("float32")
        faiss.normalize_L2(query_vector)
        emb_elapsed = time.perf_counter() - emb_start
        print(f"[FAISS][TIMING] Query embedding: {emb_elapsed:.4f}s")

        search_k = min(max(requested_top_k, 5), len(self.chunks))
        search_start = time.perf_counter()
        scores, indices = self.index.search(query_vector, search_k)
        search_elapsed = time.perf_counter() - search_start
        print(f"[FAISS][TIMING] Vector search (k={search_k}): {search_elapsed:.4f}s")

        collect_start = time.perf_counter()
        candidates: List[Dict[str, Any]] = []
        for rank, (score, chunk_id) in enumerate(zip(scores[0], indices[0]), start=1):
            if chunk_id < 0 or chunk_id >= len(self.chunks):
                continue
            chunk_text = self.chunks[chunk_id]
            candidates.append(
                {
                    "chunk_id": int(chunk_id),
                    "title": self._chunk_title(chunk_text, chunk_id),
                    "text": chunk_text,
                    "content": chunk_text,
                    "definition": chunk_text,
                    "explanation": chunk_text,
                    "score": float(score),
                    "rank": rank,
                    "source": str(self.processed_txt_path),
                }
            )
        collect_elapsed = time.perf_counter() - collect_start
        print(f"[FAISS][TIMING] Candidate build ({len(candidates)}): {collect_elapsed:.4f}s")

        # Return FAISS similarity-ranked results directly (no cross-encoder rerank).
        ranked = candidates[:requested_top_k]
        print(f"[FAISS][TIMING] Final top_k select: {len(ranked)}")

        self._query_cache[cache_key] = list(ranked)
        if len(self._query_cache) > QUERY_CACHE_SIZE:
            self._query_cache.popitem(last=False)

        total_elapsed = time.perf_counter() - total_start
        print(f"[FAISS][TIMING] Search total: {total_elapsed:.4f}s")
        return ranked

    def retrieve_answer(self, query: str, top_k: Optional[int] = None) -> str:
        results = self.search(query, top_k=top_k or self.default_top_k)
        if not results:
            return ""
        return str(results[0].get("text") or "").strip()


_ENGINE: Optional[VignanFaissEngine] = None


def get_engine() -> VignanFaissEngine:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = VignanFaissEngine()
    return _ENGINE


def retrieve_answer(query: str) -> str:
    return get_engine().retrieve_answer(query)
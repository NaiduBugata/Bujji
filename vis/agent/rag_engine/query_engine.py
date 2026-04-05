"""High-level orchestration for ingestion, retrieval, and answer generation."""

from typing import List, Dict, Any

import numpy as np

from .json_loader import load_json_file
from .knowledge_parser import parse_topics, KnowledgeChunk
from .embeddings import EmbeddingModel
from .faiss_store import FaissStore
from .retriever import Retriever
from .answer_generator import generate_answer

try:
    from intent_detector import detect_intent
    from knowledge_loader import KnowledgeLoader
    from structured_numeric import is_numeric_query, lookup_structured_amount
    from config import STRUCTURED_NUMERIC_XLSX
except Exception:
    detect_intent = None  # type: ignore
    KnowledgeLoader = None  # type: ignore
    is_numeric_query = None  # type: ignore
    lookup_structured_amount = None  # type: ignore
    STRUCTURED_NUMERIC_XLSX = ""  # type: ignore


class QueryEngine:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2", top_k: int = 3) -> None:
        self.embedder = EmbeddingModel(model_name)
        self.store = FaissStore(dimension=self.embedder.dimension)
        self.retriever = Retriever(self.embedder, self.store)
        self.top_k = top_k

    def ingest_json(self, json_path: str) -> List[KnowledgeChunk]:
        data = load_json_file(json_path)
        chunks = parse_topics(data)
        return chunks

    def index_chunks(self, chunks: List[KnowledgeChunk]) -> None:
        texts = [chunk.to_text() for chunk in chunks]
        embeddings = self.embedder.encode_texts(texts)
        metadata: List[Dict[str, Any]] = []
        for chunk, text in zip(chunks, texts):
            metadata.append(
                {
                    "subject": chunk.subject,
                    "category": chunk.category,
                    "doc_id": chunk.doc_id,
                    "title": chunk.title,
                    "definition": chunk.definition,
                    "explanation": chunk.explanation,
                    "examples": chunk.examples,
                    "text": text,
                }
            )
        self.store.add(embeddings.astype(np.float32), metadata)

    def ask(self, question: str) -> str:
        q = (question or "").strip()
        if not q:
            return ""

        # Intent must be resolved BEFORE FAISS retrieval to avoid
        # pulling unrelated chunks (e.g., course-fee chunks for hostel queries).
        intent = "general"
        if callable(detect_intent):
            try:
                intent = detect_intent(q)
            except Exception:
                intent = "general"

        skip_faiss = intent in {"fees", "hostel", "transport", "placements", "scholarships"}
        if skip_faiss:
            static = None
            if KnowledgeLoader is not None:
                try:
                    static = KnowledgeLoader().get_static(intent)
                except Exception:
                    static = None

            # For financial intents, generate answer from structured dataset (and optionally append static).
            if intent in {"fees", "hostel", "transport"}:
                base = generate_answer(q, [], intent=intent)
                if base:
                    return (base + ("\n\n" + static if static else "")).strip()
                return static or "I could not find the exact information in the university database."

            # Non-financial intents (placements/scholarships): keep static shortcut if present.
            if static:
                return static
            return "I could not find the exact information in the university database."

        results = self.retriever.retrieve(q, top_k=self.top_k)
        only_meta = [meta for _, meta in results]
        answer = generate_answer(q, only_meta, intent=intent)
        return answer

    def save(self, index_path: str, metadata_path: str) -> None:
        self.store.save(index_path, metadata_path)

    def load(self, index_path: str, metadata_path: str) -> None:
        self.store.load(index_path, metadata_path)

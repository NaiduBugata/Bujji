"""TXT-based retrieval engine for the Vignan counselling assistant.

The runtime contract is preserved for the existing conversation manager:
retrieve() still returns faiss_results, static_content, and intent fields.
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Set

from faiss_index_loader import FaissIndexLoader
from knowledge_loader import KnowledgeLoader


_INTENT_TOPIC_MAP: Dict[str, str] = {
    "fees": "fees",
    "hostel": "hostel",
    "transport": "transport",
    "labs": "labs",
    "placements": "placements",
    "scholarships": "scholarships",
    "admission": "admission",
    "courses": "courses",
    "documents": "documents",
    "campus": "campus",
    "prospectus": "prospectus",
    "contact": "contact",
    "research": "research",
    "international": "international",
}

_STOPWORDS: Set[str] = {
    "the", "is", "are", "a", "an", "of", "for", "to", "in", "on", "at", "and",
    "or", "what", "how", "can", "you", "me", "about", "tell", "please", "details",
    "vignan", "university",
}

_INTENT_REQUIRED_TERMS: Dict[str, Set[str]] = {
    "fees": {"fee", "fees", "tuition", "cost", "amount", "rs", "rupee"},
    "hostel": {"hostel", "accommodation", "mess", "room", "boys", "girls"},
    "transport": {"transport", "bus", "route", "pickup", "drop", "boarding"},
    "placements": {"placement", "placements", "recruiter", "package", "lpa", "job"},
    "scholarships": {"scholarship", "waiver", "merit", "rank", "financial"},
    "admission": {"admission", "apply", "eligibility", "exam", "documents", "process"},
    "courses": {"course", "courses", "branch", "program", "btech", "cse", "ece"},
    "documents": {"documents", "certificate", "marksheet", "tc", "id", "proof"},
}

_INTENT_BLOCK_TERMS: Dict[str, Set[str]] = {
    "fees": {"upsc", "civil services", "ias syllabus"},
    "courses": {"upsc", "civil services"},
    "hostel": {"upsc", "civil services"},
}

_COURSE_TERMS: Set[str] = {
    "cse", "ece", "eee", "it", "aiml",
    "mechanical", "civil", "mba", "mca", "bca", "biotech", "chemical",
}


class RetrievalEngine:
    def __init__(self, faiss_loader: FaissIndexLoader, knowledge_loader: KnowledgeLoader) -> None:
        self.faiss = faiss_loader
        self.knowledge = knowledge_loader

    def retrieve(self, query: str, intent: str, top_k: int = 5) -> Dict[str, Any]:
        total_start = time.perf_counter()
        effective_intent = (intent or "general").lower().strip() or "general"

        faiss_results: List[Dict[str, Any]] = []
        try:
            faiss_start = time.perf_counter()
            faiss_results = self.faiss.search(query, top_k=top_k)
            faiss_elapsed = time.perf_counter() - faiss_start
            print(f"[RetrievalEngine][TIMING] FAISS stage: {faiss_elapsed:.4f}s")
        except Exception as exc:
            print(f"[RetrievalEngine] FAISS search error: {exc}")

        filter_start = time.perf_counter()
        faiss_results = self._filter_retrieval(faiss_results, query, effective_intent)
        filter_elapsed = time.perf_counter() - filter_start
        print(f"[RetrievalEngine][TIMING] Filter stage: {filter_elapsed:.4f}s")

        static_start = time.perf_counter()
        topic = _INTENT_TOPIC_MAP.get(effective_intent)
        static_topic_content = self.knowledge.get_static(topic) if topic else None
        static_backup_content = self.knowledge.get_static_backup(topic) if topic else None
        static_kb_result = static_topic_content or static_backup_content

        if not faiss_results and not static_kb_result:
            probe = query.split()[0] if query else ""
            keyword_hits = self.knowledge.search_by_keyword(probe)
            if keyword_hits:
                static_kb_result = "\n".join(item["content"] for item in keyword_hits)
        static_elapsed = time.perf_counter() - static_start
        print(f"[RetrievalEngine][TIMING] Static fallback stage: {static_elapsed:.4f}s")

        total_elapsed = time.perf_counter() - total_start
        print(f"[RetrievalEngine][TIMING] Total retrieve: {total_elapsed:.4f}s")

        return {
            "faiss_results": faiss_results,
            "static_content": static_kb_result,
            "static_kb_result": static_kb_result,
            "intent": effective_intent,
            "is_numeric_query": False,
            "structured_numeric": None,
            "priority_answer": None,
        }

    def _filter_retrieval(self, results: List[Dict[str, Any]], query: str, intent: str) -> List[Dict[str, Any]]:
        if not results:
            return results

        filtered: List[Dict[str, Any]] = []
        for result in results:
            if self._is_relevant_result(result, query, intent):
                filtered.append(result)
        return filtered

    def _is_relevant_result(self, result: Dict[str, Any], query: str, intent: str) -> bool:
        text = self._result_text(result)
        if not text:
            return False

        lower_text = text.lower()
        lower_query = (query or "").lower()

        block_terms = _INTENT_BLOCK_TERMS.get(intent, set())
        if any(term in lower_text for term in block_terms):
            return False

        required_terms = _INTENT_REQUIRED_TERMS.get(intent, set())
        has_required = any(term in lower_text for term in required_terms)

        query_terms = self._query_terms(lower_query)
        overlap = sum(1 for term in query_terms if term in lower_text)

        course_terms = {term for term in query_terms if term in _COURSE_TERMS}
        if course_terms and not any(term in lower_text for term in course_terms):
            return False

        if intent in {"fees", "hostel", "transport", "placements", "scholarships"}:
            return has_required and overlap >= 1

        if required_terms:
            return has_required or overlap >= 2

        return overlap >= 1

    @staticmethod
    def _query_terms(query: str) -> Set[str]:
        tokens = set(re.findall(r"[a-z0-9]+", query))
        return {token for token in tokens if len(token) > 2 and token not in _STOPWORDS}

    @staticmethod
    def _result_text(result: Dict[str, Any]) -> str:
        chunks = []
        for key in ("explanation", "definition", "text", "title", "content"):
            value = result.get(key)
            if isinstance(value, str) and value.strip():
                chunks.append(value.strip())
        return "\n".join(chunks)
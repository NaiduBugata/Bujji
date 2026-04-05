"""High-priority QA source backed by an Excel workbook.

This loader is intentionally conservative: it only returns a match when
similarity is strong, so unrelated prompts continue through normal retrieval.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional, Set

try:
    from openpyxl import load_workbook
except Exception:  # pragma: no cover
    load_workbook = None  # type: ignore


_STOPWORDS: Set[str] = {
    "the", "is", "are", "a", "an", "of", "for", "to", "in", "on", "at", "and", "or",
    "what", "how", "can", "you", "me", "about", "tell", "please", "details", "kindly",
    "university", "vignan", "with", "from", "this", "that", "there", "have", "has",
    "entha", "untunda", "untara", "cheppandi", "inka", "please",
}

_CANONICAL_TOKEN_MAP: Dict[str, str] = {
    "ranking": "rank",
    "rankings": "rank",
    "accreditations": "accreditation",
    "admission": "apply",
    "admissions": "apply",
    "application": "apply",
    "applications": "apply",
    "counselling": "counseling",
}

_QUESTION_CUES: Set[str] = {
    "what", "how", "which", "when", "where", "who", "why", "can", "is", "are", "do", "does",
    "tell", "explain", "about", "rank", "ranking", "fee", "fees", "scholarship", "admission",
    "ఎంత", "ఏంటి", "ఏమి", "ఎలా", "ఎక్కడ", "ఎప్పుడు", "ఎవరు", "గురించి", "చెప్పు", "చెప్పండి",
    "entha", "ela", "eppudu", "ekkada", "gurinchi", "cheppu", "cheppandi", "kitna", "kaise", "kya",
}

_INTERNAL_TEMPLATE_PATTERNS = (
    re.compile(r"^[a-z0-9\u0c00-\u0c7f\u0900-\u097f\s]+\bcourse\s+details\s+vignan\s+university$"),
    re.compile(r"^[a-z0-9\u0c00-\u0c7f\u0900-\u097f\s]+\bprogram\s+details\s+vignan\s+university$"),
    re.compile(r"^[a-z0-9\u0c00-\u0c7f\u0900-\u097f\s]+\bbranch\s+details\s+vignan\s+university$"),
)


@dataclass(frozen=True)
class _QAEntry:
    question: str
    question_norm: str
    question_tokens: frozenset[str]
    answer: str
    sheet: str


class PriorityQASource:
    """Loads Q&A rows from Excel and returns best-matching answer."""

    def __init__(self, xlsx_path: str, min_score: float = 0.50) -> None:
        self._xlsx_path = Path(xlsx_path)
        self._min_score = min_score
        self._lock = threading.Lock()
        self._cache_mtime_ns: Optional[int] = None
        self._entries: List[_QAEntry] = []

    def lookup(self, query: str) -> Optional[Dict[str, object]]:
        """Return best QA hit for query, or None if confidence is low."""
        if load_workbook is None:
            return None

        normalized_query = self._normalize(query)
        if not normalized_query:
            return None

        if self._is_internal_template_query(normalized_query):
            return None

        # Avoid accidental matches for tiny replies like "yes", "ok", names, etc.
        if len(normalized_query.split()) < 3:
            return None

        self._ensure_loaded()
        if not self._entries:
            return None

        query_tokens = self._tokens(normalized_query)
        if len(query_tokens) < 2:
            return None

        if not self._looks_like_question(query, normalized_query, query_tokens):
            return None

        best_entry: Optional[_QAEntry] = None
        best_score = 0.0

        for entry in self._entries:
            score = self._score(normalized_query, query_tokens, entry)
            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry is None or best_score < self._min_score:
            return None

        return {
            "question": best_entry.question,
            "answer": best_entry.answer,
            "score": round(best_score, 4),
            "source": str(self._xlsx_path),
            "sheet": best_entry.sheet,
        }

    @staticmethod
    def _is_internal_template_query(normalized_query: str) -> bool:
        return any(pattern.match(normalized_query) for pattern in _INTERNAL_TEMPLATE_PATTERNS)

    @staticmethod
    def _looks_like_question(raw_query: str, normalized_query: str, query_tokens: Set[str]) -> bool:
        if "?" in (raw_query or ""):
            return True
        if any(token in _QUESTION_CUES for token in query_tokens):
            return True
        return any(cue in normalized_query for cue in ("గురించి", "చెప్పు", "చెప్పండి", "how much", "is there", "can i", "what is", "which", "tell me"))

    def _ensure_loaded(self) -> None:
        if load_workbook is None:
            return

        if not self._xlsx_path.exists():
            self._entries = []
            self._cache_mtime_ns = None
            return

        try:
            mtime_ns = self._xlsx_path.stat().st_mtime_ns
        except Exception:
            return

        if self._cache_mtime_ns == mtime_ns and self._entries:
            return

        with self._lock:
            if self._cache_mtime_ns == mtime_ns and self._entries:
                return
            self._entries = self._load_entries()
            self._cache_mtime_ns = mtime_ns

    def _load_entries(self) -> List[_QAEntry]:
        if load_workbook is None:
            return []

        try:
            wb = load_workbook(self._xlsx_path, read_only=True, data_only=True)
        except Exception:
            return []

        entries: List[_QAEntry] = []

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            for row in ws.iter_rows(values_only=True):
                values = [str(v).strip() for v in row if v is not None and str(v).strip()]
                if len(values) < 2:
                    continue

                question = self._strip_numbering(values[-2])
                answer = values[-1].strip()
                if not question or not answer:
                    continue

                question_norm = self._normalize(question)
                if len(question_norm) < 8:
                    continue

                if question_norm == self._normalize(answer):
                    continue

                question_tokens = frozenset(self._tokens(question_norm))
                if len(question_tokens) < 2:
                    continue

                entries.append(
                    _QAEntry(
                        question=question,
                        question_norm=question_norm,
                        question_tokens=question_tokens,
                        answer=answer,
                        sheet=sheet_name,
                    )
                )

        return entries

    @staticmethod
    def _strip_numbering(text: str) -> str:
        return re.sub(r"^\s*\d+\s*[\).:-]?\s*", "", text or "").strip()

    @staticmethod
    def _normalize(text: str) -> str:
        lowered = (text or "").lower().strip()
        lowered = re.sub(r"[\u2018\u2019\u201c\u201d]", "", lowered)
        lowered = re.sub(r"[^a-z0-9\u0c00-\u0c7f\u0900-\u097f\s]", " ", lowered)
        return re.sub(r"\s+", " ", lowered).strip()

    @staticmethod
    def _tokens(text: str) -> Set[str]:
        tokens = set(re.findall(r"[a-z0-9\u0c00-\u0c7f\u0900-\u097f]+", text or ""))
        normalized: Set[str] = set()
        for token in tokens:
            if len(token) <= 1 or token in _STOPWORDS:
                continue
            canonical = _CANONICAL_TOKEN_MAP.get(token, token)
            normalized.add(canonical)
        return normalized

    def _score(self, query_norm: str, query_tokens: Set[str], entry: _QAEntry) -> float:
        seq = SequenceMatcher(None, query_norm, entry.question_norm).ratio()

        inter = len(query_tokens & set(entry.question_tokens))
        if inter == 0 and query_norm not in entry.question_norm and entry.question_norm not in query_norm:
            return 0.0

        overlap_query = inter / max(1, len(query_tokens))
        overlap_entry = inter / max(1, len(entry.question_tokens))
        contains = 1.0 if (query_norm in entry.question_norm or entry.question_norm in query_norm) else 0.0

        if contains == 0.0 and overlap_query < 0.25 and overlap_entry < 0.20 and seq < 0.58:
            return 0.0

        # Prefer semantic token overlap while still using sequence similarity.
        return max(contains * 0.96, (seq * 0.35) + (overlap_query * 0.40) + (overlap_entry * 0.25))

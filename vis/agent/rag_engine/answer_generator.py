"""Generate concise, user-friendly answers from retrieved knowledge."""

import re
from typing import Dict, Any, List, Set, Optional

try:
    from config import STRUCTURED_NUMERIC_XLSX
except Exception:
    STRUCTURED_NUMERIC_XLSX = ""

try:
    from structured_numeric import is_numeric_query, lookup_structured_amount
except Exception:
    def is_numeric_query(_: str) -> bool:  # type: ignore
        return False
    def lookup_structured_amount(_: str, __: str, ___: str) -> Optional[Dict[str, Any]]:  # type: ignore
        return None

try:
    from verified_financial_dataset import format_verified_answer
except Exception:
    format_verified_answer = None  # type: ignore


def format_context_snippet(metadata: Dict[str, Any]) -> str:
    parts: List[str] = []
    if title := metadata.get("title"):
        parts.append(f"Topic: {title}")
    if category := metadata.get("category"):
        parts.append(f"Category: {category}")
    if doc_id := metadata.get("doc_id"):
        parts.append(f"ID: {doc_id}")
    if definition := metadata.get("definition"):
        parts.append(f"Definition: {definition}")
    if explanation := metadata.get("explanation"):
        parts.append(f"Explanation: {explanation}")
    examples = metadata.get("examples") or []
    if examples:
        parts.append(f"Examples: {', '.join(examples)}")
    return "\n".join(parts)


STOPWORDS: Set[str] = {
    "what", "when", "where", "which", "tell", "about", "is", "are", "the",
    "a", "an", "in", "on", "for", "to", "of", "and", "with", "from", "me",
    "please", "details", "info", "information", "university", "vignan",
}

NOT_FOUND_MESSAGE = "I could not find the exact information in the university database."


def _strip_numeric_content(text: str) -> str:
    if not text:
        return text
    text = re.sub(r"₹\s*[0-9][0-9,]*(?:\.[0-9]+)?", "", text)
    text = re.sub(r"\b(rs\.?|rupees?)\s*[0-9][0-9,]*(?:\.[0-9]+)?\b", "", text, flags=re.I)
    text = re.sub(r"\b[0-9]+(?:\.[0-9]+)?\s*(lpa|lakhs?)\b", "", text, flags=re.I)
    text = re.sub(r"\b[0-9][0-9,]*(?:\.[0-9]+)?\b", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _structured_amount_sentence(structured: Dict[str, Any]) -> str:
    if callable(format_verified_answer) and structured.get("source") == "verified_structured_financial_dataset":
        try:
            rendered = format_verified_answer(structured, language_style="english")
            if rendered:
                return rendered
        except Exception:
            pass

    label = (structured.get("label") or "").strip()
    amounts = structured.get("amounts") or []
    if not amounts:
        return ""
    joined = ", ".join(str(a) for a in amounts)
    # Numeric safety: do not guess what each number represents.
    if label and label.lower() not in ("fee details", "fees", "fee"):
        return f"Verified amount(s) for {label} (official fee sheet): {joined}."
    return f"Verified amount(s) (official fee sheet): {joined}."


def _clean_text(text: str) -> str:
    text = (text or "").replace("\r", "\n").replace("\t", " ")
    text = re.sub(r"\u00a0", " ", text)
    text = re.sub(r"[ ]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# Short acronyms/abbreviations that should never be filtered (e.g. sc, st, ai)
_KEEP_SHORT: Set[str] = {
    "sc", "st", "ai", "it", "ml", "dl", "cs", "ee", "be", "bca", "bba", "mba",
    "phd", "ms", "pg", "ug",
}


def _question_keywords(question: str) -> Set[str]:
    tokens = re.findall(r"[a-zA-Z0-9]+", (question or "").lower())
    return {t for t in tokens if (len(t) > 2 or t in _KEEP_SHORT) and t not in STOPWORDS}


def _intent_prefers_numbers(question: str) -> bool:
    q = (question or "").lower()
    numeric_intents = [
        "fee", "fees", "scholarship", "fellowship", "stipend", "amount",
        "rank", "cgpa", "loan", "cost", "price", "salary",
    ]
    return any(word in q for word in numeric_intents)


def _extract_candidate_lines(text: str) -> List[str]:
    cleaned = _clean_text(text)
    if not cleaned:
        return []

    raw_lines: List[str] = []
    for block in re.split(r"\n+", cleaned):
        block = block.strip(" -*•")
        if not block:
            continue

        # Remove OCR-like serial prefixes such as "37HTRA ..."
        block = re.sub(r"^\d+\s*(?=[A-Za-z])", "", block)
        block = block.rstrip("*").strip()

        if len(block) > 220:
            sentences = re.split(r"(?<=[.!?])\s+", block)
            for sentence in sentences:
                sentence = sentence.strip(" -*•")
                if sentence:
                    raw_lines.append(sentence)
        else:
            raw_lines.append(block)

    seen = set()
    deduped: List[str] = []
    for line in raw_lines:
        norm = re.sub(r"\s+", " ", line).lower()
        if norm in seen:
            continue
        # Skip Q&A metadata lines injected during ingestion
        if any(norm.startswith(prefix) for prefix in _QA_META_PREFIXES):
            continue
        seen.add(norm)
        deduped.append(line)

    return deduped


def _sanitize_heading(text: str) -> str:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^\d+\s*(?=[A-Za-z])", "", cleaned)
    cleaned = cleaned.rstrip("*").strip()
    return cleaned


def _score_line(line: str, keywords: Set[str], prefer_numbers: bool) -> int:
    score = 0
    lower = line.lower()
    for kw in keywords:
        if kw in lower:
            score += 3

    if re.search(r"\d", line):
        score += 2 if prefer_numbers else 1

    if len(line) <= 140:
        score += 1

    return score


def _pick_context_window(candidates: List[str], keywords: Set[str]) -> List[str]:
    """Pick a small contiguous block around the first keyword match."""
    if not candidates or not keywords:
        return []

    for idx, line in enumerate(candidates):
        lower = line.lower()
        if any(kw in lower for kw in keywords):
            start = max(0, idx)
            end = min(len(candidates), idx + 4)
            return candidates[start:end]
    return []


# Prefixes that mark metadata inside Q&A-style documents — skip them
_QA_META_PREFIXES = ("question:", "telugu:", "common query:", "messy:", "messy query:")


# ---------------------------------------------------------------------------
# Year-specific helpers
# ---------------------------------------------------------------------------

_YEAR_TERMS: Dict[int, List[str]] = {
    1: ["1st year", "first year", "1st yr", "year 1", "1year"],
    2: ["2nd year", "second year", "2nd yr", "year 2"],
    3: ["3rd year", "third year", "3rd yr", "year 3"],
    4: ["4th year", "fourth year", "4th yr", "year 4"],
}


def _extract_year_number(query: str) -> Optional[int]:
    """Detect if a query references a specific academic year."""
    q = (query or "").lower()
    if re.search(r"\b(1st|first)\s*year\b", q):
        return 1
    if re.search(r"\b(2nd|second)\s*year\b", q):
        return 2
    if re.search(r"\b(3rd|third)\s*year\b", q):
        return 3
    if re.search(r"\b(4th|fourth)\s*year\b", q):
        return 4
    return None


def _filter_year_lines(candidates: List[str], year: int) -> List[str]:
    """Return only candidate lines that mention a specific academic year."""
    terms = _YEAR_TERMS.get(year, [])
    return [line for line in candidates if any(t in line.lower() for t in terms)]


# ---------------------------------------------------------------------------


def _extract_qa_answer(text: str) -> str:
    """If text contains an 'Answer:' section return only that part; else return full text."""
    match = re.search(r"(?i)\bAnswer:\s*(.+)", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text


def _build_compact_answer(question: str, primary: Dict[str, Any]) -> str:
    raw_text = (
        primary.get("explanation")
        or primary.get("definition")
        or primary.get("text")
        or ""
    )
    # Strip Q&A metadata prefix — use only the Answer: section if present
    source_text = _extract_qa_answer(raw_text)
    candidates = _extract_candidate_lines(source_text)

    if not candidates:
        return NOT_FOUND_MESSAGE

    keywords = _question_keywords(question)
    prefer_numbers = _intent_prefers_numbers(question)

    # Year-specific filtering: return ONLY lines matching the requested year
    year = _extract_year_number(question)
    if year:
        year_lines = _filter_year_lines(candidates, year)
        if year_lines:
            clean = [l.strip() for l in year_lines[:3] if l.strip()]
            if clean:
                return " ".join(clean)

    context_window = _pick_context_window(candidates, keywords)
    if context_window:
        top_lines = context_window
    else:
        ranked = sorted(
            candidates,
            key=lambda line: _score_line(line, keywords, prefer_numbers),
            reverse=True,
        )
        top_lines = ranked[:4]

    if not any(_score_line(line, keywords, prefer_numbers) > 0 for line in top_lines):
        return NOT_FOUND_MESSAGE

    # Join selected lines into natural prose — no section headers, no bullet points
    clean_lines = [line.strip() for line in top_lines if line.strip()]
    if not clean_lines:
        return NOT_FOUND_MESSAGE
    return " ".join(clean_lines)


def _metadata_relevance_score(question: str, metadata: Dict[str, Any]) -> int:
    keywords = _question_keywords(question)
    prefer_numbers = _intent_prefers_numbers(question)

    raw_explanation = str(metadata.get("explanation") or "")
    # For scoring use the Answer: section if present, so metadata text doesn't skew relevance
    explanation_for_score = _extract_qa_answer(raw_explanation)

    title_text = str(metadata.get("title") or "")
    haystack = " ".join(
        [
            title_text,
            str(metadata.get("category") or ""),
            str(metadata.get("definition") or ""),
            explanation_for_score,
            str(metadata.get("text") or ""),
        ]
    ).lower()

    score = 0
    for kw in keywords:
        if kw in haystack:
            score += 4

    if prefer_numbers and re.search(r"\d", haystack):
        score += 2

    # Boost chunks whose title contains the queried year — avoids wrong-year results
    year = _extract_year_number(question)
    if year:
        year_terms = _YEAR_TERMS.get(year, [])
        title_lower = title_text.lower()
        if any(t in title_lower for t in year_terms):
            score += 10
        # Penalise chunks that belong to a DIFFERENT year
        for other_year, other_terms in _YEAR_TERMS.items():
            if other_year != year and any(t in title_lower for t in other_terms):
                score -= 8

    return score


def _choose_best_metadata(question: str, retrieved: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not retrieved:
        return {}

    ranked = sorted(
        retrieved,
        key=lambda item: _metadata_relevance_score(question, item),
        reverse=True,
    )
    return ranked[0]


def generate_answer(question: str, retrieved: List[Dict[str, Any]], intent: str = "") -> str:
    numeric = is_numeric_query(question) or (intent or "").strip().lower() in {"fees", "hostel", "transport"}
    structured = None
    if numeric and STRUCTURED_NUMERIC_XLSX:
        try:
            structured = lookup_structured_amount(question, intent or "", STRUCTURED_NUMERIC_XLSX)
        except Exception:
            structured = None

    if not retrieved:
        if numeric and structured:
            return _structured_amount_sentence(structured)
        if numeric:
            return "I don't have the exact amount available right now."
        return NOT_FOUND_MESSAGE

    primary = _choose_best_metadata(question, retrieved)
    if not primary or _metadata_relevance_score(question, primary) <= 0:
        return NOT_FOUND_MESSAGE

    answer = _build_compact_answer(question, primary)

    if numeric:
        explanation = _strip_numeric_content(answer or "")
        if structured:
            amount_line = _structured_amount_sentence(structured)
            if explanation:
                return amount_line + "\n\n" + explanation
            return amount_line
        if explanation:
            return "I don't have the exact amount available right now.\n\n" + explanation
        return "I don't have the exact amount available right now."

    return answer if answer else NOT_FOUND_MESSAGE

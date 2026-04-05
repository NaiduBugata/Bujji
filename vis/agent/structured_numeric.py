"""Structured numeric lookup for fees/hostel/transport answers.

This module is intentionally deterministic: numeric intents should use
structured records rather than semantic retrieval text.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


_MONEY_KEYWORDS = re.compile(
    r"(?i)(?:\bfee\b|\bfees\b|\btuition\b|\bcost\b|\bamount\b|\bcharges?\b|\bprice\b|"
    r"\bpayment\b|\bpayments\b|\bpay\b|\bpayable\b|\binstallments?\b|\binstalments?\b|"
    r"\brs(?:\.|)\b|\brupees?\b|₹|"
    r"ఫీజు|ఫీజులు|రుసుము|చార్జ్|చార్జీలు|ధర|రూ|చెల్లింపు|"
    r"फीस|शुल्क|भुगतान|पेमेंट|चार्ज|किराया)"
)

_AMOUNT_RE = re.compile(r"(?i)(?:₹|rs\.?\s*)([0-9][0-9,]*)")

_COURSE_ALIASES: Dict[str, Tuple[str, ...]] = {
    "cse": ("cse", "computer science", "cs-bs", "data science", "cyber security", "iot", "it"),
    "ece": ("ece", "electronics and communication", "vlsi"),
    "core": ("mechanical", "civil", "chemical", "electrical", "eee", "robotics", "agricultural"),
    "biotech": ("biotechnology", "bioinformatics", "biomedical"),
    "textile": ("textile",),
    "pharm": ("pharmacy", "pharm-d", "pharm d"),
    "mba": ("mba",),
    "mca": ("mca",),
    "mtech": ("m.tech", "mtech", "m.pharmacy", "mpharmacy", "m.sc", "msc"),
    "diploma": ("diploma",),
    "phd": ("phd", "ph.d"),
}

_CACHE: Dict[str, Any] = {"path": None, "mtime": None, "rows": []}


def is_numeric_query(text: str) -> bool:
    t = (text or "").strip()
    return bool(t and _MONEY_KEYWORDS.search(t))


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _extract_amounts(text: str) -> List[str]:
    amounts: List[str] = []
    for m in _AMOUNT_RE.finditer(text or ""):
        raw = m.group(1).replace(",", "")
        try:
            value = int(raw)
        except Exception:
            continue
        if value >= 1000:
            amounts.append(f"₹{value:,}")
    dedup: List[str] = []
    seen = set()
    for amt in amounts:
        if amt not in seen:
            seen.add(amt)
            dedup.append(amt)
    return dedup


def _load_rows(json_path: str) -> List[Dict[str, str]]:
    path = Path(json_path)
    if not path.exists():
        return []

    mtime = path.stat().st_mtime_ns
    if _CACHE["path"] == str(path.resolve()) and _CACHE["mtime"] == mtime:
        return _CACHE["rows"]

    try:
        with path.open("r", encoding="utf-8") as f:
            payload = json.load(f)
    except Exception:
        return []

    rows: List[Dict[str, str]] = []
    if isinstance(payload, list):
        for item in payload:
            if not isinstance(item, dict):
                continue
            rows.append(
                {
                    "category": str(item.get("category") or ""),
                    "title": str(item.get("title") or ""),
                    "content": str(item.get("content") or ""),
                }
            )

    _CACHE["path"] = str(path.resolve())
    _CACHE["mtime"] = mtime
    _CACHE["rows"] = rows
    return rows


def _course_bucket(query: str) -> Optional[str]:
    q = _norm(query)
    for bucket, aliases in _COURSE_ALIASES.items():
        if any(alias in q for alias in aliases):
            return bucket
    return None


def _pick_fee_row(rows: List[Dict[str, str]], query: str) -> Optional[Dict[str, str]]:
    q = _norm(query)
    bucket = _course_bucket(q)

    def score(row: Dict[str, str]) -> int:
        title = _norm(row["title"])
        content = _norm(row["content"])
        category = _norm(row["category"])
        s = 0
        if "programs and fees" in category:
            s += 2
        if "fee structure" in title:
            s += 3
        if any(token in content for token in ("admission fee", "tuition fee", "per year")):
            s += 2
        if bucket and any(alias in f"{title} {content}" for alias in _COURSE_ALIASES[bucket]):
            s += 6
        if "cse" in q and "cse" in f"{title} {content}":
            s += 2
        return s

    candidates = sorted(rows, key=score, reverse=True)
    if not candidates:
        return None
    best = candidates[0]
    return best if score(best) >= 4 else None


def _pick_hostel_row(rows: List[Dict[str, str]]) -> Optional[Dict[str, str]]:
    for row in rows:
        text = _norm(f"{row['category']} {row['title']} {row['content']}")
        if "hostel" in text and "fee" in text:
            return row
    for row in rows:
        text = _norm(f"{row['category']} {row['title']} {row['content']}")
        if "hostel" in text:
            return row
    return None


def _pick_transport_row(rows: List[Dict[str, str]]) -> Optional[Dict[str, str]]:
    for row in rows:
        text = _norm(f"{row['category']} {row['title']} {row['content']}")
        if "transport" in text and "fee" in text:
            return row
    for row in rows:
        text = _norm(f"{row['category']} {row['title']} {row['content']}")
        if "transport" in text or "bus" in text:
            return row
    return None


def lookup_structured_amount(query: str, intent: str, json_path: str) -> Optional[Dict[str, Any]]:
    rows = _load_rows(json_path)
    if not rows:
        return None

    effective_intent = (intent or "").lower().strip()
    if not effective_intent:
        q = _norm(query)
        if any(k in q for k in ("hostel", "room", "mess")):
            effective_intent = "hostel"
        elif any(k in q for k in ("transport", "bus", "route")):
            effective_intent = "transport"
        else:
            effective_intent = "fees"

    row: Optional[Dict[str, str]]
    if effective_intent == "hostel":
        row = _pick_hostel_row(rows)
    elif effective_intent == "transport":
        row = _pick_transport_row(rows)
    else:
        row = _pick_fee_row(rows, query)

    if not row:
        return None

    amounts = _extract_amounts(row.get("content", ""))
    if not amounts:
        return None

    return {
        "label": row.get("title") or "Structured fee details",
        "amounts": amounts[:4],
        "source": json_path,
        "intent": effective_intent,
    }

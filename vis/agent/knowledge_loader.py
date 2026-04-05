"""TXT knowledge loader for the rebuilt Vignan retrieval system."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

from retrieval.faiss_engine import VignanFaissEngine


_TOPIC_KEYWORDS: Dict[str, List[str]] = {
    "fees": ["fee", "fees", "tuition", "cost", "amount", "payment", "charges"],
    "hostel": ["hostel", "mess", "room", "accommodation", "ac", "non-ac"],
    "transport": ["transport", "bus", "route", "pickup", "drop"],
    "placements": ["placement", "placements", "recruiter", "package", "job", "training"],
    "scholarships": ["scholarship", "scholarships", "waiver", "merit", "reimbursement"],
    "admission": ["admission", "apply", "eligibility", "document", "documents", "rank"],
    "courses": ["course", "courses", "program", "programs", "branch", "engineering"],
    "documents": ["document", "documents", "certificate", "marks memo", "aadhar", "tc"],
    "campus": ["campus", "facilities", "library", "sports", "wifi", "auditorium"],
    "prospectus": ["prospectus", "brochure", "booklet"],
    "contact": ["contact", "phone", "email", "address", "helpline"],
    "research": ["research", "phd", "publication", "innovation", "funding"],
    "international": ["international", "foreign", "visa", "frro", "nri"],
    "labs": ["lab", "labs", "laboratory", "infrastructure", "equipment"],
}


# Structured static safety backup. These entries are only used when FAISS
# retrieval does not yield a usable snippet.
STATIC_KB: Dict[str, str] = {
    "courses": (
        "Vignan offers B.Tech in CSE, ECE, EEE, Mechanical, Civil, and specialisations like AIML, "
        "Data Science, and Cybersecurity."
    ),
    "fees": (
        "Fees vary by branch and category. If you ask for a specific course like CSE or ECE, "
        "I can share the verified amount from the official fee sheet."
    ),
    "scholarships": (
        "Vignan provides merit-based scholarships at various levels. The better your entrance rank, "
        "the higher the scholarship percentage. Government scholarships are also available where applicable."
    ),
    "hostel": (
        "Vignan has separate hostels for boys and girls with facilities like security, Wi-Fi, and mess. "
        "If you ask for hostel fees (AC/Non-AC + year), I can share the verified amount from the official sheet."
    ),
    "transport": (
        "If you share the route details, I can fetch the verified transport fee from the official fee sheet."
    ),
    "admission": (
        "You can apply to Vignan through V-SAT, JEE Main, EAPCET scores, or your intermediate marks. "
        "Applications are accepted from all backgrounds."
    ),
    "placements": (
        "Vignan has an active Training & Placement cell with pre-placement training, aptitude practice, "
        "and mock interviews."
    ),
    "documents": (
        "For admission at Vignan, you'll need your 10th and 12th mark sheets, transfer certificate, "
        "migration certificate, EAMCET or JEE scorecard, caste certificate (if applicable), and passport-sized photos."
    ),
    "campus": (
        "Vignan has a beautiful campus with modern classrooms, labs, a library, sports facilities, and a cafeteria."
    ),
    "prospectus": (
        "The Vignan University prospectus covers all programmes, fees, hostel, campus facilities, and placements. "
        "You can download it from the official website."
    ),
    "labs": (
        "Vignan has well-equipped labs for all branches including CSE, ECE, Mechanical, and Civil. "
        "They also have dedicated research centres and innovation hubs."
    ),
    "contact": (
        "You can reach the Vignan University admissions office at the main campus, or contact them through the "
        "website at vignan.ac.in. The team is available Monday to Saturday, 9 AM to 5 PM."
    ),
}


class KnowledgeLoader:
    STATIC_KB = STATIC_KB
    STATIC_KNOWLEDGE = STATIC_KB

    def __init__(self) -> None:
        self._paragraphs: List[str] = []
        self._topic_index: Dict[str, str] = {}
        self._loaded = False
        self._engine = VignanFaissEngine()

    def load(self) -> None:
        if self._loaded:
            return

        path = self._engine.ensure_knowledge_base()
        self._paragraphs = self._read_paragraphs(path)
        self._index_paragraphs(self._paragraphs)
        self._loaded = True
        print(f"[KnowledgeLoader] Loaded {Path(path).name}")

    @staticmethod
    def _read_paragraphs(path: Path) -> List[str]:
        text = path.read_text(encoding="utf-8")
        return [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]

    def _index_paragraphs(self, paragraphs: List[str]) -> None:
        for paragraph in paragraphs:
            title = self._title_for(paragraph).lower().strip()
            if title and title not in self._topic_index:
                self._topic_index[title] = paragraph

    @staticmethod
    def _title_for(text: str) -> str:
        title = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0].strip()
        return title[:120] if title else "Knowledge Paragraph"

    def get_by_title(self, title: str) -> Optional[str]:
        if not self._loaded:
            self.load()
        needle = (title or "").lower().strip()
        if not needle:
            return None
        if needle in self._topic_index:
            return self._topic_index[needle]
        for key, value in self._topic_index.items():
            if needle in key:
                return value
        return None

    def search_by_keyword(self, keyword: str, max_results: int = 3) -> List[Dict[str, str]]:
        if not self._loaded:
            self.load()

        needle = (keyword or "").strip().lower()
        if not needle:
            return []

        results: List[Dict[str, str]] = []
        for paragraph in self._paragraphs:
            if needle in paragraph.lower():
                results.append({"title": self._title_for(paragraph), "content": paragraph})
            if len(results) >= max_results:
                break
        return results

    def get_static(self, topic: str) -> Optional[str]:
        if not self._loaded:
            self.load()

        topic_key = (topic or "").lower().strip()
        keywords = _TOPIC_KEYWORDS.get(topic_key, [topic_key])
        matches: List[str] = []
        for paragraph in self._paragraphs:
            lower = paragraph.lower()
            if any(keyword in lower for keyword in keywords if keyword):
                matches.append(paragraph)
            if len(matches) >= 3:
                break

        if not matches:
            return None
        return "\n".join(matches)

    def get_static_backup(self, topic: str) -> Optional[str]:
        topic_key = (topic or "").lower().strip()
        if not topic_key:
            return None
        return self.STATIC_KB.get(topic_key)
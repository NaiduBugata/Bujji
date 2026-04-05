"""Intent Detector — classifies user queries into counselling intent categories.

Works entirely without external ML models: uses keyword matching with
weighted scoring so it is fast, offline, and predictable.
"""

import re
from typing import Optional, Dict, List, Tuple


# ---------------------------------------------------------------------------
# Intent definitions: each intent has a list of trigger keywords/phrases.
# Phrases are matched as substrings (lowercased) in the normalised query.
# ---------------------------------------------------------------------------

INTENT_PATTERNS: Dict[str, List[str]] = {
    "greeting": [
        "hello", "hi", "hey", "good morning", "good afternoon", "good evening",
        "namaste", "vanakkam", "namaskar", "howdy", "greetings",
    ],
    "admission": [
        "admission", "admissions", "how to join", "how to apply", "join vignan",
        "want admission", "wants admission", "get admission", "seek admission",
        "enroll", "enroll", "registration", "register", "apply",
    ],
    "courses": [
        "courses", "course", "programs", "programme", "branch", "branches",
        "stream", "what can study", "available programs", "offered courses",
        "btech", "b.tech", "mtech", "m.tech", "mba", "mca", "bca",
        "cse", "ece", "mechanical", "civil", "eee", "it", "aids", "aiml",
        "computer science", "electronics", "artificial intelligence",
    ],
    "fees": [
        "fee", "fees", "tuition", "pees", "fess", "fi", "entha",
        "how much", "cost", "price", "amount", "annual fee", "yearly fee",
        "semester fee", "fee structure", "charge", "charges", "payment", "payments",
        "pay", "payable", "installment", "installments", "bus fee",
        "ఫీజు", "ఫీజులు", "రుసుము", "చార్జ్", "చార్జీలు", "చెల్లింపు",
        "फीस", "शुल्क", "भुगतान", "पेमेंट", "चार्ज",
    ],
    "hostel": [
        "hostel", "hostal", "hostell", "hostl", "hosel",
        "accommodation", "stay", "residence", "boarding", "pg", "paying guest",
        "room", "rooms", "boys hostel", "girls hostel",
        "హాస్టల్", "హాస్టెల్", "హాస్టల్ ఫీజు",
        "हॉस्टल", "होस्टल", "हॉस्टल फीस",
    ],
    "transport": [
        "transport", "transportation", "bus", "buses", "route", "routes",
        "pickup", "drop", "boarding point", "bus pass", "bus fee",
        "ట్రాన్స్పోర్ట్", "బస్", "బస్సు", "రూట్",
        "परिवहन", "बस", "रूट", "बस फीस",
    ],
    "labs": [
        "lab", "labs", "laboratory", "laboratories", "computer lab",
        "infrastructure", "equipment", "lbas", "labz", "leb",
    ],
    "placements": [
        "placement", "placements", "palcement", "job", "jobs", "career",
        "recruit", "recruitment", "package", "salary", "campus placement",
        "company", "companies", "hired", "hire",
    ],
    "scholarships": [
        "scholarship", "scholarships", "fee waiver", "financial aid",
        "merit scholarship", "stipend", "fellowship", "discount", "concession",
        "sc scholarship", "st scholarship", "ebc", "government scholarship",
        "scholarship information", "scholarship details", "scholarship apply",
    ],
    "prospectus": [
        "prospectus", "brochure", "prospector", "prospectes", "prospectous",
        "booklet", "information booklet", "download", "catalogue",
    ],
    "campus": [
        "campus", "facilities", "facility", "library", "canteen", "gym", "sports",
        "playground", "infrastructure", "wifi", "internet", "auditorium",
        "seminar hall", "cafeteria",
    ],
    "documents": [
        "documents", "document", "certificate", "certificates",
        "required docs", "what to bring", "needed papers",
        "marksheet", "mark sheet", "tc", "transfer certificate",
        "aadhar", "passport", "caste certificate", "income certificate",
    ],
    "contact": [
        "contact", "phone", "number", "address", "email", "website",
        "location", "office", "reach", "how to contact", "helpline",
    ],
    "farewell": [
        "bye", "goodbye", "good bye", "thank you", "thanks",
        "that's all", "okay thank you", "no more questions", "done", "exit", "quit", "stop", "finish",
        # Telugu
        "ధన్యవాదాలు", "థాంక్యూ", "ఇంతే", "అంతే", "సరే ధన్యవాదాలు",
        # Hindi
        "धन्यवाद", "बस इतना ही", "ठीक है धन्यवाद",
    ],
}

# Caller identification hints
CALLER_PATTERNS = {
    "parent": ["my son", "my daughter", "my child", "my kid", "son wants", "daughter wants",
               "son studying", "daughter studying", "parent", "father", "mother"],
    "student": ["i want", "i am", "i study", "i'm studying", "myself", "my self",
                "student", "i need", "i would like"],
}

# Stream / background hints
STREAM_PATTERNS = {
    "MPC": ["mpc", "maths physics chemistry", "math physics", "pcm", "b.sc maths",
            "intermediate mpc", "science mpc"],
    "BiPC": ["bipc", "bpc", "biology physics chemistry", "biology", "bipc",
             "intermediate bipc", "medical", "bsc bio"],
    "CEC": ["cec", "commerce economics civics", "commerce", "economics"],
    "MEC": ["mec", "maths economics commerce"],
    "MHR": ["mhr", "humanities", "arts"],
    "Diploma": ["diploma", "polytechnic", "poly"],
}

# Stream aliases tuned for Azure STT + translation outputs observed in live voice runs.
_STREAM_ALIASES = {
    "MPC": {
        "mpc", "m p c", "pcm", "mbc", "m b c",
        "ఎంపీసీ", "ఎం పి సి", "ఎమ్బీసీ", "ఎం బి సి",
    },
    "BiPC": {
        "bipc", "bpc", "b i p c", "bbc", "b b c",
        "బైపీసీ", "బిపీసీ", "బి పి సి", "బైబీసీ", "బీబీసీ",
    },
    "CEC": {
        "cec", "c e c", "cee", "c e e",
        "సీఈసీ", "సి ఈ సి", "సీఈఈ", "సి ఈ ఈ",
    },
    "MEC": {
        "mec", "m e c", "మెక్", "ఎంఈసీ", "ఎం ఈ సి",
        "maths economics commerce",
    },
    "MHR": {"mhr", "humanities", "arts"},
    "Diploma": {"diploma", "polytechnic", "poly", "డిప్లొమా"},
}

# Interest hints
INTEREST_PATTERNS = {
    "software": ["software", "coding", "programming", "it", "computer", "ai", "data science",
                 "machine learning", "web", "app", "developer", "tech", "technology"],
    "core": ["core engineering", "mechanical", "civil", "electrical", "eee", "ece",
             "electronics", "core", "manufacturing"],
    "research": ["research", "phd", "m.tech", "mtech", "msc", "master", "ms"],
    "management": ["management", "mba", "business", "finance", "hr", "marketing"],
}


class IntentDetector:
    """Detect intent and extract profile hints from a user utterance."""

    def __init__(self) -> None:
        pass

    def detect(self, text: str) -> str:
        """Return the primary intent label for this utterance."""
        lower = text.lower().strip()

        has_fee = any(k in lower for k in (
            "fee", "fees", "tuition", "cost", "amount", "charge", "charges",
            "payment", "payments", "pay", "payable", "installment", "installments",
            "ఫీజు", "ఫీజులు", "రుసుము", "చార్జ్", "చార్జీలు", "చెల్లింపు",
            "फीस", "शुल्क", "भुगतान", "पेमेंट", "चार्ज",
            "entha", "how much", "kitna",
        ))
        has_hostel = any(k in lower for k in (
            "hostel", "room", "mess", "accommodation", "హాస్టల్", "హాస్టెల్", "హాస్టల్ ఫీజు",
            "हॉस्टल", "होस्टल", "कमरा",
        ))
        has_transport = any(k in lower for k in (
            "transport", "bus", "route", "pickup", "drop", "ట్రాన్స్పోర్ట్", "బస్", "బస్సు",
            "परिवहन", "बस", "रूट",
        ))
        course_branch_terms = (
            "cse", "ece", "eee", "it", "aiml", "aids",
            "mechanical", "civil", "mba", "mca", "bca", "biotech",
            "btech", "b.tech", "mtech", "m.tech",
        )

        # Deterministic disambiguation for charge-related questions.
        if has_fee and has_transport:
            return "transport"
        if has_fee and has_hostel:
            return "hostel"
        if has_fee and any(term in lower for term in course_branch_terms):
            return "fees"

        # Score each intent
        scores: Dict[str, int] = {}
        for intent, patterns in INTENT_PATTERNS.items():
            score = 0
            for pattern in patterns:
                # Use word-boundary matching for single short words to avoid
                # false positives like "hi" inside "scholarship"
                words_in_pattern = pattern.split()
                if len(words_in_pattern) == 1 and len(pattern) <= 4:
                    import re as _re
                    if _re.search(r"\b" + _re.escape(pattern) + r"\b", lower):
                        score += 1
                elif pattern in lower:
                    score += len(words_in_pattern)
            if score:
                scores[intent] = score

        if not scores:
            return "general"

        return max(scores, key=lambda k: scores[k])

    def detect_caller(self, text: str) -> Optional[str]:
        lower = text.lower()
        for caller, patterns in CALLER_PATTERNS.items():
            for p in patterns:
                if p in lower:
                    return caller
        return None

    def detect_stream(self, text: str) -> Optional[str]:
        lower = text.lower()

        # First handle short spoken abbreviations and common STT confusions deterministically.
        compact = re.sub(r"[^a-z\u0c00-\u0c7f]+", "", lower)
        for stream, aliases in _STREAM_ALIASES.items():
            for alias in aliases:
                alias_lower = alias.lower()
                alias_compact = re.sub(r"[^a-z\u0c00-\u0c7f]+", "", alias_lower)
                if not alias_compact:
                    continue
                if compact == alias_compact:
                    return stream
                if alias_lower in lower:
                    return stream

        for stream, patterns in STREAM_PATTERNS.items():
            for p in patterns:
                if p in lower:
                    return stream
        return None

    def detect_interest(self, text: str) -> Optional[str]:
        lower = text.lower()
        for interest, patterns in INTEREST_PATTERNS.items():
            for p in patterns:
                if p in lower:
                    return interest
        return None

    def detect_hostel(self, text: str) -> Optional[bool]:
        lower = text.lower()
        negative = ["no hostel", "don't need hostel", "not need hostel",
                    "no need hostel", "won't need", "day scholar", "day student",
                    "local", "home", "commute"]
        affirmative = ["hostel", "stay", "accommodation", "boarding", "yes hostel",
                       "need hostel", "want hostel", "require hostel"]
        for n in negative:
            if n in lower:
                return False
        for a in affirmative:
            if a in lower:
                return True
        return None

    def extract_name(self, text: str) -> Optional[str]:
        """Best-effort name extraction from phrases like 'my name is X' or 'I am X'."""
        patterns = [
            r"(?:my name is|i am|i'm|name is|called)\s+([A-Za-z][a-z]+(?:\s+[A-Za-z][a-z]+)?)",
            r"(?:son's name|daughter's name|child's name|student name)\s+(?:is\s+)?([A-Za-z][a-z]+(?:\s+[A-Za-z][a-z]+)?)",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                return m.group(1).strip().title()
        return None


# Module-level convenience function (matches existing codebase pattern)
_detector = IntentDetector()


def detect_intent(text: str) -> str:
    return _detector.detect(text)

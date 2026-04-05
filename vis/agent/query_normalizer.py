"""Query Normalizer — standalone module for the counselling system.

Extends the existing rag_engine QueryNormalizer with additional
Roman-Telugu and mixed-language patterns needed for the counselling flow.
"""

import re
from typing import Optional


# ---------------------------------------------------------------------------
# Spelling corrections (extends rag_engine set)
# ---------------------------------------------------------------------------
SPELLING_CORRECTIONS = {
    # Fees
    "pees": "fees", "fess": "fees", "fi": "fees", "fee": "fees",
    "feees": "fees", "pee": "fees",
    # Hostel
    "hostal": "hostel", "hostle": "hostel", "hosel": "hostel",
    "hostell": "hostel", "hostl": "hostel", "hosteel": "hostel",
    # Labs
    "lbas": "labs", "labz": "labs", "leb": "labs", "laabs": "labs",
    "classrom": "classroom", "classroon": "classroom", "classrrom": "classroom",
    "laboratori": "laboratory", "laboratoris": "laboratories",
    # Placement
    "palcement": "placement", "placment": "placement", "plcement": "placement",
    "placements": "placement",
    # Library
    "librari": "library", "librry": "library", "libary": "library",
    "libraray": "library", "libry": "library",
    # Infrastructure
    "infra": "infrastructure", "infrastracture": "infrastructure",
    "infrastucture": "infrastructure",
    # Campus amenities
    "amenites": "amenities", "amneties": "amenities", "ameneties": "amenities",
    "playgroud": "playground", "playgrond": "playground",
    "cantean": "canteen", "cafeteriaa": "cafeteria",
    # Transport
    "transprt": "transport", "transpt": "transport", "trasport": "transport",
    "transprot": "transport",
    # Admission
    "admision": "admission", "admissn": "admission", "addmission": "admission",
    "admition": "admission",
    # Courses / Programs
    "corse": "course", "cours": "course",
    # Prospectus
    "prospector": "prospectus", "prospectes": "prospectus",
    "prospectous": "prospectus", "prospecus": "prospectus",
    # Fellowship
    "fellowships": "fellowship", "fellow": "fellowship",
    "stipends": "stipend",
    # General
    "collage": "college", "colege": "college",
    "univrsity": "university", "universty": "university",
    "unversity": "university", "vigna": "vignan", "vignaan": "vignan",
    # Scholarship
    "scholership": "scholarship", "scolarship": "scholarship",
    "scholarships": "scholarship", "scholrship": "scholarship",
    # Contact
    "contct": "contact", "contakt": "contact",
    # Research
    "reserch": "research", "resarch": "research", "researh": "research",
    # International
    "internatonal": "international", "internation": "international",
    # VSAT
    "vsat": "vsat", "vssat": "vsat", "v-sat": "vsat",
    # CSE / ECE popular abbreviations
    "cse": "CSE computer science engineering",
    "ece": "ECE electronics communication engineering",
    "eee": "EEE electrical electronics engineering",
    "mech": "mechanical engineering",
}

# ---------------------------------------------------------------------------
# Roman Telugu / Hindi → English word mappings
# ---------------------------------------------------------------------------
LANGUAGE_MAPPINGS = {
    # Telugu question words
    "entha": "how much",
    "enti": "what",
    "ekkada": "where",
    "ela": "how",
    "eppudu": "when",
    "evaru": "who",
    "unda": "available",
    "undi": "available",
    "undaa": "available",
    "untaya": "available",
    "untundi": "available",
    "lo": "in",
    "ki": "for",
    "kosam": "for",
    "gurinchi": "about",
    "cheppandi": "tell me",
    "cheppу": "tell me",
    "kavali": "need",
    "kavalante": "if needed",
    "ledu": "not available",
    "ledaa": "not available",
    "anni": "all",
    "emaina": "any",
    "em": "what",
    "meri": "merit",
    "ranku": "rank",
    "rank": "rank",
    "addmission": "admission",
    # Telugu script stream names (e.g. from Azure STT)
    "ఎంపీసీ": "MPC", "ఎం పీ సీ": "MPC", "ఎం పి సి": "MPC",
    "బైపీసీ": "BiPC", "బి పి సి": "BiPC", "బిపీసీ": "BiPC",
    "సీఈసీ": "CEC", "సి ఈ సి": "CEC",
    "ఎంఈసీ": "MEC", "ఎం ఈ సి": "MEC",
    "డిప్లొమా": "diploma",
    # Telugu script fee and topic words
    "ఫీజు": "fees", "ఫీజులు": "fees", "రుసుము": "fees",
    "హాస్టల్": "hostel", "హాస్టెల్": "hostel",
    "ట్రాన్స్పోర్ట్": "transport", "బస్సు": "bus",
    "అడ్మిషన్": "admission", "కోర్స్": "course",
    # Telugu counselling topic words (Roman transliteration)
    "fees": "fees",
    "phees": "fees",
    "fee": "fees",
    "pidhi": "fees",
    "hostel": "hostel",
    "transportation": "transport",
    "bus": "bus transport",
    "scholarship": "scholarship",
    "chaduvu": "education",
    "chaduvulu": "courses",
    "course": "course",
    "admission": "admission",
    "seat": "seat admission",
    "placements": "placements",
    "job": "placement job",
    "research": "research",
    "international": "international",
    # Hindi question words
    "kya": "what",
    "kitna": "how much",
    "kaha": "where",
    "kab": "when",
    "kaise": "how",
    "hai": "is",
    "hain": "are",
    "ka": "of",
    "ke": "of",
    "ko": "to",
    "mein": "in",
    "me": "in",
    "nahi": "not",
    "wala": "related",
    "chahiye": "need",
    "milega": "available",
    "batao": "tell me",
    "bataye": "tell me",
}

# ---------------------------------------------------------------------------
# Intent expansion: single-word query → full question
# ---------------------------------------------------------------------------
INTENT_EXPANSIONS = {
    "fees": "What is the fee structure of Vignan University?",
    "fee": "What is the fee structure of Vignan University?",
    "scholarship": "Tell me about scholarships at Vignan University",
    "scholarships": "Tell me about scholarships at Vignan University",
    "vsat": "Tell me about V-SAT scholarship at Vignan University",
    "fellowship": "Tell me about fellowships and stipend at Vignan University",
    "stipend": "What stipend or fellowship amounts are available at Vignan?",
    "hostel": "Is hostel facility available at Vignan University?",
    "hostels": "Tell me about hostel fees and facilities at Vignan University",
    "labs": "What laboratories are available at Vignan University?",
    "lab": "What laboratories are available at Vignan University?",
    "placement": "Tell me about placements at Vignan University",
    "placements": "Tell me about placements at Vignan University",
    "internship": "What internship opportunities are available at Vignan University?",
    "internships": "What internship opportunities are available at Vignan University?",
    "library": "Is there a library at Vignan University?",
    "transport": "What transport facilities are available at Vignan University?",
    "bus": "What are the bus transport fees at Vignan University?",
    "classroom": "Tell me about classrooms and labs at Vignan University",
    "classrooms": "Tell me about classrooms and labs at Vignan University",
    "amenity": "Tell me about campus amenities at Vignan University",
    "amenities": "Tell me about campus amenities at Vignan University",
    "ground": "Tell me about sports grounds and campus facilities at Vignan University",
    "grounds": "Tell me about sports grounds and campus facilities at Vignan University",
    "food": "Tell me about food and cafeteria facilities at Vignan University",
    "canteen": "Tell me about food and cafeteria facilities at Vignan University",
    "hostel room": "Tell me about hostel room facilities and fees at Vignan University",
    "hostel rooms": "Tell me about hostel room facilities and fees at Vignan University",
    "course fee": "What is the course fee structure at Vignan University?",
    "hostel fee": "What are the hostel fees at Vignan University?",
    "transport fee": "What are the transport fees at Vignan University?",
    "admission": "What is the admission process at Vignan University?",
    "admissions": "What is the admission process at Vignan University?",
    "courses": "What courses are offered at Vignan University?",
    "course": "What courses are offered at Vignan University?",
    "programs": "What programs are offered at Vignan University?",
    "btech": "What are the B.Tech programs and fees at Vignan University?",
    "mba": "What is the MBA program and fee structure at Vignan University?",
    "mca": "What is the MCA program and fee structure at Vignan University?",
    "research": "Tell me about research activities at Vignan University",
    "infrastructure": "Tell me about the infrastructure of Vignan University",
    "prospectus": "Tell me about the Vignan University prospectus",
    "facilities": "Tell me about campus facilities at Vignan University",
    "location": "Where is Vignan University located?",
    "contact": "What is the contact information for Vignan University admissions?",
    "documents": "What documents are required for admission at Vignan University?",
    "document": "What documents are required for admission at Vignan University?",
    "campus": "Tell me about Vignan University campus facilities",
    "international": "Tell me about international student admissions at Vignan University",
}


class QueryNormalizer:
    """Normalises messy, multilingual, misspelled counselling queries."""

    def normalize(self, query: str) -> str:
        if not query or not isinstance(query, str):
            return query or ""

        normalized = query.strip()

        # Apply Telugu/Hindi → English mapping BEFORE any character stripping,
        # because Telugu combining marks (matras, anusvara) are not matched by \w
        # and would otherwise be stripped, splitting whole-word script tokens.
        words = normalized.split()
        words = [LANGUAGE_MAPPINGS.get(w, LANGUAGE_MAPPINGS.get(w.lower(), w)) for w in words]
        normalized = " ".join(words)

        normalized = normalized.lower()

        # Remove stray punctuation (keep ?).
        # Preserve Telugu (U+0C00-U+0C7F) and Devanagari (U+0900-U+097F) combining
        # marks that \w alone does not capture.
        normalized = re.sub(r"[^\w\s?\u0C00-\u0C7F\u0900-\u097F]", " ", normalized)

        # Fix spellings
        words = normalized.split()
        words = [SPELLING_CORRECTIONS.get(w, w) for w in words]
        normalized = " ".join(words)

        # Map any remaining Telugu/Hindi words to English (catches lowercased forms)
        words = normalized.split()
        words = [LANGUAGE_MAPPINGS.get(w, w) for w in words]
        normalized = " ".join(words)

        # Collapse whitespace
        normalized = re.sub(r"\s+", " ", normalized).strip()

        # Expand short intent queries safely.
        tokens = normalized.split()
        if len(tokens) == 1 and tokens[0] in INTENT_EXPANSIONS:
            return INTENT_EXPANSIONS[tokens[0]]
        if len(tokens) == 2:
            phrase = " ".join(tokens)
            if phrase in INTENT_EXPANSIONS:
                return INTENT_EXPANSIONS[phrase]

        return normalized

    def light_normalize(self, query: str) -> str:
        """Only spelling + language mapping, no intent expansion."""
        if not query:
            return query or ""
        # Apply script-aware mapping before stripping combining marks
        words = query.split()
        words = [LANGUAGE_MAPPINGS.get(w, LANGUAGE_MAPPINGS.get(w.lower(), w)) for w in words]
        normalized = " ".join(words).lower().strip()
        normalized = re.sub(r"[^\w\s?\u0C00-\u0C7F\u0900-\u097F]", " ", normalized)
        words = normalized.split()
        words = [SPELLING_CORRECTIONS.get(w, w) for w in words]
        words = [LANGUAGE_MAPPINGS.get(w, w) for w in words]
        return re.sub(r"\s+", " ", " ".join(words)).strip()


# Module-level convenience
_normalizer = QueryNormalizer()


def normalize_query(query: str) -> str:
    return _normalizer.normalize(query)

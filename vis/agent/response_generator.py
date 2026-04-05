"""Response Generator — converts retrieved knowledge + conversation memory
into natural, counsellor-style responses.

No LLM required. Uses template-based generation with dynamic content
injection from FAISS results and static knowledge.

SEQUENTIAL VOICE DELIVERY:
    • Responses can be chunked into 1-2 sentence pieces for readability
  • chunk_response() splits full responses at sentence boundaries
  • Maximum chunk size ~300 chars to ensure safe audio playback
"""

import re
import textwrap
from typing import Dict, Any, List, Optional, Iterator

from memory_manager import ConversationMemory

try:
    from verified_financial_dataset import format_verified_answer
except Exception:
    format_verified_answer = None  # type: ignore


# ---------------------------------------------------------------------------
# Course recommendations by stream + interest
# ---------------------------------------------------------------------------

COURSE_RECOMMENDATIONS: Dict[str, Dict[str, List[str]]] = {
    "MPC": {
        "software": ["Computer Science Engineering (CSE)",
                     "CSE – Artificial Intelligence & Machine Learning (AIML)",
                     "CSE – Data Science (DS)", "Information Technology (IT)"],
        "core": ["Electronics & Communication Engineering (ECE)",
                 "Electrical & Electronics Engineering (EEE)",
                 "Mechanical Engineering (MECH)"],
        "research": ["CSE – AIML", "ECE", "EEE — with M.Tech pathway"],
        "management": ["CSE with MBA dual degree",
                       "Any B.Tech + MBA (lateral progression)"],
        "default": ["CSE", "ECE", "EEE", "Mechanical Engineering", "Civil Engineering"],
    },
    "BiPC": {
        "software": ["Bioinformatics (if available)", "CSE – Data Science"],
        "core": ["Biotechnology", "Chemical Engineering"],
        "research": ["Biotechnology — with M.Tech/Ph.D pathway"],
        "management": ["MCA / MBA after B.Sc"],
        "default": ["Biotechnology", "Chemical Engineering", "B.Sc Life Sciences"],
    },
    "CEC": {
        "software": ["BCA", "MCA pathway"],
        "management": ["MBA", "BBA", "Commerce programmes"],
        "default": ["BCA", "MBA", "MCA"],
    },
    "MEC": {
        "software": ["BCA", "CSE"],
        "management": ["MBA", "BBA"],
        "default": ["BCA", "MBA", "BBA"],
    },
    "Diploma": {
        "software": ["B.Tech – CSE (Lateral Entry)", "B.Tech – IT (Lateral Entry)"],
        "core": ["B.Tech – MECH (Lateral Entry)", "B.Tech – ECE (Lateral Entry)"],
        "default": ["B.Tech Lateral Entry in your diploma branch"],
    },
}


def _get_courses(stream: Optional[str], interest: Optional[str]) -> List[str]:
    stream_key = stream or "MPC"
    stream_data = COURSE_RECOMMENDATIONS.get(stream_key, COURSE_RECOMMENDATIONS["MPC"])
    interest_key = interest or "default"
    return stream_data.get(interest_key, stream_data["default"])


# ---------------------------------------------------------------------------
# Helper: clean & extract best snippet from FAISS result
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Year / course query-specifics helpers
# ---------------------------------------------------------------------------

_YEAR_TERMS: Dict[int, List[str]] = {
    1: ["1st year", "first year", "1st yr", "year 1"],
    2: ["2nd year", "second year", "2nd yr", "year 2"],
    3: ["3rd year", "third year", "3rd yr", "year 3"],
    4: ["4th year", "fourth year", "4th yr", "year 4"],
}


def _extract_year_number(query: str) -> Optional[int]:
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


# ---------------------------------------------------------------------------
# Helper: clean & extract best snippet from FAISS result
# ---------------------------------------------------------------------------

def _best_snippet(
    results: List[Dict[str, Any]],
    query: Optional[str] = None,
    max_chars: int = 450,
) -> Optional[str]:
    """Return the best content snippet from FAISS results.

    When *query* contains a specific year reference (e.g. "first year hostel fee"),
    two passes are made:
      Pass 1 — scan all results and return lines matching that year only.
      Pass 2 — fallback: return first valid full-content snippet.
    """
    year = _extract_year_number(query) if query else None
    year_terms = _YEAR_TERMS.get(year, []) if year else []

    def _clean(raw: str) -> Optional[str]:
        if re.search(r"www\.|http|https|vignan\.ac\.in|\bpdf\b", raw, re.I):
            return None
        if re.match(r"^\s*\d{1,3}\s", raw):
            return None
        cleaned = re.sub(
            r"(?i)^(question|answer|telugu|common query|messy)[:\s]+",
            "",
            raw.strip(),
        )
        return cleaned if len(cleaned) >= 60 else None

    def _truncate(text: str) -> str:
        if len(text) <= max_chars:
            return text
        truncated = text[:max_chars]
        last_stop = max(truncated.rfind(". "), truncated.rfind(".\n"))
        if last_stop > max_chars // 2:
            return truncated[: last_stop + 1].rstrip()
        return truncated.rstrip() + "\u2026"

    # Pass 1: year-specific line extraction (only runs when year detected)
    if year and year_terms:
        for result in results:
            for key in ("explanation", "definition", "text"):
                raw = result.get(key, "")
                if not raw or len(raw.strip()) < 60:
                    continue
                content = _clean(raw)
                if not content:
                    continue
                lines = re.split(r"\n", content)
                year_lines = [
                    l.strip()
                    for l in lines
                    if any(t in l.lower() for t in year_terms) and l.strip()
                ]
                if year_lines:
                    combined = " ".join(year_lines[:3])
                    if len(combined) >= 30:
                        return _truncate(combined)

    # Pass 2: return first valid full content (no year filter)
    for result in results:
        for key in ("explanation", "definition", "text"):
            raw = result.get(key, "")
            if not raw or len(raw.strip()) < 60:
                continue
            content = _clean(raw)
            if content:
                return _truncate(content)

    return None


def _resolve_content_source(
    retrieval: Dict[str, Any],
    query: str,
    *,
    max_chars: int,
    intent: str,
) -> tuple[str, str]:
    """Resolve response content with strict source priority.

    Priority:
      1) FAISS
      2) STATIC_KB
      3) HARDCODED
    """
    snippet = _best_snippet(retrieval.get("faiss_results", []), query=query, max_chars=max_chars)
    static_kb_result = retrieval.get("static_kb_result") or retrieval.get("static_content") or ""

    if snippet:
        source = "FAISS"
        content = snippet
    elif static_kb_result:
        source = "STATIC_KB"
        content = static_kb_result
    else:
        source = "HARDCODED"
        content = ""

    try:
        print(f"[SOURCE USED] → {source} ({intent})")
    except UnicodeEncodeError:
        print(f"[SOURCE USED] -> {source} ({intent})")
    return content, source


def _format_bullets(text: str) -> str:
    """Ensure bullet lines use • symbol."""
    return re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.MULTILINE)


def _strip_numeric_content(text: str) -> str:
    """Remove numbers/currency from explanatory text to avoid conflicting amounts."""
    if not text:
        return text
    # Currency + amounts
    text = re.sub(r"₹\s*[0-9][0-9,]*(?:\.[0-9]+)?", "", text)
    text = re.sub(r"\b(rs\.?|rupees?)\s*[0-9][0-9,]*(?:\.[0-9]+)?\b", "", text, flags=re.I)
    # LPA/package style
    text = re.sub(r"\b[0-9]+(?:\.[0-9]+)?\s*(lpa|lakhs?)\b", "", text, flags=re.I)
    # Generic digits (years, ranges). Keep words intact.
    text = re.sub(r"\b[0-9][0-9,]*(?:\.[0-9]+)?\b", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    # If stripping makes it too small/unhelpful, return original.
    return text if len(text) >= 40 else (text or "")


def _structured_amount_sentence(
    structured: Dict[str, Any],
    user_text: str,
    language_style: str = "english",
) -> str:
    # If the structured result comes from the verified financial dataset,
    # render a natural sentence (not raw numeric lists).
    if callable(format_verified_answer) and structured.get("source") == "verified_structured_financial_dataset":
        try:
            rendered = format_verified_answer(structured, language_style=language_style)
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
    # Also avoid passing a primarily-English amount sentence through Telugu
    # auto-translation (it has been observed to introduce semantics like "approx").
    if (language_style or "").strip().lower() == "telugu":
        return f"అధికారిక ఫీజు షీట్ ప్రకారం నిర్ధారిత మొత్తం(లు): {joined}."

    if label and label.lower() not in ("fee details", "fees", "fee"):
        return f"Verified amount(s) for {label} (official fee sheet): {joined}."
    return f"Verified amount(s) (official fee sheet): {joined}."


# ---------------------------------------------------------------------------
# Name addressing helpers
# ---------------------------------------------------------------------------

def format_name(name: Optional[str], language: str = "english") -> str:
    """Format name with language-specific honorifics, with duplication prevention.
    
    Args:
        name: User's name (may already contain honorific)
        language: Language code ("te", "en", "hi", or full name like "telugu")
    
    Returns:
        Formatted name with appropriate honorific, e.g.:
        - Telugu: "Akshay గారు" (gender-neutral respectful)
        - English: "Mr. Akshay"
        - Hindi: "Akshay जी"
    
    Handles duplication:
        - format_name("Akshay గారు", "te") → "Akshay గారు" (no double honorific)
        - format_name("Mr. Akshay", "en") → "Mr. Akshay" (no duplication)
    """
    if not name:
        return ""
    
    name = name.strip()
    if not name:
        return ""
    
    # Normalize language code
    lang = language.lower()
    if lang in ("telugu", "te-in", "te"):
        lang_key = "te"
    elif lang in ("hindi", "hi-in", "hi"):
        lang_key = "hi"
    elif lang in ("english", "en-in", "en"):
        lang_key = "en"
    else:
        lang_key = "en"
    
    # Check for existing honorifics to prevent duplication
    if lang_key == "te":
        if "గారు" in name or "గారూ" in name:
            return name  # Already has Telugu honorific
        parts = [p for p in name.split() if p]
        return f"{parts[0]} గారు" if parts else name
    
    elif lang_key == "hi":
        if "जी" in name:
            return name  # Already has Hindi honorific
        parts = [p for p in name.split() if p]
        return f"{parts[0]} जी" if parts else name
    
    else:  # English (en)
        if name.startswith(("Mr. ", "Ms. ", "Mrs. ", "Dr. ")):
            return name  # Already has English honorific
        parts = [p for p in name.split() if p]
        return f"Mr. {parts[0]}" if parts else name


def _build_address(name: Optional[str], language_style: str = "english") -> str:
    """Return the appropriate respectful address for the user (legacy wrapper).
    
    Delegates to format_name() for consistency.
    """
    # Map language_style to language code for format_name
    lang_map = {
        "telugu": "te",
        "hindi": "hi",
        "english": "en",
        "te": "te",
        "hi": "hi",
        "en": "en",
    }
    lang_code = lang_map.get(language_style, "en")
    return format_name(name, lang_code)


def _name_tag(memory: ConversationMemory) -> str:
    """Convenience wrapper: returns the address string from a memory object."""
    return _build_address(memory.profile.name, memory.language_style)


def _followup(addr: str, question: str) -> str:
    """Format a follow-up question prefixed with the user's address.

    e.g. _followup("Ramesh garu", "are you planning to stay in the hostel?")
         → "Ramesh garu, are you planning to stay in the hostel?"
    """
    if addr:
        return f"{addr}, {question}"
    return question.capitalize()


def _ack_line(language: str, ack: str, addr: str = "") -> str:
    """Build a short acknowledgment line with optional respectful name."""
    if not ack:
        return addr or ""
    if addr:
        return f"{ack}, {addr}."
    return f"{ack}."


# ---------------------------------------------------------------------------
# Conversational Flow Helpers
# ---------------------------------------------------------------------------

def get_human_acknowledgment(language: str = "english") -> str:
    """Get natural acknowledgment based on language.
    
    Args:
        language: Language code ("te", "en", "hi")
    
    Returns:
        Acknowledgment phrase in target language
    """
    lang = (language or "en").lower()
    
    if lang in ("te", "telugu"):
        acknowledgments = [
            "చాలా మంచి ప్రశ్న",
            "సరే",
            "బాగుంది",
            "అర్థమైంది",
        ]
    elif lang in ("hi", "hindi"):
        acknowledgments = [
            "बहुत अच्छा सवाल",
            "ठीक है",
            "अच्छा",
            "समझा",
        ]
    else:  # English
        acknowledgments = [
            "Great question",
            "Sure",
            "Okay",
            "Alright",
        ]
    
    import random
    return random.choice(acknowledgments)


def get_contextual_followup(intent: str, language: str = "english", name: Optional[str] = None) -> str:
    """Get intelligent follow-up question based on intent and context.
    
    Args:
        intent: User intent (courses, fees, scholarships, etc.)
        language: Language code ("te", "en", "hi")
        name: User's name for personalization
    
    Returns:
        Context-aware follow-up question
    """
    lang = (language or "en").lower()
    addr = format_name(name, lang) if name else ""
    
    followups = {
        "courses": {
            "te": "మీ ఆసక్తికి సరిపోయే స్పెషలైజేషన్‌లు కూడా తెలుసుకోవాలా?",
            "hi": "क्या आप अपनी रुचि के हिसाब से स्पेशलाइजेशन विकल्प भी जानना चाहेंगे?",
            "en": "Would you like me to suggest specializations based on your interest area?"
        },
        "fees": {
            "te": "స్కాలర్షిప్‌ల గురించి కూడా చెప్పాలా?",
            "hi": "क्या आप छात्रवृत्तियों के बारे में जानना चाहते हैं?",
            "en": "Would you like to know about scholarships available?"
        },
        "scholarships": {
            "te": "మీ అర్హత చెక్ చేయాలా? మీ ర్యాంక్ చెబితే నేను అంచనా చెప్పగలను.",
            "hi": "क्या हम आपकी योग्यता की जांच कर सकते हैं?",
            "en": "Would you like to check your eligibility for any specific scholarship?"
        },
        "hostel": {
            "te": "హాస్టల్ కిందకి ఇతర సదుపాయాల గురించి తెలుసుకోవాలా?",
            "hi": "क्या आप छात्रावास की सुविधाओं के बारे में और जानना चाहते हैं?",
            "en": "Would you like to know more about hostel facilities?"
        },
        "placements": {
            "te": "ప్లేస్‌మెంట్స్‌లో కంపెనీలు, ప్యాకేజ్ రేంజ్ గురించి కూడా వివరాలు చెప్పాలా?",
            "hi": "क्या आप प्लेसमेंट में कंपनियों और सैलरी पैकेज रेंज के बारे में भी जानना चाहेंगे?",
            "en": "Would you like details on recruiter companies and expected salary ranges as well?"
        },
        "admission": {
            "te": "ఆపెన్‌డ్ కోసం అవసరమైన డాక్యుమెంట్‌ల గురించి చెప్పాలా?",
            "hi": "क्या मैं प्रवेश के लिए आवश्यक दस्तावेजों के बारे में बताऊं?",
            "en": "Would you like to know about the documents needed for admission?"
        },
    }
    
    lang_key = "te" if lang in ("te", "telugu") else ("hi" if lang in ("hi", "hindi") else "en")
    followup_text = followups.get(intent, followups.get("admission", {})).get(lang_key, followups["admission"]["en"])
    
    if addr and lang_key == "te":
        return f"{addr}, {followup_text}"
    elif addr and lang_key == "en":
        return f"{addr}, {followup_text}"
    elif addr:
        return f"{addr}, {followup_text}"
    return followup_text


def convert_stats_to_narrative(
    stats: Dict[str, Any],
    language: str = "english",
    context: str = "",
    name: Optional[str] = None,
) -> str:
    """Convert statistical data into natural, spoken narrative.
    
    Args:
        stats: Dictionary with numeric data (e.g., {"top": 75, "middle": 50, "bottom": 25})
        language: Language code ("te", "en", "hi")
        context: Context for stats (e.g., "scholarship", "placement")
    
    Returns:
        Natural narrative explanation of statistics
    """
    lang = (language or "en").lower()
    
    if context.lower() == "scholarship":
        addr = format_name(name, lang) if name else ""
        if lang in ("te", "telugu"):
            top = stats.get("top", 75)
            mid = stats.get("mid", 50)
            low = stats.get("low", 25)
            base = stats.get("base", 10)
            open_line = f"బాగుంది {addr}. " if addr else "బాగుంది. "
            return (
                f"{open_line}విజ్ఞాన్ యూనివర్సిటీలో మెరిట్ ఆధారంగా స్కాలర్షిప్‌లు ఇస్తారు. "
                f"మీ ర్యాంక్ బాగా ఉంటే సుమారు {top}% వరకు లభించే అవకాశం ఉంటుంది. "
                f"మధ్యస్థ ర్యాంక్ ఉన్నవారికి సాధారణంగా {mid}% లేదా {low}% వరకు వస్తుంది, కొంతమందికి {base}% స్థాయిలో కూడా లభిస్తుంది. "
                "ఈ సహాయం సాధారణంగా నాలుగు సంవత్సరాలు కొనసాగుతుంది, కానీ ప్రతి సంవత్సరం మంచి అకడమిక్ పనితీరు కొనసాగించాలి."
            )
        elif lang in ("hi", "hindi"):
            top = stats.get("top", 75)
            mid = stats.get("mid", 50)
            low = stats.get("low", 25)
            base = stats.get("base", 10)
            open_line = f"बहुत अच्छा, {addr}. " if addr else "बहुत अच्छा. "
            return (
                f"{open_line}विज्ञान विश्वविद्यालय मेरिट के आधार पर छात्रवृत्ति देता है। "
                f"रैंक बेहतर होने पर लगभग {top}% तक मिलने की संभावना रहती है। "
                f"मध्यम रैंक पर अक्सर {mid}% या {low}% मिल सकता है, और कुछ मामलों में {base}% भी मिलता है। "
                "यह सहायता आमतौर पर चार साल तक जारी रह सकती है, बशर्ते आपका अकादमिक प्रदर्शन अच्छा बना रहे।"
            )
        else:  # English
            top = stats.get("top", 75)
            mid = stats.get("mid", 50)
            low = stats.get("low", 25)
            base = stats.get("base", 10)
            open_line = f"Great, {addr}. " if addr else "Great. "
            return (
                f"{open_line}Vignan offers merit-based scholarships in slabs. "
                f"With a strong rank, you may get up to about {top}%. "
                f"For mid-range ranks, it is usually around {mid}% or {low}%, and in some cases around {base}%. "
                "This support can continue for four years if you maintain good academic performance."
            )
    
    # Default: just return stringified stats
    return str(stats)


def format_response_for_tts(response: str, max_sentences: int = 4, language: str = "english") -> str:
    """Optimize response for text-to-speech delivery.
    
    - Keeps responses concise (2-4 sentences max per chunk)
    - Adds natural pauses using punctuation
    - Removes table-like formatting
    - Ensures natural pacing for audio
    
    Args:
        response: Full response text
        max_sentences: Maximum sentences per chunk (default 4)
        language: Language code for punctuation rules
    
    Returns:
        Optimized response for TTS
    """
    if not response:
        return ""

    # Keep speech natural and brief for TTS playback.
    max_sentences = max(3, min(max_sentences, 5))
    response = re.sub(r"\s+", " ", response).strip()
    response = response.replace(", ", "... ")
    
    # Split by sentences, but preserve structure
    sentences = re.split(r'(?<=[.!?])\s+', response)
    
    # Rebuild in chunks, respecting max_sentences
    chunks = []
    current_chunk = []
    
    for sentence in sentences:
        if not sentence.strip():
            continue
        current_chunk.append(sentence)
        if len(current_chunk) >= max_sentences:
            chunks.append(" ".join(current_chunk))
            current_chunk = []
    
    if current_chunk:
        chunks.append(" ".join(current_chunk))
    
    # Keep only one short chunk of 3-5 sentences.
    result = "\n".join(chunks[:1])
    
    # Remove any table-like formatting
    result = re.sub(r'\|\s*', '', result)  # Remove table pipes
    result = re.sub(r'(?:---+)+', '', result)  # Remove table separators
    
    return result.strip()


# ---------------------------------------------------------------------------
# Main Response Generator
# ---------------------------------------------------------------------------

class ResponseGenerator:
    """Generates counsellor-style responses from retrieval results and memory."""

    def generate(
        self,
        intent: str,
        retrieval: Dict[str, Any],
        memory: ConversationMemory,
        user_text: str = "",
    ) -> str:
        """Entry point — dispatch to the right generator method."""
        handler = getattr(self, f"_respond_{intent}", self._respond_general)
        return handler(retrieval, memory, user_text)

    # ------------------------------------------------------------------
    # Per-intent response builders
    # ------------------------------------------------------------------

    def _respond_greeting(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        try:
            print("[SOURCE USED] → HARDCODED (greeting)")
        except UnicodeEncodeError:
            print("[SOURCE USED] -> HARDCODED (greeting)")
        if not memory.greeted:
            memory.greeted = True
            return (
                "Hello! Welcome to Vignan University Counselling Support.\n\n"
                "I'm here to guide you through admissions, courses, fees, hostel, "
                "placements, and any other questions you may have.\n\n"
                "May I know your name please?"
            )
        if addr:
            return (
                f"Hello again, {addr}! How can I help you today?\n"
                f"{addr}, feel free to ask about admissions, fees, hostel, courses, or placements."
            )
        return (
            "Hello again! How can I help you today?\n"
            "Feel free to ask about admissions, fees, hostel, courses, or placements."
        )

    def _respond_admission(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        lang = memory.language_style or "english"
        content, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=450,
            intent="admission",
        )
        
        ack = get_human_acknowledgment(lang)
        ack_line = _ack_line(lang, ack, addr)
        
        if content:
            formatted = format_response_for_tts(f"{ack_line} {content}")
            followup_q = get_contextual_followup("admission", lang, memory.profile.name)
            return formatted + "\n\n" + followup_q
        
        if lang in ("telugu", "te"):
            base = (
                f"{ack_line} విజ్ఞాన్ ఎంటీ-ఎస్సీ నుండి ఆన్‌లైన్ నుండి విద్యార్థులను "
                f"V-SAT, JEE Main, EAPCET, లేదా ఇంటర్‌మీడియట్ మార్కుల ద్వారా ఆపెన్‌డ్ చేస్తుంది."
            )
        elif lang in ("hindi", "hi"):
            base = (
                f"{ack_line} विज्ञान विश्वविद्यालय V-SAT, JEE Main, EAPCET, या इंटरमीडिएट अंकों के आधार पर "
                f"विभिन्न पृष्ठभूमि से छात्रों को प्रवेश देता है।"
            )
        else:
            base = (
                f"{ack_line} You can apply to Vignan through V-SAT, JEE Main, EAPCET scores, "
                "or your intermediate marks. Applications are accepted from all backgrounds."
            )
        
        return base + "\n\n" + _followup(addr, "Do you have any specific course in mind?")


    def _respond_courses(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        lang = memory.language_style or "english"
        stream = memory.profile.intermediate_stream
        interest = memory.profile.interests
        ack = get_human_acknowledgment(lang)
        ack_line = _ack_line(lang, ack, addr)

        if stream and interest:
            courses = _get_courses(stream, interest)
            course_list = ", ".join(courses[:4])
            if lang in ("telugu", "te"):
                response = (
                    f"{ack_line} మీ {stream} నేపథ్యం మరియు {interest} లో ఆసక్తిని బట్టి, "
                    f"విజ్ఞానంలో {course_list} చదువుకోవాలని సలహా ఇస్తున్నాను. "
                    "వీన్నన్నీ బాగా ప్లేస్‌మెంట్‌లు కలవు."
                )
            elif lang in ("hindi", "hi"):
                response = (
                    f"{ack_line} आपकी {stream} पृष्ठभूमि और {interest} में रुचि के आधार पर, "
                    f"मैं विज्ञान में {course_list} सुझाता हूं। "
                    "ये सभी कोर्स बहुत अच्छी प्लेसमेंट रिकॉर्ड रखते हैं।"
                )
            else:
                response = (
                    f"{ack_line} Based on your {stream} background and interest in {interest}, "
                    f"I'd suggest {course_list} at Vignan. "
                    "All have strong placement records and excellent facilities."
                )
            formatted = format_response_for_tts(response)
            followup_q = get_contextual_followup("courses", lang, memory.profile.name)
            return formatted + "\n\n" + followup_q

        content, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=400,
            intent="courses",
        )

        if content:
            base = f"{ack_line} {content}"
        else:
            base = f"{ack_line} Vignan offers B.Tech in CSE, ECE, EEE, Mechanical, Civil, and specialisations like AIML, Data Science, and Cybersecurity."

        if not memory.collected_stream:
            return base + "\n\n" + _followup(addr, "what subjects did you study in intermediate? That will help me suggest the right course.")
        if not memory.collected_interest:
            return base + f"\n\n" + _followup(addr, f"with a {stream} background, do you prefer software, core, or management roles?")
        
        return base + "\n\n" + _followup(addr, "would you like to know about fees or admission next?")

    def _respond_fees(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        lang = memory.language_style or "english"
        structured = retrieval.get("structured_numeric")
        numeric = bool(retrieval.get("is_numeric_query"))

        content, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=450,
            intent="fees",
        )
        
        ack = get_human_acknowledgment(lang)
        ack_line = _ack_line(lang, ack, addr)

        if numeric:
            explanation = _strip_numeric_content(content) if content else ""
            if structured:
                amount_line = _structured_amount_sentence(structured, user_text, memory.language_style)
                formatted = format_response_for_tts(f"{ack_line} {amount_line}")
                if explanation:
                    formatted += f"\n\n{explanation}"
                followup_q = get_contextual_followup("fees", lang, memory.profile.name)
                return formatted + "\n\n" + followup_q

            return (
                f"{ack_line} I don't have the exact fee available right now. "
                "If you mention the course name (CSE, ECE, AIML) and fee type, I can check the official sheet for you.\n\n"
                + _followup(addr, "which course fee would you like to know?")
            )

        if content:
            formatted = format_response_for_tts(f"{ack_line} {content}")
            followup_q = get_contextual_followup("fees", lang, memory.profile.name)
            return formatted + "\n\n" + followup_q

        return (
            f"{ack_line} Fees vary by branch and category. "
            "If you ask for a specific course like CSE or ECE, I can share the verified amount from the official fee sheet.\n\n"
            + _followup(addr, "which course fee would you like to know?")
        )

    def _respond_hostel(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        structured = retrieval.get("structured_numeric")
        numeric = bool(retrieval.get("is_numeric_query"))

        content, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=450,
            intent="hostel",
        )

        memory.set_hostel(True)

        if numeric:
            explanation = _strip_numeric_content(content) if content else ""
            if structured:
                amount_line = _structured_amount_sentence(structured, user_text, memory.language_style)
                if explanation:
                    return amount_line + "\n\n" + explanation + "\n\n" + _followup(addr, "are you planning to stay in the hostel?")
                return amount_line + "\n\n" + _followup(addr, "are you planning to stay in the hostel?")

            return (
                "I don't have the exact amount available right now. "
                "If you tell me AC or Non-AC and the year (1st/2nd/3rd/4th), I can check the official hostel fee sheet.\n\n"
                + (_strip_numeric_content(content) + "\n\n" if content else "")
                + _followup(addr, "are you looking for AC or Non-AC hostel?")
            )

        if content:
            return content + "\n\n" + _followup(addr, "are you planning to stay in the hostel?")
        return (
            "Vignan has separate hostels for boys and girls with facilities like security, Wi-Fi, and mess. "
            "If you ask for hostel fees (AC/Non-AC + year), I can share the verified amount from the official sheet.\n\n"
            + _followup(addr, "are you planning to stay in the hostel?")
        )

    def _respond_labs(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        content, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=400,
            intent="labs",
        )

        if content:
            return content + "\n\n" + _followup(addr, "would you like to know more about research opportunities or campus facilities?")
        return (
            "Vignan has well-equipped labs for all branches including CSE, ECE, Mechanical, and Civil. "
            "They also have dedicated research centres and innovation hubs.\n\n"
            + _followup(addr, "would you like to know about any specific lab or facility?")
        )

    def _respond_placements(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        structured = retrieval.get("structured_numeric")
        numeric = bool(retrieval.get("is_numeric_query"))
        content, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=450,
            intent="placements",
        )
        lang = memory.language_style or "english"
        ack = get_human_acknowledgment(lang)
        ack_line = _ack_line(lang, ack, addr)
        
        if numeric:
            explanation = _strip_numeric_content(content) if content else ""
            if structured:
                amount_line = _structured_amount_sentence(structured, user_text, memory.language_style)
                if explanation:
                    formatted = format_response_for_tts(f"{ack_line} {amount_line}")
                    formatted += f"\n\n{explanation}"
                    followup_q = get_contextual_followup("placements", lang, memory.profile.name)
                    return formatted + "\n\n" + followup_q
                formatted = format_response_for_tts(f"{ack_line} {amount_line}")
                followup_q = get_contextual_followup("placements", lang, memory.profile.name)
                return formatted + "\n\n" + followup_q
            return (
                f"{ack_line} I don't have the exact amount available right now. "
                "I can still explain the placement process and recruiters, and you can confirm the latest package figures with the placement cell.\n\n"
                + (explanation + "\n\n" if explanation else "")
                + get_contextual_followup("placements", lang, memory.profile.name)
            )

        if content:
            formatted = format_response_for_tts(f"{ack_line} {content}")
            followup_q = get_contextual_followup("placements", lang, memory.profile.name)
            return formatted + "\n\n" + followup_q
        
        return (
            f"{ack_line} Vignan has an active Training & Placement cell with pre-placement training, aptitude practice, and mock interviews. "
            "If you tell me your branch (for example CSE/ECE), I can share the typical recruiters and preparation support.\n\n"
            + _followup(addr, "would you like details for a specific branch or the overall placement percentage?")
        )

    def _respond_scholarships(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        lang = memory.language_style or "english"
        structured = retrieval.get("structured_numeric")
        numeric = bool(retrieval.get("is_numeric_query"))
        content, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=450,
            intent="scholarships",
        )

        # Start with acknowledgment + explanation
        ack = get_human_acknowledgment(lang)
        ack_line = _ack_line(lang, ack, addr)
        
        if numeric:
            explanation = _strip_numeric_content(content) if content else ""
            if structured:
                # Convert stats to natural narrative
                stats_dict = {"top": 75, "mid": 50, "low": 25, "base": 10}
                narrative_stats = convert_stats_to_narrative(
                    stats_dict,
                    lang,
                    "scholarship",
                    memory.profile.name,
                )
                formatted = format_response_for_tts(narrative_stats)
                followup_q = get_contextual_followup("scholarships", lang, memory.profile.name)
                return formatted + "\n\n" + followup_q
            return (
                f"{ack_line} I don't have the exact scholarship amounts available right now. "
                "Eligibility depends on your entrance rank and category.\n\n"
                + _followup(addr, "could you share your entrance exam and rank so I can help better?")
            )

        if content:
            # Keep scholarship responses conversational even when source text is structured.
            if re.search(r"\b\d+%\b|\|", content):
                stats_dict = {"top": 75, "mid": 50, "low": 25, "base": 10}
                formatted = format_response_for_tts(
                    convert_stats_to_narrative(stats_dict, lang, "scholarship", memory.profile.name)
                )
            else:
                formatted = format_response_for_tts(f"{ack_line} {content}")
            followup_q = get_contextual_followup("scholarships", lang, memory.profile.name)
            return formatted + "\n\n" + followup_q
        
        # Narrative explanation of scholarships
        if lang in ("telugu", "te"):
            response = (
                convert_stats_to_narrative(
                    {"top": 75, "mid": 50, "low": 25, "base": 10},
                    lang,
                    "scholarship",
                    memory.profile.name,
                )
            )
        elif lang in ("hindi", "hi"):
            response = (
                convert_stats_to_narrative(
                    {"top": 75, "mid": 50, "low": 25, "base": 10},
                    lang,
                    "scholarship",
                    memory.profile.name,
                )
            )
        else:
            response = (
                convert_stats_to_narrative(
                    {"top": 75, "mid": 50, "low": 25, "base": 10},
                    lang,
                    "scholarship",
                    memory.profile.name,
                )
            )
        
        formatted = format_response_for_tts(response)
        followup_q = get_contextual_followup("scholarships", lang, memory.profile.name)
        return formatted + "\n\n" + followup_q

    def _respond_prospectus(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        content, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=400,
            intent="prospectus",
        )

        if content:
            return content + "\n\n" + _followup(addr, "is there a specific section you'd like me to explain in more detail?")
        return (
            "The Vignan University prospectus covers all programmes, fees, hostel, campus facilities, and placements. "
            "You can download it from the official website.\n\n"
            + _followup(addr, "is there something specific you'd like to know about?")
        )

    def _respond_campus(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        content, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=400,
            intent="campus",
        )

        if content:
            return content + "\n\n" + _followup(addr, "would you like to know about hostel facilities, transport, or sports activities?")
        return (
            "Vignan has a beautiful campus with modern classrooms, labs, a library, sports facilities, and a cafeteria.\n\n"
            + _followup(addr, "would you like to know about hostel or transport options?")
        )

    def _respond_documents(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        content, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=400,
            intent="documents",
        )

        if content:
            return content + "\n\n" + _followup(addr, "keep two photocopies of everything. Need help with anything else?")
        return (
            "For admission at Vignan, you'll need your 10th and 12th mark sheets, transfer certificate, "
            "migration certificate, EAMCET or JEE scorecard, caste certificate (if applicable), and passport-sized photos.\n\n"
            + _followup(addr, "need help with anything else regarding the application?")
        )

    def _respond_contact(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        from knowledge_loader import KnowledgeLoader
        _, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=320,
            intent="contact",
        )
        contact_info = KnowledgeLoader.STATIC_KB.get("contact", "")
        base = contact_info if contact_info else (
            "You can reach the Vignan University admissions office at the main campus, "
            "or contact them through the website at vignan.ac.in. "
            "The team is available Monday to Saturday, 9 AM to 5 PM."
        )
        return base + "\n\n" + _followup(addr, "is there anything else I can help you with?")

    def _respond_farewell(self, retrieval, memory, user_text) -> str:
        addr = _name_tag(memory)
        try:
            print("[SOURCE USED] → HARDCODED (farewell)")
        except UnicodeEncodeError:
            print("[SOURCE USED] -> HARDCODED (farewell)")
        farewell_addr = f"Thank you, {addr}!" if addr else "Thank you!"
        return (
            f"{farewell_addr} It was a pleasure speaking with you. "
            "Wishing you the very best for admissions at Vignan University. "
            "Feel free to reach out anytime if you have more questions!"
        )

    def _respond_general(self, retrieval, memory, user_text) -> str:
        """Fallback: use FAISS result if quality is good, else guide conversation."""
        addr = _name_tag(memory)
        structured = retrieval.get("structured_numeric")
        numeric = bool(retrieval.get("is_numeric_query"))
        content, _ = _resolve_content_source(
            retrieval,
            user_text,
            max_chars=450,
            intent="general",
        )

        if numeric:
            explanation = _strip_numeric_content(content)
            if structured:
                amount_line = _structured_amount_sentence(structured, user_text, memory.language_style)
                if explanation:
                    return amount_line + "\n\n" + explanation + "\n\n" + _followup(addr, "is there anything else you'd like to know?")
                return amount_line + "\n\n" + _followup(addr, "is there anything else you'd like to know?")
            return (
                "I don't have the exact amount available right now. "
                "If you share the course/hostel/transport details, I can try to fetch the verified value from the official fee sheet.\n\n"
                + (explanation + "\n\n" if explanation else "")
                + _followup(addr, "what exact fee or charge would you like to know?")
            )

        if content:
            return (
                content + "\n\n"
                + _followup(addr, "is there anything else you'd like to know about admissions, fees, hostel, or placements?")
            )

        if not memory.collected_stream:
            return (
                "I'm here to help with any questions about Vignan University.\n\n"
                + _followup(addr, "could you tell me what subjects were studied in intermediate?")
            )
        if not memory.collected_interest:
            stream = memory.profile.intermediate_stream
            return (
                f"With a {stream} background, Vignan has some excellent options.\n\n"
                + _followup(addr, "what field is most interesting — software, core engineering, or management?")
            )
        return (
            "I can help with admissions, courses, fees, hostel, placements, or scholarships.\n\n"
            + _followup(addr, "what would you like to know?")
        )

    # ──────────────────────────────────────────────────────────────────────
    # REAL-TIME VOICE INTERRUPTIBILITY: Chunked Response Generation
    # ──────────────────────────────────────────────────────────────────────
    
    def chunk_response(
        self,
        full_response: str,
        max_chunk_chars: int = 320,
    ) -> List[str]:
        """
        Split a full response into 1-2 sentence chunks suitable for real-time voice.
        
        Each chunk:
          • Is 1-2 complete sentences
          • Doesn't exceed max_chunk_chars (~300 chars = ~15 sec at normal speech rate)
          • Ends at a natural boundary (period, question mark, exclamation)
          • Can be independently played and interrupted
        
        Args:
            full_response: Full counsellor response (may contain multiple sentences)
            max_chunk_chars: Maximum characters per chunk (lower = faster interruption)
            
        Returns:
            List of text chunks, each safe for immediate TTS
            
        Algorithm:
          1. Split by double-newline (paragraph boundary)
          2. Within each paragraph, split by sentence boundary (. ? !)
          3. Combine adjacent short sentences up to max_chunk_chars
          4. Each chunk is valid, complete, and independent
        """
        if not full_response:
            return []
        
        chunks: List[str] = []
        
        # Step 1: Split by paragraph breaks
        paragraphs = re.split(r'\n{2,}', full_response.strip())
        
        for para in paragraphs:
            if not para.strip():
                continue
            
            # Step 2: Split by sentence boundaries
            # Matches: sentence-ending punctuation followed by space + capital letter/end
            sentences = re.split(
                r'(?<=[.!?])\s+(?=[A-Z])|(?<=[.!?])$',
                para.strip()
            )
            
            current_chunk = ""
            
            for sentence in sentences:
                sentence = sentence.strip()
                if not sentence:
                    continue
                
                # Ensure sentence ends with punctuation for completeness
                if not sentence.endswith(('.', '!', '?', ':')):
                    sentence += '.'
                
                # Estimate length including current chunk
                test_chunk = (current_chunk + " " + sentence).strip()
                
                if len(test_chunk) <= max_chunk_chars:
                    # Sentence fits in current chunk
                    current_chunk = test_chunk
                else:
                    # Current chunk is full; save it and start new one
                    if current_chunk:
                        chunks.append(current_chunk)
                    current_chunk = sentence
            
            # Add final chunk for this paragraph
            if current_chunk:
                chunks.append(current_chunk)
        
        return chunks if chunks else [full_response[:max_chunk_chars]]
    
    def stream_response(
        self,
        intent: str,
        retrieval: Dict[str, Any],
        memory: ConversationMemory,
        user_text: str = "",
    ) -> Iterator[str]:
        """
        Generator: yield response chunks one at a time.
        
                Useful for sequential TTS streaming:
          • Each yielded chunk is sent to TTS immediately
          • Playback starts while next chunk is generated
        
        Args:
            Same as generate()
            
        Yields:
            Response text chunks (1-2 sentences each)
        """
        # Get full response
        full_response = self.generate(intent, retrieval, memory, user_text)
        
        # Chunk the response
        chunks = self.chunk_response(full_response, max_chunk_chars=320)
        
        # Yield chunks sequentially
        for chunk in chunks:
            yield chunk
            
            # Small delay between chunks to avoid overwhelming TTS queue
            import time
            time.sleep(0.05)



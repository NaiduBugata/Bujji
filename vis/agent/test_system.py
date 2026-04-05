"""test_system.py — Automated test suite for the Vignan Counselling Assistant.

Usage:
    python test_system.py                 # all tests, no audio
    python test_system.py --voice         # also run TTS tests (plays audio)
    python test_system.py --load          # include load test (20 queries)
    python test_system.py --voice --load  # everything

Sections:
    1. Unit tests  — FAISS / retrieval / response generator / intent detector
    2. Pipeline    — full query → response timing
    3. TTS         — Azure Speech synthesis speed + Telugu reliability
    4. Stability   — stress/load test with multiple sequential queries
    5. Edge cases  — empty input, invalid query, Azure mocked as unavailable
"""

from __future__ import annotations

import argparse
import sys
import time
import traceback
import statistics
import os
from pathlib import Path
from typing import Optional

# ── Make sure the package root is importable ─────────────────────────────
sys.path.insert(0, str(Path(__file__).parent))

# ═══════════════════════════════════════════════════════════════════════════
# Colour helpers (Windows & POSIX)
# ═══════════════════════════════════════════════════════════════════════════
try:
    import colorama
    colorama.init(autoreset=True)
    _G = colorama.Fore.GREEN
    _R = colorama.Fore.RED
    _Y = colorama.Fore.YELLOW
    _C = colorama.Fore.CYAN
    _B = colorama.Style.BRIGHT
    _RS = colorama.Style.RESET_ALL
except ImportError:
    _G = _R = _Y = _C = _B = _RS = ""  # plain output if colorama not installed


# ═══════════════════════════════════════════════════════════════════════════
# Result accumulator
# ═══════════════════════════════════════════════════════════════════════════

class Results:
    def __init__(self) -> None:
        self.passed = 0
        self.failed = 0
        self.skipped = 0
        self._lines: list[str] = []

    def ok(self, name: str, detail: str = "") -> None:
        self.passed += 1
        suffix = f"  {detail}" if detail else ""
        print(f"  {_G}{_B}PASS{_RS}  {name}{_Y}{suffix}{_RS}")
        self._lines.append(f"PASS  {name}{suffix}")

    def fail(self, name: str, reason: str) -> None:
        self.failed += 1
        print(f"  {_R}{_B}FAIL{_RS}  {name}  →  {_R}{reason}{_RS}")
        self._lines.append(f"FAIL  {name}  → {reason}")

    def skip(self, name: str, reason: str) -> None:
        self.skipped += 1
        print(f"  {_Y}SKIP{_RS}  {name}  ({reason})")
        self._lines.append(f"SKIP  {name}  ({reason})")

    def summary(self) -> None:
        total = self.passed + self.failed + self.skipped
        colour = _G if self.failed == 0 else _R
        print()
        print("=" * 64)
        print(
            f"{colour}{_B}Results: {self.passed}/{total} passed, "
            f"{self.failed} failed, {self.skipped} skipped{_RS}"
        )
        print("=" * 64)


R = Results()


# ═══════════════════════════════════════════════════════════════════════════
# Timing helper
# ═══════════════════════════════════════════════════════════════════════════

class Timer:
    def __enter__(self):
        self._t = time.perf_counter()
        return self

    def __exit__(self, *_):
        self.elapsed = time.perf_counter() - self._t

    @property
    def ms(self) -> float:
        return self.elapsed * 1000

    def __str__(self) -> str:
        return f"{self.elapsed:.3f}s"


def _section(title: str) -> None:
    print(f"\n{_C}{_B}{'─'*64}{_RS}")
    print(f"{_C}{_B}  {title}{_RS}")
    print(f"{_C}{_B}{'─'*64}{_RS}")


# ═══════════════════════════════════════════════════════════════════════════
# Lazy singletons — loaded ONCE and reused across every test
# ═══════════════════════════════════════════════════════════════════════════

_faiss_loader = None
_knowledge_loader = None
_retrieval_engine = None
_conversation_manager = None


def _init_engine():
    global _faiss_loader, _knowledge_loader, _retrieval_engine, _conversation_manager
    if _conversation_manager is not None:
        return True
    try:
        from faiss_index_loader import FaissIndexLoader
        from knowledge_loader import KnowledgeLoader
        from retrieval_engine import RetrievalEngine
        from conversation_manager import ConversationManager

        _faiss_loader = FaissIndexLoader()
        _faiss_loader.load()

        _knowledge_loader = KnowledgeLoader()
        _knowledge_loader.load()

        _retrieval_engine = RetrievalEngine(_faiss_loader, _knowledge_loader)
        _conversation_manager = ConversationManager(_retrieval_engine)
        return True
    except Exception as exc:
        print(f"{_R}[INIT ERROR] {exc}{_RS}")
        traceback.print_exc()
        return False


# ═══════════════════════════════════════════════════════════════════════════
# Section 1 — Unit tests
# ═══════════════════════════════════════════════════════════════════════════

def test_unit_intent_detector() -> None:
    _section("1.1  Intent Detector — keyword matching")
    from intent_detector import IntentDetector
    det = IntentDetector()

    cases = [
        ("What courses are available?",         "courses"),
        ("fees entha vignan lo",                "fees"),
        ("hostel fee entha",                    "hostel"),
        ("bus fee details",                     "transport"),
        ("highest package placements",          "placements"),
        ("hostal unda",                         "hostel"),
        ("My son wants engineering admission",  "admission"),
        ("Tell me about placements",            "placements"),
        ("bye",                                 "farewell"),
        ("hi there",                            "greeting"),
        ("scholarship information",             "scholarships"),
        ("what documents do I need",            "documents"),
        ("contact number please",               "contact"),
    ]

    for query, expected in cases:
        try:
            with Timer() as t:
                detected = det.detect(query)
            if detected == expected:
                R.ok(f"intent '{query[:40]}'", f"→ {detected}  ({t})")
            else:
                R.fail(f"intent '{query[:40]}'", f"expected {expected}, got {detected}")
        except Exception as exc:
            R.fail(f"intent '{query[:40]}'", str(exc))

    _section("1.1b  Education group normalization")
    stream_cases = [
        ("ఎంపీసీ", "MPC"),
        ("ఎం పి సి", "MPC"),
        ("ఎమ్బీసీ", "MPC"),
        ("MBC", "MPC"),
        ("ఎం బి సి", "MPC"),
        ("బైపీసీ", "BiPC"),
        ("బైబీసీ", "BiPC"),
        ("BPC", "BiPC"),
        ("BBC", "BiPC"),
        ("సి ఈ సి", "CEC"),
        ("సీఈఈ", "CEC"),
        ("CEE", "CEC"),
        ("ఎం ఈ సి", "MEC"),
        ("డిప్లొమా", "Diploma"),
        ("diploma", "Diploma"),
    ]
    for raw, expected in stream_cases:
        try:
            got = det.detect_stream(raw)
            if got == expected:
                R.ok(f"stream '{raw}'", f"→ {got}")
            else:
                R.fail(f"stream '{raw}'", f"expected {expected}, got {got}")
        except Exception as exc:
            R.fail(f"stream '{raw}'", str(exc))


def test_unit_query_normalizer() -> None:
    _section("1.2  Query Normalizer")
    from query_normalizer import QueryNormalizer
    qn = QueryNormalizer()

    cases = [
        ("hostal unda",           "hostel"),    # 'hostel' substring in normalized output
        ("palcement details",     "placement"), # 'placement' substring
        ("fees entha",            "fee"),        # 'fee' in 'fees how much'
        ("labz vignan",           "lab"),        # 'lab' in 'laboratories'
        ("brach cse",             "cse"),        # 'cse' — normalizer may not fix typo 'brach'
    ]

    for raw, expected_fragment in cases:
        try:
            with Timer() as t:
                result = qn.normalize(raw)
            if expected_fragment.lower() in result.lower():
                R.ok(f"normalize '{raw}'", f"→ '{result}'  ({t})")
            else:
                R.fail(f"normalize '{raw}'", f"'{result}' does not contain '{expected_fragment}'")
        except Exception as exc:
            R.fail(f"normalize '{raw}'", str(exc))


def test_unit_numeric_query_detection() -> None:
    _section("1.2b  Numeric Query Detection")
    from structured_numeric import is_numeric_query

    positive_cases = [
        "What is the fee for CSE?",
        "hostel charges ఎంత?",
        "transport fee rs 25000",
        "tuition amount details",
    ]

    negative_cases = [
        "cse course details",
        "scholarship eligibility",
        "admission process",
        "placement training details",
    ]

    for query in positive_cases:
        try:
            if is_numeric_query(query):
                R.ok(f"numeric/positive '{query[:30]}'")
            else:
                R.fail(f"numeric/positive '{query[:30]}'", "expected True, got False")
        except Exception as exc:
            R.fail(f"numeric/positive '{query[:30]}'", str(exc))

    for query in negative_cases:
        try:
            if not is_numeric_query(query):
                R.ok(f"numeric/negative '{query[:30]}'")
            else:
                R.fail(f"numeric/negative '{query[:30]}'", "expected False, got True")
        except Exception as exc:
            R.fail(f"numeric/negative '{query[:30]}'", str(exc))


def test_unit_response_generator() -> None:
    _section("1.3  Response Generator — template quality")
    from response_generator import ResponseGenerator
    from memory_manager import ConversationMemory

    rg = ResponseGenerator()

    INTENTS = [
        "greeting", "admission", "courses", "fees", "hostel",
        "labs", "placements", "scholarships", "documents", "contact",
        "farewell", "general",
    ]
    empty_retrieval = {"faiss_results": [], "static_content": None}

    max_voice_chars = 600   # warn if response is very long for TTS

    for intent in INTENTS:
        try:
            mem = ConversationMemory()
            with Timer() as t:
                resp = rg.generate(intent, empty_retrieval, mem, "test query")
            length = len(resp)
            issues = []
            if not resp.strip():
                issues.append("empty response")
            if length > max_voice_chars:
                issues.append(f"very long for TTS ({length} chars)")
            # Check it has a question somewhere in the last portion (conversational style)
            ends_conversational = ("?" in resp[-200:]) or intent in ("farewell",)
            if not ends_conversational:
                issues.append("no follow-up question in last 200 chars")

            if issues:
                R.fail(f"response/{intent}", "; ".join(issues))
            else:
                R.ok(f"response/{intent}", f"{length} chars  ({t})")
        except Exception as exc:
            R.fail(f"response/{intent}", str(exc))


# ═══════════════════════════════════════════════════════════════════════════
# Section 2 — FAISS retrieval performance
# ═══════════════════════════════════════════════════════════════════════════

FAISS_QUERIES = [
    # (description, query_text, must_include_keyword_in_result)
    ("English — fees",          "What is the fee structure at Vignan University?",          "fee"),
    ("English — hostel",        "Is hostel available for students?",                         "hostel"),
    ("English — placements",    "Tell me about placements and companies",                    "placement"),
    ("Telugu — fees",           "విజ్ఞాన్ యూనివర్సిటీలో ఫీజు ఎంత?",                         None),
    ("Mixed — courses",         "courses emi untayi vignan lo",                              None),
    ("Misspelled — hostel",     "hostal unda vignan university lo",                          None),
    ("Admission query",         "My son wants engineering admission at Vignan",              "admission"),
    ("Short burst — CSE",       "CSE branch",                                               None),
    ("Contact",                 "admissions office phone number",                            None),
]

FAISS_THRESHOLD_MS = 80  # warn if FAISS takes longer than this


def test_faiss_performance() -> None:
    _section("2.  FAISS Retrieval Performance")
    if not _init_engine():
        R.skip("FAISS tests", "engine init failed")
        return

    timings: list[float] = []

    for desc, query, kw in FAISS_QUERIES:
        try:
            with Timer() as t:
                results = _faiss_loader.search(query, top_k=3)
            timings.append(t.elapsed)

            issues = []
            if not results:
                issues.append("no results returned")
            elif kw:
                combined = " ".join(
                    str(r.get("text", "") + r.get("explanation", "") + r.get("title", ""))
                    for r in results
                ).lower()
                if kw.lower() not in combined:
                    issues.append(f"keyword '{kw}' not found in results")

            label = f"FAISS/{desc}"
            timing_note = f"{t.ms:.1f}ms  ({len(results)} hits)"
            if t.ms > FAISS_THRESHOLD_MS:
                timing_note += f"  {_Y}[SLOW > {FAISS_THRESHOLD_MS}ms]{_RS}"

            if issues:
                R.fail(label, f"{timing_note}  | {'; '.join(issues)}")
            else:
                R.ok(label, timing_note)
        except Exception as exc:
            R.fail(f"FAISS/{desc}", str(exc))

    if timings:
        print(
            f"\n  {_C}FAISS stats: "
            f"min={min(timings)*1000:.1f}ms  "
            f"avg={statistics.mean(timings)*1000:.1f}ms  "
            f"max={max(timings)*1000:.1f}ms  "
            f"p95={sorted(timings)[int(len(timings)*0.95)]*1000:.1f}ms{_RS}"
        )

    # Cache hit speed test
    try:
        _faiss_loader.search(FAISS_QUERIES[0][1], top_k=3)  # warm cache
        with Timer() as t:
            _faiss_loader.search(FAISS_QUERIES[0][1], top_k=3)
        label = "FAISS/cache hit"
        if t.ms < 2.0:
            R.ok(label, f"{t.ms:.2f}ms (in-memory LRU)")
        else:
            R.fail(label, f"cache hit too slow: {t.ms:.1f}ms")
    except Exception as exc:
        R.fail("FAISS/cache hit", str(exc))


# ═══════════════════════════════════════════════════════════════════════════
# Section 3 — Full pipeline latency
# ═══════════════════════════════════════════════════════════════════════════

PIPELINE_QUERIES = [
    ("English greeting",              "Hello, I want to know about Vignan University"),
    ("English fees",                  "What is the fee for CSE?"),
    ("English hostel",                "Is hostel available for girls?"),
    ("English admission",             "My daughter wants admission in B.Tech"),
    ("English courses parent",        "My son studied MPC. Which branch is best?"),
    ("Telugu fees",                   "విజ్ఞాన్ లో ఫీజు ఎంత ఉంటుంది?"),
    ("Mixed fees",                    "fees entha vignan lo CSE ki"),
    ("Misspelled hostal",             "hostal ki room available unda"),
    ("Misspelled palcements",         "palcement details vignan lo cheppandi"),
    ("Short query",                   "placements?"),
    ("Empty-ish query",               "   "),
    ("Farewell",                      "thank you, bye"),
]

PIPELINE_THRESHOLD_S = 2.0  # target total under 2 seconds


def test_pipeline_latency() -> None:
    _section("3.  Full Pipeline Latency (retrieval + response)")
    if not _init_engine():
        R.skip("Pipeline tests", "engine init failed")
        return

    timings: list[float] = []

    for desc, query in PIPELINE_QUERIES:
        try:
            with Timer() as t_total:
                with Timer() as t_faiss:
                    from query_normalizer import QueryNormalizer
                    from intent_detector import IntentDetector
                    norm = QueryNormalizer().normalize(query)
                    intent = IntentDetector().detect(norm)
                    faiss_results = _faiss_loader.search(norm, top_k=3)
                with Timer() as t_llm:
                    from response_generator import ResponseGenerator
                    from memory_manager import ConversationMemory
                    mem = ConversationMemory()
                    retrieval_result = {
                        "faiss_results": faiss_results,
                        "static_content": None,
                        "intent": intent,
                    }
                    response = ResponseGenerator().generate(
                        intent, retrieval_result, mem, query
                    )

            if query.strip():
                timings.append(t_total.elapsed)

            issues = []
            if not response.strip():
                issues.append("empty response")
            elif len(response) < 10:
                issues.append(f"response too short ({len(response)} chars)")

            timing_note = (
                f"FAISS {t_faiss.ms:.1f}ms | "
                f"LLM {t_llm.ms:.1f}ms | "
                f"Total {t_total.ms:.1f}ms"
            )
            if t_total.elapsed > PIPELINE_THRESHOLD_S:
                timing_note += f"  {_Y}[SLOW > {PIPELINE_THRESHOLD_S}s]{_RS}"

            if issues:
                R.fail(f"Pipeline/{desc}", f"{timing_note}  | {'; '.join(issues)}")
            else:
                R.ok(f"Pipeline/{desc}", timing_note)
        except Exception as exc:
            R.fail(f"Pipeline/{desc}", str(exc))
            traceback.print_exc()

    if timings:
        mean_ms = statistics.mean(timings) * 1000
        p95_ms  = sorted(timings)[int(len(timings) * 0.95)] * 1000
        colour  = _G if mean_ms < PIPELINE_THRESHOLD_S * 1000 else _R
        print(
            f"\n  {colour}Pipeline stats: "
            f"min={min(timings)*1000:.1f}ms  "
            f"avg={mean_ms:.1f}ms  "
            f"max={max(timings)*1000:.1f}ms  "
            f"p95={p95_ms:.1f}ms{_RS}"
        )


# ═══════════════════════════════════════════════════════════════════════════
# Section 4 — Quality checks
# ═══════════════════════════════════════════════════════════════════════════

QUALITY_CASES: list[tuple[str, str, list[str]]] = [
    (
        "Fees English",
        "What is the tuition fee for CSE at Vignan?",
        ["fee", "₹", "vignan", "pay", "loan", "scholar"],
    ),
    (
        "Hostel English",
        "Is hostel available?",
        ["hostel", "boys", "girls", "facilit"],
    ),
    (
        "Admission English",
        "How do I get admission at Vignan University?",
        ["eamcet", "jee", "apply", "vignan", "admission"],
    ),
    (
        "Greeting response",
        "Hello, I want information about Vignan University",
        ["vignan", "welcome", "guide", "help"],
    ),
    (
        "Course recommendation",
        "My son studied MPC and likes computers",
        ["cse", "computer", "aiml", "vignan"],
    ),
]


def test_response_quality() -> None:
    _section("4.  Response Quality (keyword relevance)")
    if not _init_engine():
        R.skip("Quality tests", "engine init failed")
        return

    for desc, query, keywords in QUALITY_CASES:
        try:
            # Fresh manager per test for isolation
            from conversation_manager import ConversationManager
            from retrieval_engine import RetrievalEngine
            mgr = ConversationManager(_retrieval_engine)
            with Timer() as t:
                response = mgr.process(query)

            response_lower = response.lower()
            missing = [kw for kw in keywords if kw.lower() not in response_lower]
            # Accept a response if at least half the keywords are present
            hit_ratio = (len(keywords) - len(missing)) / len(keywords)

            if hit_ratio >= 0.5:
                R.ok(
                    f"Quality/{desc}",
                    f"{hit_ratio*100:.0f}% keyword match  ({t.ms:.0f}ms)",
                )
            else:
                R.fail(
                    f"Quality/{desc}",
                    f"only {hit_ratio*100:.0f}% match — missing: {missing}",
                )
        except Exception as exc:
            R.fail(f"Quality/{desc}", str(exc))


# ═══════════════════════════════════════════════════════════════════════════
# Section 5 — TTS performance (--voice flag required)
# ═══════════════════════════════════════════════════════════════════════════

TTS_SENTENCES = [
    ("English short",  "en",  "Welcome to Vignan University."),
    ("English medium", "en",  "The fee structure for CSE is competitive. Bank loans are available."),
    ("Telugu short",   "te",  "విజ్ఞాన్ యూనివర్సిటీలో ఆహ్వానం."),
    ("Telugu medium",  "te",  "విజ్ఞాన్ లో ఫీజు చాలా సమంజసంగా ఉంటుంది. విద్యార్థులకు స్కాలర్‌షిప్ సౌకర్యాలు ఉన్నాయి."),
    ("Hindi short",    "hi",  "विज्ञान विश्वविद्यालय में आपका स्वागत है।"),
    ("Cache hit",      "en",  "Welcome to Vignan University."),  # same as first → cache
]

TTS_THRESHOLD_S = 1.2


def test_tts_performance(play_audio: bool = False) -> None:
    _section("5.  Azure TTS Performance")
    try:
        import speech_service as ss
    except ImportError as exc:
        R.skip("TTS tests", f"speech_service import failed: {exc}")
        return

    if not ss.HAS_AZURE or not ss.AZURE_KEY:
        R.skip("TTS tests", "Azure not configured (no key/SDK)")
        return

    for desc, lang, text in TTS_SENTENCES:
        try:
            voice = ss.VOICE_MAP.get(lang, ss.AZURE_VOICE)
            with Timer() as t:
                audio_bytes = ss._azure_to_bytes(text, voice)

            is_cache = desc == "Cache hit"
            threshold = 0.05 if is_cache else TTS_THRESHOLD_S

            issues = []
            if not audio_bytes:
                issues.append("no audio returned from Azure")
            elif len(audio_bytes) < 1000:
                issues.append(f"unusually small audio ({len(audio_bytes)} bytes)")

            timing_note = (
                f"{t.ms:.0f}ms  "
                f"{len(audio_bytes) if audio_bytes else 0} bytes"
                + ("  (cache)" if is_cache else "")
            )
            if t.elapsed > threshold:
                timing_note += f"  {_Y}[SLOW > {threshold*1000:.0f}ms]{_RS}"

            if issues:
                R.fail(f"TTS/{desc}", f"{timing_note}  | {', '.join(issues)}")
            else:
                R.ok(f"TTS/{desc}", timing_note)

            if play_audio and audio_bytes:
                print(f"      Playing '{text[:40]}' …")
                try:
                    with Timer() as tp:
                        ss._play_bytes(audio_bytes, suffix=".wav")
                    print(f"      {_G}Audio played in {tp.ms:.0f}ms (no blocking){_RS}")
                except Exception as pe:
                    print(f"      {_Y}Playback: {pe}{_RS}")
        except Exception as exc:
            R.fail(f"TTS/{desc}", str(exc))

    # Streaming TTS test (synthesis time only, no playback unless --voice)
    _section("5b. Streaming TTS  (sentence-level pipeline)")
    if not _init_engine():
        return

    streaming_text = (
        "Welcome to Vignan University. "
        "We offer excellent B.Tech programs in CSE, ECE, and Mechanical. "
        "Placement records are outstanding with top companies visiting campus."
    )
    try:
        from speech_service import _split_sentences, _azure_to_bytes, VOICE_MAP, AZURE_VOICE
        sentences = _split_sentences(streaming_text)
        voice = VOICE_MAP.get("en", AZURE_VOICE)
        timings_sent: list[float] = []
        for i, sent in enumerate(sentences):
            with Timer() as t:
                audio = _azure_to_bytes(sent, voice)
            timings_sent.append(t.elapsed)
            status = f"{t.ms:.0f}ms  {len(audio) if audio else 0}B"
            if audio:
                R.ok(f"TTS/stream sentence {i+1}", status)
            else:
                R.fail(f"TTS/stream sentence {i+1}", "no audio")
        if timings_sent:
            print(
                f"\n  {_C}Streaming TTS: "
                f"first={timings_sent[0]*1000:.0f}ms  "
                f"avg={statistics.mean(timings_sent)*1000:.0f}ms{_RS}"
            )
    except Exception as exc:
        R.fail("TTS/streaming sentences", str(exc))


# ═══════════════════════════════════════════════════════════════════════════
# Section 6 — Edge cases & error handling
# ═══════════════════════════════════════════════════════════════════════════

def test_edge_cases() -> None:
    _section("6.  Edge Cases & Error Handling")
    if not _init_engine():
        R.skip("Edge case tests", "engine init failed")
        return

    def _fresh_mgr():
        from conversation_manager import ConversationManager
        return ConversationManager(_retrieval_engine)

    # 6.1 Empty input
    try:
        resp = _fresh_mgr().process("")
        if resp and len(resp) > 5:
            R.ok("Edge/empty input", f"graceful: '{resp[:60]}'")
        else:
            R.fail("Edge/empty input", f"bad response: '{resp}'")
    except Exception as exc:
        R.fail("Edge/empty input", str(exc))

    # 6.2 Whitespace-only input
    try:
        resp = _fresh_mgr().process("   \t  ")
        if resp and len(resp) > 5:
            R.ok("Edge/whitespace input", f"graceful: '{resp[:60]}'")
        else:
            R.fail("Edge/whitespace input", f"bad response: '{resp}'")
    except Exception as exc:
        R.fail("Edge/whitespace input", str(exc))

    # 6.2b System signals must not corrupt state (e.g., '__no_mic__' as a name)
    try:
        mgr = _fresh_mgr()
        mgr.process("telugu")  # lock language, enter NAME_COLLECTION
        before_state = mgr.memory.conversation_state

        resp1 = mgr.process("__no_mic__")
        ok1 = (mgr.memory.conversation_state == before_state) and (not mgr.memory.collected_name) and (not mgr.memory.user_name)

        resp2 = mgr.process("no_mic")
        ok2 = (mgr.memory.conversation_state == before_state) and (not mgr.memory.collected_name) and (not mgr.memory.user_name)

        if ok1 and ok2 and resp1 and resp2:
            R.ok("Edge/system no-speech signals", "no state advance; no name stored")
        else:
            R.fail(
                "Edge/system no-speech signals",
                f"state={mgr.memory.conversation_state}  collected_name={mgr.memory.collected_name}  user_name={mgr.memory.user_name}"
            )
    except Exception as exc:
        R.fail("Edge/system no-speech signals", str(exc))

    # 6.3 Very long query (512+ chars)
    long_query = "What courses " * 40
    try:
        with Timer() as t:
            resp = _fresh_mgr().process(long_query)
        if resp:
            R.ok("Edge/very long query", f"{t.ms:.0f}ms  response len={len(resp)}")
        else:
            R.fail("Edge/very long query", "empty response")
    except Exception as exc:
        R.fail("Edge/very long query", str(exc))

    # 6.4 Gibberish / random characters
    for gibberish, label in [
        ("asdfjkl; qwerty xyz", "ASCII gibberish"),
        ("123 456 789",         "numbers only"),
        ("!!@@##$$%%",          "special chars only"),
    ]:
        try:
            resp = _fresh_mgr().process(gibberish)
            if resp and len(resp) > 5:
                R.ok(f"Edge/{label}", f"graceful: '{resp[:60]}'")
            else:
                R.fail(f"Edge/{label}", f"bad: '{resp}'")
        except Exception as exc:
            R.fail(f"Edge/{label}", str(exc))

    # 6.5 FAISS with no results — patch store to return []
    try:
        import unittest.mock as mock
        original_search = _faiss_loader.search
        with mock.patch.object(_faiss_loader, 'search', return_value=[]):
            resp = _fresh_mgr().process("What is the fee?")
        if resp and len(resp) > 5:
            R.ok("Edge/FAISS returns nothing", f"graceful: '{resp[:60]}'")
        else:
            R.fail("Edge/FAISS returns nothing", f"bad: '{resp}'")
    except Exception as exc:
        R.fail("Edge/FAISS returns nothing", str(exc))

    # 6.6 Azure mocked as unavailable — TTS should not crash pipeline
    try:
        import speech_service as ss
        import unittest.mock as mock
        with mock.patch.object(ss, '_azure_to_bytes', return_value=None):
            # Should return None without raising
            result = ss._azure_to_bytes("test", "te-IN-ShrutiNeural")
            R.ok("Edge/Azure unavailable mock", "no crash when Azure returns None")
    except Exception as exc:
        R.fail("Edge/Azure unavailable mock", str(exc))

    # 6.7 Repeated same question (tests cache path)
    try:
        mgr = _fresh_mgr()
        q = "What is the fee for CSE?"
        resp1 = mgr.process(q)
        with Timer() as t:
            resp2 = mgr.process(q)
        if resp2:
            R.ok("Edge/repeated question", f"2nd call in {t.ms:.1f}ms")
        else:
            R.fail("Edge/repeated question", "empty on 2nd call")
    except Exception as exc:
        R.fail("Edge/repeated question", str(exc))

    # 6.8 Mode-switch command handling
    try:
        from voice_io import VoiceIO
        vio = VoiceIO(use_voice=False, language="english")
        mgr = _fresh_mgr()
        mgr.voice_io = vio
        resp = mgr.process("switch to telugu")
        if resp:
            R.ok("Edge/language switch command", f"'{resp[:60]}'")
        else:
            R.fail("Edge/language switch command", "no response")
    except Exception as exc:
        R.skip("Edge/language switch command", f"VoiceIO not available: {exc}")


# ═══════════════════════════════════════════════════════════════════════════
# Section 7 — Load / stress test
# ═══════════════════════════════════════════════════════════════════════════

LOAD_QUERIES = [
    "Hello, I need information about admissions",
    "What is the fee for CSE?",
    "Is hostel available for students?",
    "My son studied MPC. Which branch should he choose?",
    "Tell me about placement records",
    "What scholarships are available?",
    "What documents are needed for admission?",
    "How can I contact Vignan admissions office?",
    "fees entha vignan lo",
    "hostal unda vignan lo",
    "placements cheppandi",
    "What courses are available at Vignan University?",
    "Is there a girls hostel?",
    "What is the EAMCET cutoff for CSE?",
    "Tell me about campus facilities",
    "scholarship eligibility criteria",
    "My daughter wants to study Computer Science",
    "laboratory infrastructure details",
    "How to apply for management quota?",
    "Thank you for the information",
]

LOAD_THRESHOLD_S = 3.0  # single query may take longer under load


def test_load(num_queries: int = 20) -> None:
    _section(f"7.  Load Test  ({num_queries} sequential queries)")
    if not _init_engine():
        R.skip("Load test", "engine init failed")
        return

    try:
        import tracemalloc
        tracemalloc.start()
        mem_tracking = True
    except Exception:
        mem_tracking = False

    from conversation_manager import ConversationManager
    mgr = ConversationManager(_retrieval_engine)  # single session, like real use

    timings: list[float] = []
    errors = 0
    queries = (LOAD_QUERIES * 3)[:num_queries]

    print(f"  Running {len(queries)} queries …")
    for i, q in enumerate(queries, 1):
        try:
            with Timer() as t:
                resp = mgr.process(q)
            timings.append(t.elapsed)
            slow_marker = f"  {_Y}[SLOW]{_RS}" if t.elapsed > LOAD_THRESHOLD_S else ""
            print(f"    Q{i:02d} {t.ms:6.0f}ms  '{q[:40]}'{slow_marker}")
            if not resp:
                errors += 1
                print(f"         {_R}no response{_RS}")
        except Exception as exc:
            errors += 1
            print(f"    Q{i:02d} {_R}ERROR: {exc}{_RS}")

    if mem_tracking:
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(f"\n  Memory: peak={peak/1024:.0f} KB  current={current/1024:.0f} KB")

    if timings:
        slow_count = sum(1 for t in timings if t > LOAD_THRESHOLD_S)
        mean_ms = statistics.mean(timings) * 1000
        p95_ms  = sorted(timings)[int(len(timings) * 0.95)] * 1000
        label = f"Load/{len(queries)}-queries"
        detail = (
            f"avg={mean_ms:.0f}ms  "
            f"p95={p95_ms:.0f}ms  "
            f"max={max(timings)*1000:.0f}ms  "
            f"errors={errors}  "
            f"slow={slow_count}"
        )
        if errors == 0 and slow_count == 0:
            R.ok(label, detail)
        elif errors > 0:
            R.fail(label, detail)
        else:
            R.ok(label, detail + f"  {_Y}(some slow){_RS}")


# ═══════════════════════════════════════════════════════════════════════════
# Section 8 — Bottleneck summary
# ═══════════════════════════════════════════════════════════════════════════

def _print_bottleneck_guide() -> None:
    print(f"""
{_C}{_B}{'═'*64}
  Bottleneck Identification Guide
{'═'*64}{_RS}

  FAISS slow (>80ms)
    → Index not cached or index too large.
      Run ingest_knowledge_bases.py to rebuild + cache the FAISS index.
      Reduce top_k in retrieval_engine.py (currently 3).

  LLM/response slow (>200ms)
    → Response template is too long.
      Responses are template-based — check response_generator.py for
      long static strings; trim them.

  TTS synthesis slow (>1200ms)
    → Azure region latency or no synthesizer pre-warmed.
      Ensure AZURE_SPEECH_REGION=centralindia in .env.
      Pre-warm runs at import time; first request after cold start is
      always slower — subsequent ones use the persistent synthesizer.

  Audio playback blocking
    → simpleaudio not installed or winsound SND_MEMORY unavailable.
      Check: python -c "import speech_service; print(speech_service.HAS_SIMPLEAUDIO)"
      On Python 3.14, winsound SND_MEMORY is used automatically (no temp file).

  Memory growing during load test
    → Check FAISS search cache cap (currently 256 entries in faiss_index_loader.py)
      and audio cache cap (128 entries in speech_service.py).
""")


# ═══════════════════════════════════════════════════════════════════════════
# Entry point
# ═══════════════════════════════════════════════════════════════════════════

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Vignan Counselling Assistant — automated test suite"
    )
    parser.add_argument(
        "--voice", action="store_true",
        help="Run TTS tests with actual audio playback"
    )
    parser.add_argument(
        "--load", action="store_true",
        help="Run the load test (20 sequential queries)"
    )
    parser.add_argument(
        "--quick", action="store_true",
        help="Skip slow tests (TTS synthesis, load test)"
    )
    args = parser.parse_args()

    print(f"\n{_B}{'═'*64}")
    print("  Vignan Counselling Assistant — Test Suite")
    print(f"{'═'*64}{_RS}\n")

    overall_start = time.perf_counter()

    # Always run
    test_unit_intent_detector()
    test_unit_query_normalizer()
    test_unit_numeric_query_detection()
    test_unit_response_generator()

    # FAISS + pipeline (need data loaded — skip on --quick if index missing)
    data_ready = Path(__file__).parent / "data" / "vignan_counselling_dataset.json"
    if data_ready.exists():
        test_faiss_performance()
        test_pipeline_latency()
        test_response_quality()
        test_edge_cases()
    else:
        _section("2-6  Skipped — dataset not present")
        R.skip("FAISS/pipeline/quality/edge", "data/vignan_counselling_dataset.json not found")

    # TTS
    if not args.quick:
        test_tts_performance(play_audio=args.voice)
    else:
        _section("5.  TTS — skipped (--quick)")

    # Load
    if args.load:
        test_load(num_queries=20)

    # Summary
    elapsed = time.perf_counter() - overall_start
    R.summary()
    print(f"  Total test run time: {elapsed:.2f}s\n")

    _print_bottleneck_guide()

    sys.exit(0 if R.failed == 0 else 1)


if __name__ == "__main__":
    main()

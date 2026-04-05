"""counselling_main.py — Terminal-based Vignan University Counselling Assistant.

Usage:
    python counselling_main.py                           # text mode (default)
    python counselling_main.py --voice                   # voice mode, English
    python counselling_main.py --voice --language telugu # voice mode, Telugu
    python counselling_main.py --language hindi          # text mode, Hindi output

During a session you can also say:
    "switch to voice"       → enable microphone
    "switch to text"        → disable microphone
Language is selected once at startup and remains locked for the session.
"""

import sys
import os
import argparse
import re
import time
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

# Ensure the assistant_service root is on the path
sys.path.insert(0, str(Path(__file__).parent))

VALID_LANGUAGES = ["english", "hindi", "telugu"]

# ── Sequential processing state ──────────────────────────────────────────
_last_processed_text = ""
_speak_lock = threading.Lock()


def _normalize_for_dedup(text: str) -> str:
    """Normalize STT text so partial/final variants collapse to one value."""
    value = (text or "").strip().lower()
    value = re.sub(r"[\s\t\n\r]+", " ", value)
    value = re.sub(r"[.?!,;:]+$", "", value)
    return value


def _is_duplicate_input(text: str) -> bool:
    """Skip immediately if the input text was already processed last."""
    normalized = _normalize_for_dedup(text)
    if not normalized:
        return False
    if normalized == _last_processed_text:
        print("[VOICE] Duplicate STT input detected; skipping processing")
        return True
    return False


def _mark_processed_input(text: str) -> None:
    """Record the last processed text for duplicate suppression."""
    global _last_processed_text
    _last_processed_text = _normalize_for_dedup(text)

EXIT_WORDS = {"exit", "stop"}

# ── Tri-lingual session-close messages ────────────────────────────────────
_CLOSING_MESSAGES = {
    "english": (
        "It seems you might be busy right now.\n\n"
        "Whenever you have questions about admissions, courses, fees, or facilities "
        "at Vignan University, feel free to ask.\n\n"
        "Have a great day."
    ),
    "telugu": (
        "మీరు ఇప్పుడు బిజీగా ఉన్నట్లుంది.\n\n"
        "విజ్ఞాన్ యూనివర్సిటీ అడ్మిషన్స్, కోర్సులు, ఫీజులు లేదా హాస్టల్ గురించి ఎప్పుడైనా అడగవచ్చు.\n\n"
        "ధన్యవాదాలు. మీకు మంచి రోజు కావాలని కోరుకుంటున్నాను."
    ),
    "hindi": (
        "लगता है आप अभी व्यस्त हैं।\n\n"
        "विज्ञान यूनिवर्सिटी के एडमिशन, कोर्स या फीस के बारे में आप कभी भी पूछ सकते हैं।\n\n"
        "धन्यवाद। आपका दिन शुभ हो।"
    ),
}

# ── Tri-lingual farewell detection ────────────────────────────────────────
_FAREWELL_PATTERNS = {
    "english": re.compile(
        r"\b(exit|stop|thank\s+you|thanks|that'?s\s+all|no\s+more\s+questions)\b", re.IGNORECASE
    ),
    "telugu": re.compile(
        r"(ధన్యవాదాలు|ఇంతే|అంతే|సరే\s*ధన్యవాదాలు|exit|stop)", re.IGNORECASE
    ),
    "hindi": re.compile(
        r"(धन्यवाद|बस\s+इतना\s+ही|ठीक\s+है\s+धन्यवाद|कोई\s+और\s+सवाल\s+नहीं|exit|stop)", re.IGNORECASE
    ),
}

_POLITE_END_PATTERNS = {
    "english": re.compile(r"\b(thank\s+you|thanks|that'?s\s+all|okay\s+thank\s+you|no\s+more\s+questions)\b", re.IGNORECASE),
    "telugu": re.compile(r"(ధన్యవాదాలు|థాంక్యూ|సరే\s*ధన్యవాదాలు|ఇంతే|అంతే)", re.IGNORECASE),
    "hindi": re.compile(r"(धन्यवाद|बस\s+इतना\s+ही|ठीक\s+है\s+धन्यवाद|कोई\s+और\s+सवाल\s+नहीं)", re.IGNORECASE),
}

# Detect polite close phrases across supported languages so farewell works
# even when the utterance language differs from the locked session language.
_POLITE_END_ANY_PATTERN = re.compile(
    r"(\bthank\s+you\b|\bthanks\b|that'?s\s+all|okay\s+thank\s+you|"
    r"ధన్యవాదాలు|థాంక్యూ|సరే\s*ధన్యవాదాలు|ఇంతే|అంతే|"
    r"धन्यवाद|बस\s+इतना\s+ही|ठीक\s+है\s+धन्यवाद|कोई\s+और\s+सवाल\s+नहीं)",
    re.IGNORECASE,
)

_EXIT_PATTERNS = {
    "english": re.compile(r"\b(exit|stop|quit)\b", re.IGNORECASE),
    "telugu": re.compile(r"(exit|stop)", re.IGNORECASE),
    "hindi": re.compile(r"(exit|stop|quit)", re.IGNORECASE),
}


def _start_conversation_log(mode: str, language: str) -> Optional[Path]:
    """Create a timestamped plain-text conversation log file (optional)."""
    enabled = os.getenv("ENABLE_CONVERSATION_LOGS", "0").strip().lower() in {"1", "true", "yes", "on"}
    if not enabled:
        return None

    log_dir = Path(__file__).parent / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = log_dir / f"conversation_{ts}.log"
    header = [
        f"Session started: {datetime.now().isoformat(timespec='seconds')}",
        f"Mode: {mode}",
        f"Language: {language}",
        "-" * 60,
    ]
    log_path.write_text("\n".join(header) + "\n", encoding="utf-8")
    return log_path


def _append_log(log_path: Optional[Path], speaker: str, text: str) -> None:
    """Append one conversation turn to log with a timestamp."""
    if log_path is None:
        return

    msg = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not msg:
        return

    # Keep logs clean: skip noise entries that are not useful for conversation review.
    skip_markers = {"[silence]", "__no_mic__", "__no_sr__"}
    if msg in skip_markers:
        return

    if speaker == "SYSTEM":
        lower_msg = msg.lower()
        if lower_msg.startswith("voice input unavailable") or lower_msg.startswith("processing error"):
            return

    # Avoid repeated duplicate lines when prompts repeat in noisy voice loops.
    state = getattr(_append_log, "_last_entry", {})
    key = str(log_path.resolve())
    last_speaker, last_msg = state.get(key, (None, None))
    if speaker == last_speaker and msg == last_msg:
        return

    stamp = datetime.now().strftime("%H:%M:%S")
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(f"[{stamp}] {speaker}: {msg}\n")

    state[key] = (speaker, msg)
    _append_log._last_entry = state


# ── CLI args ───────────────────────────────────────────────────────────────

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Vignan University AI Counselling Assistant"
    )
    parser.add_argument(
        "--voice",
        action="store_true",
        default=False,
        help="Start in voice (microphone) mode instead of text mode.",
    )
    parser.add_argument(
        "--language",
        choices=VALID_LANGUAGES,
        default="english",
        metavar="LANG",
        help=(
            "Interface language for TTS and prompts. "
            f"Choices: {', '.join(VALID_LANGUAGES)}. Default: english"
        ),
    )
    parser.add_argument(
        "--no-tts",
        action="store_true",
        default=False,
        help="Disable audio playback — show responses as text only (mic input still works).",
    )
    return parser.parse_args()


# ── Startup banner ─────────────────────────────────────────────────────────

def _startup_banner(voice: bool, language: str, no_tts: bool = False) -> None:
    mode_label = f"VOICE-INPUT / TEXT-OUTPUT ({language})" if (voice and no_tts) else (f"VOICE ({language})" if voice else f"TEXT ({language})")
    print("\n" + "=" * 58)
    print("  Vignan University — AI Counselling Assistant")
    print(f"  Mode: {mode_label}")
    print("=" * 58)
    print("  Loading knowledge base … please wait …")
    print("=" * 58 + "\n")


# ── Component init ─────────────────────────────────────────────────────────

def _init_engine():
    from faiss_index_loader import FaissIndexLoader
    from knowledge_loader import KnowledgeLoader

    kl = KnowledgeLoader()
    kl.load()

    fi = FaissIndexLoader()
    fi.load()
    fi.preload_embedding_model()

    return fi, kl


def _build_manager(faiss_loader, knowledge_loader):
    from retrieval_engine import RetrievalEngine
    from conversation_manager import ConversationManager

    retrieval = RetrievalEngine(faiss_loader, knowledge_loader)
    return ConversationManager(retrieval)


def _init_voice_io(use_voice: bool, language: str):
    """Import and create VoiceIO; returns None if import fails."""
    try:
        from voice_io import VoiceIO
        return VoiceIO(use_voice=use_voice, language=language)
    except Exception as exc:
        print(f"[WARN] Could not load voice module ({exc}). Running in text-only mode.")
        return None


# ── I/O helpers ────────────────────────────────────────────────────────────

def _speak(voice_io, text: str, session_lang: str = None) -> str:
    """Output response via voice_io if available, else plain print.

    Language is fixed to session_lang for the entire counselling session.
    No auto-detection or auto-switching is performed.
    
    """
    from voice_io import LANGUAGES, HAS_TRANSLATOR

    def _already_in_target_script(value: str, code: str) -> bool:
        if code == "te":
            return bool(re.search("[\u0C00-\u0C7F]", value))
        if code == "hi":
            return bool(re.search("[\u0900-\u097F]", value))
        return False

    def _contains_latin_words(value: str) -> bool:
        return bool(re.search(r"\b[A-Za-z]{3,}\b", value or ""))

    if voice_io is None:
        print(f"\nCounsellor: {text}\n")
        return text

    effective_lang = session_lang if (session_lang in LANGUAGES) else "english"
    lang_info = LANGUAGES[effective_lang]
    lang_code = lang_info["code"]

    # Translate response once — used for both display and TTS.
    display = text
    if lang_code != "en" and HAS_TRANSLATOR and not _already_in_target_script(text, lang_code):
        try:
            from deep_translator import GoogleTranslator
            translated = GoogleTranslator(source="en", target=lang_code).translate(text)
            if translated:
                display = translated
                print(f"[LANG] Responding in {lang_info['name']}")
        except Exception:
            pass  # fall through: display English, TTS will attempt its own translation

    with _speak_lock:
        if not voice_io.use_voice:
            # Text-only mode
            print(f"\nCounsellor [{lang_info['name']}]: {display}\n")
            return display

        # Voice mode: print translated text then stream TTS (text already translated).
        print(f"\nCounsellor [{lang_info['name']}]: {display}\n")
        if getattr(voice_io, "no_tts", False):
            print("[VOICE] Audio output disabled by --no-tts")
            return display
        print(f"[VOICE] Speech synthesis started (lang={lang_code})")
        try:
            from speech_service import stop_current_audio, text_to_speech
            stop_current_audio()
            text_to_speech(display, lang_code)
            print("[VOICE] Speech synthesis completed")
        except Exception as exc:
            print(f"[WARN] TTS failed ({exc}), falling back.")
            print("[VOICE] Falling back to local TTS engine")
            voice_io._tts.speak(display, lang_code)
        return display


def _get_input(voice_io) -> str:
    """Read user input via voice_io if available, else plain input()."""
    if voice_io is not None:
        return voice_io.get_input()
    prompt = "You: "
    return input(prompt).strip()


def _build_polite_end_message(session_lang: str, user_name: str | None) -> str:
    from response_generator import format_name
    
    name = (user_name or "").strip()
    
    # Apply language-specific name formatting if name is available
    if name:
        formatted_name = format_name(name, session_lang)
    else:
        formatted_name = ""

    if session_lang == "telugu":
        if formatted_name:
            return (
                f"ధన్యవాదాలు, {formatted_name}!\n"
                "మీతో మాట్లాడటం ఆనందంగా ఉంది.\n"
                "మీ విద్యాభవిష్యత్తుకు హృదయపూర్వక శుభాకాంక్షలు.\n"
                "మరేదైనా సహాయం కావాలంటే ఎప్పుడైనా సంప్రదించండి."
            )
        return (
            "ధన్యవాదాలు!\n"
            "మీతో మాట్లాడటం ఆనందంగా ఉంది.\n"
            "మీ విద్యాభవిష్యత్తుకు హృదయపూర్వక శుభాకాంక్షలు.\n"
            "మరేదైనా సహాయం కావాలంటే ఎప్పుడైనా సంప్రదించండి."
        )

    if session_lang == "hindi":
        if formatted_name:
            return (
                f"धन्यवाद, {formatted_name}. आपसे बात करके अच्छा लगा।\n"
                "विज्ञान यूनिवर्सिटी में आपके एडमिशन सफर के लिए मेरी शुभकामनाएँ।\n"
                "आपका दिन शुभ हो।"
            )
        return (
            "धन्यवाद। आपसे बात करके अच्छा लगा।\n"
            "विज्ञान यूनिवर्सिटी में आपके एडमिशन सफर के लिए मेरी शुभकामनाएँ।\n"
            "आपका दिन शुभ हो।"
        )

    if formatted_name:
        return (
            f"Thank you, {formatted_name}. It was nice speaking with you.\n"
            "I wish you all the best for your admission journey at Vignan University.\n"
            "Have a wonderful day."
        )
    return (
        "Thank you. It was nice speaking with you.\n"
        "I wish you all the best for your admission journey at Vignan University.\n"
        "Have a wonderful day."
    )


def _current_session_language(manager) -> str:
    """Keep Telugu until the user explicitly locks a session language."""
    if getattr(manager.memory, "language_locked", False):
        return manager.memory.session_language or "telugu"
    return "telugu"


# ── Main ──────────────────────────────────────────────────────────────────

def main() -> None:
    args = _parse_args()
    no_tts = getattr(args, "no_tts", False)
    _startup_banner(args.voice, args.language, no_tts)
    session_mode = "voice" if args.voice else "text"
    log_path = _start_conversation_log(session_mode, args.language)
    if log_path is not None:
        print(f"[LOG] Conversation log file: {log_path}")

    # Load knowledge base
    try:
        faiss_loader, knowledge_loader = _init_engine()
    except Exception as exc:
        print(f"\n[ERROR] Could not initialise knowledge base: {exc}")
        print("Ensure knowledge/raw/Database_Content.docx exists and index generation can write to knowledge/processed/ and index/.")
        sys.exit(1)

    # Build conversation manager
    manager = _build_manager(faiss_loader, knowledge_loader)

    # Wire up voice I/O
    voice_io = _init_voice_io(args.voice, args.language)
    if voice_io is not None:
        voice_io.no_tts = no_tts   # attach flag so _speak() can check it
    manager.voice_io = voice_io

    # Show mode banner and opening message
    if voice_io is not None:
        voice_io.print_mode_banner()

    opening = manager.opening_message()

    # Pre-generate opening TTS at startup so first audio starts with minimal delay.
    if voice_io is not None and not no_tts:
        try:
            from speech_service import preload_tts_text

            preload_text = opening
            try:
                from voice_io import HAS_TRANSLATOR
                if HAS_TRANSLATOR:
                    from deep_translator import GoogleTranslator
                    translated = GoogleTranslator(source="en", target="te").translate(opening)
                    if translated:
                        preload_text = translated
            except Exception:
                pass

            preload_tts_text(preload_text, "te")
            print("[TTS] Opening response preloaded")
        except Exception as exc:
            print(f"[TTS] Opening preload skipped: {exc}")

    opening_display = _speak(voice_io, opening, session_lang="telugu")
    _append_log(log_path, "BOT", opening_display)
    print("─" * 58 + "\n")

    # ── Conversation loop ──────────────────────────────────────────────────
    while True:
        try:
            user_input = _get_input(voice_io)
        except (EOFError, KeyboardInterrupt):
            session_lang = _current_session_language(manager)
            _close_lang = session_lang if session_lang in _CLOSING_MESSAGES else "telugu"
            closing_display = _speak(voice_io, _CLOSING_MESSAGES[_close_lang], session_lang=session_lang)
            _append_log(log_path, "BOT", closing_display)
            break

        if not user_input or user_input in ("__no_mic__", "__no_sr__"):
            continue

        if _is_duplicate_input(user_input):
            continue

        lower_stripped = user_input.lower().strip()
        session_lang = _current_session_language(manager)
        _append_log(log_path, "USER", user_input)

        # User-initiated polite ending should close immediately after one response.
        if _POLITE_END_ANY_PATTERN.search(user_input):
            close_lang = session_lang if session_lang in {"english", "telugu", "hindi"} else "telugu"
            close_text = _build_polite_end_message(close_lang, manager.memory.profile.name)
            close_display = _speak(voice_io, close_text, session_lang=close_lang)
            _append_log(log_path, "BOT", close_display)
            break

        # Explicit exit command should also close the voice session gracefully.
        exit_pattern = _EXIT_PATTERNS.get(session_lang, _EXIT_PATTERNS["english"])
        if exit_pattern.search(user_input):
            close_lang = session_lang if session_lang in _CLOSING_MESSAGES else "telugu"
            closing_display = _speak(voice_io, _CLOSING_MESSAGES[close_lang], session_lang=session_lang)
            _append_log(log_path, "BOT", closing_display)
            break

        # Process query
        print("[VOICE] Retrieval + response generation started")
        try:
            _mark_processed_input(user_input)
            response = manager.process(user_input)
        except Exception as exc:
            response = (
                "I apologise, I encountered a small technical issue. "
                "Could you please rephrase your question?"
            )
            print(f"[DEBUG] Error: {exc}", file=sys.stderr)
            _append_log(log_path, "SYSTEM", f"Processing error: {exc}")

        print("[VOICE] Retrieval + response generation completed")
        response_display = _speak(voice_io, response, session_lang=manager.memory.session_language)
        _append_log(log_path, "BOT", response_display)
        print("─" * 58 + "\n")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nSession interrupted. Thank you for contacting Vignan University!")

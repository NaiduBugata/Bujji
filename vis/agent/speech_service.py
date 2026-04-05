"""speech_service.py — Azure Cognitive Services TTS + STT for Vignan Counselling Bot.

Tier order for TTS:
  1. Azure Neural TTS  (best quality, online, configured voice)
  2. gTTS              (fallback, online, multi-language)
  3. pyttsx3 / WinMCI  (offline final fallback)

Tier order for STT (microphone → text):
  1. Azure Speech SDK  (best, auto speech-end detection)
  2. Google SR + sounddevice (fallback when Azure unavailable)

Environment variables (loaded from .env):
  AZURE_SPEECH_KEY     — Azure Cognitive Services key
  AZURE_SPEECH_REGION  — e.g. centralindia
  AZURE_SPEECH_VOICE   — e.g. te-IN-MohanNeural

Usage:
  from speech_service import text_to_speech, text_to_speech_bytes, speech_to_text
  audio_bytes = text_to_speech_bytes("మీకు స్వాగతం")
  text_to_speech("నమస్కారం")
  heard = speech_to_text("te")   # returns recognised text or ""
"""

from __future__ import annotations

import html as _html
import io
import os
import re
import sys
import tempfile
import threading
from pathlib import Path
from typing import Iterator, Optional

# ── Load .env ─────────────────────────────────────────────────────────────
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except ImportError:
    pass  # dotenv optional; keys can be set as real env vars

# ── DEPENDENCY AUTO-FIX SYSTEM ────────────────────────────────────────────
# Ensure critical packages are available before importing
def _ensure_dependencies() -> None:
    """Auto-install missing critical dependencies at startup."""
    import subprocess
    
    # Only Azure is required; pygame is for audio and usually pre-installed
    required_packages = {
        "azure.cognitiveservices.speech": "azure-cognitiveservices-speech",
    }
    
    print(f"[ENV] Python: {sys.executable}")
    
    for module_name, package_name in required_packages.items():
        try:
            __import__(module_name)
            print(f"[SETUP] OK {package_name} available")
        except ImportError:
            print(f"[SETUP] Installing {package_name}...")
            try:
                subprocess.check_call(
                    [sys.executable, "-m", "pip", "install", package_name],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                print(f"[SETUP] OK {package_name} installed successfully")
            except Exception as e:
                print(f"[SETUP] ERROR installing {package_name}: {e}")

_ensure_dependencies()

# ── Azure Speech SDK ───────────────────────────────────────────────────────
try:
    import azure.cognitiveservices.speech as speechsdk
    HAS_AZURE = True
except ImportError:
    HAS_AZURE = False

# ── gTTS fallback ─────────────────────────────────────────────────────────
try:
    from gtts import gTTS
    HAS_GTTS = True
except ImportError:
    HAS_GTTS = False

# ── pyttsx3 fallback ──────────────────────────────────────────────────────
try:
    import pyttsx3
    HAS_PYTTSX3 = True
except ImportError:
    HAS_PYTTSX3 = False

# ── pygame for local playback ─────────────────────────────────────────────
try:
    import pygame
    HAS_PYGAME = True
except ImportError:
    HAS_PYGAME = False

# ── Note: Using pygame.mixer for audio playback (already imported above) ─────
# simpleaudio omitted due to Windows compilation issues; pygame.mixer is reliable.
HAS_SIMPLEAUDIO = False  # Not used anymore; pygame.mixer is primary


# ── Config ────────────────────────────────────────────────────────────────
AZURE_KEY    = os.getenv("AZURE_SPEECH_KEY",    "")
AZURE_REGION = os.getenv("AZURE_SPEECH_REGION", "centralindia")
AZURE_VOICE  = os.getenv("AZURE_TTS_VOICE") or os.getenv("AZURE_SPEECH_VOICE", "te-IN-ShrutiNeural")  # South Indian female

VOICE_DEBUG = os.getenv("VOICE_DEBUG", "1").strip().lower() not in {"0", "false", "no", "off"}

# Log Azure initialization status
if VOICE_DEBUG:
    print(f"[Azure TTS] Init: HAS_AZURE={HAS_AZURE}, KEY={'*****' if AZURE_KEY else 'MISSING'}, REGION={AZURE_REGION}, VOICE={AZURE_VOICE}")


# ══════════════════════════════════════════════════════════════════════════
#  GLOBAL AUDIO CONTROL — One playback active at a time
# ══════════════════════════════════════════════════════════════════════════

current_channel = None


def stop_current_audio() -> None:
    """Stop any in-progress local audio playback safely."""
    if not HAS_PYGAME:
        return
    try:
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
            pygame.mixer.stop()
    except Exception:
        pass

def _get_azure_recognizer(lang_code: str = "te") -> Optional[object]:
    """
    Create an Azure Speech Recognizer instance for a single request.
    """
    if not HAS_AZURE or not AZURE_KEY:
        return None

    try:
        speech_config = speechsdk.SpeechConfig(
            subscription=AZURE_KEY,
            region=AZURE_REGION,
        )

        locale = LANG_SR_MAP.get(lang_code, "te-IN")
        speech_config.speech_recognition_language = locale

        initial_silence_ms = os.getenv("AZURE_STT_INITIAL_SILENCE_MS", "4500").strip()
        segment_silence_ms = os.getenv("AZURE_STT_SEGMENT_SILENCE_MS", "300").strip()
        speech_config.set_property(
            speechsdk.PropertyId.SpeechServiceConnection_InitialSilenceTimeoutMs,
            initial_silence_ms,
        )
        speech_config.set_property(
            speechsdk.PropertyId.Speech_SegmentationSilenceTimeoutMs,
            segment_silence_ms,
        )

        audio_config = speechsdk.audio.AudioConfig(use_default_microphone=True)
        recognizer = speechsdk.SpeechRecognizer(
            speech_config=speech_config,
            audio_config=audio_config,
        )

        print(f"[STT] Azure Recognizer ready (lang={locale}, mic=default)")
        return recognizer
    except Exception as exc:
        print(f"[STT] ERROR initializing Azure Recognizer: {exc}")
        return None


def _voice_log(message: str) -> None:
    if VOICE_DEBUG:
        print(f"[VOICE] {message}")


# Language-code → South Indian female Azure Neural voice
VOICE_MAP: dict[str, str] = {
    "te": "te-IN-ShrutiNeural",    # Telugu Female  ← default
    "hi": "hi-IN-SwaraNeural",     # Hindi Female
    "en": "en-IN-NeerjaNeural",    # English (Indian) Female
    "ta": "ta-IN-PallaviNeural",   # Tamil Female
    "kn": "kn-IN-SapnaNeural",     # Kannada Female
    "ml": "ml-IN-SobhanaNeural",   # Malayalam Female
    "mr": "mr-IN-AarohiNeural",    # Marathi Female
    "bn": "bn-IN-TanishaaNeural",  # Bengali Female
    "gu": "gu-IN-DhwaniNeural",    # Gujarati Female
}

INDIAN_LANGS = {"te", "hi", "ta", "kn", "ml", "mr", "gu", "bn"}

# Language-code → Azure STT locale
LANG_SR_MAP: dict[str, str] = {
    "te": "te-IN",
    "hi": "hi-IN",
    "en": "en-IN",
    "ta": "ta-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "mr": "mr-IN",
    "bn": "bn-IN",
    "gu": "gu-IN",
}

OUTPUT_FORMAT_WAV = "wav"
OUTPUT_FORMAT_MP3 = "mp3"


def _normalize_output_format(output_format: str | None) -> str:
    requested = (output_format or OUTPUT_FORMAT_WAV).strip().lower()
    if requested in {OUTPUT_FORMAT_WAV, "pcm", "riff"}:
        return OUTPUT_FORMAT_WAV
    if requested in {OUTPUT_FORMAT_MP3, "mpeg", "audio/mpeg"}:
        return OUTPUT_FORMAT_MP3
    return OUTPUT_FORMAT_WAV


def get_audio_format_details(output_format: str | None) -> tuple[str, str]:
    format_name = _normalize_output_format(output_format)
    if format_name == OUTPUT_FORMAT_MP3:
        return "audio/mpeg", ".mp3"
    return "audio/wav", ".wav"


def _sdk_output_format(output_format: str | None):
    format_name = _normalize_output_format(output_format)
    if format_name == OUTPUT_FORMAT_MP3:
        return speechsdk.SpeechSynthesisOutputFormat.Audio24Khz48KBitRateMonoMp3
    return speechsdk.SpeechSynthesisOutputFormat.Riff24Khz16BitMonoPcm


# ══════════════════════════════════════════════════════════════════════════
#  Persistent synthesizer singleton — created once, reused every call
#  Eliminates per-call SDK init overhead (~200-400 ms saved per request)
# ══════════════════════════════════════════════════════════════════════════

class _SynthesizerPool:
    """Maintains one persistent SpeechSynthesizer per voice."""

    def __init__(self) -> None:
        self._pool: dict[tuple[str, str], object] = {}
        self._locks: dict[tuple[str, str], threading.Lock] = {}

    def get(self, voice: str, output_format: str = OUTPUT_FORMAT_WAV) -> Optional[object]:
        """Return (or lazily create) a synthesizer for the given voice."""
        if not HAS_AZURE or not AZURE_KEY:
            return None
        format_name = _normalize_output_format(output_format)
        pool_key = (voice, format_name)
        if pool_key not in self._pool:
            try:
                cfg = speechsdk.SpeechConfig(subscription=AZURE_KEY, region=AZURE_REGION)
                cfg.speech_synthesis_voice_name = voice
                cfg.set_speech_synthesis_output_format(_sdk_output_format(format_name))
                cfg.set_property(
                    speechsdk.PropertyId.SpeechServiceConnection_InitialSilenceTimeoutMs,
                    "3000",
                )
                self._pool[pool_key] = speechsdk.SpeechSynthesizer(
                    speech_config=cfg, audio_config=None
                )
                self._locks[pool_key] = threading.Lock()
                print(f"[Azure TTS] Synthesizer created for voice={voice} format={format_name}")
            except Exception as exc:
                print(f"[Azure TTS] Could not create synthesizer for {voice}: {exc}")
                return None
        return self._pool[pool_key]

    def lock_for(self, voice: str, output_format: str = OUTPUT_FORMAT_WAV) -> threading.Lock:
        pool_key = (voice, _normalize_output_format(output_format))
        return self._locks.setdefault(pool_key, threading.Lock())

    def invalidate(self, voice: str, output_format: str = OUTPUT_FORMAT_WAV) -> None:
        pool_key = (voice, _normalize_output_format(output_format))
        self._pool.pop(pool_key, None)
        self._locks.pop(pool_key, None)


_synth_pool = _SynthesizerPool()


def _prewarm_default_voice() -> None:
    """Eagerly initialise Telugu + English synthesizers in a background thread."""

    def _do_warm() -> None:
        try:
            warm_voices = {
                VOICE_MAP.get("te", AZURE_VOICE),
                VOICE_MAP.get("en", AZURE_VOICE),
            }
            for voice in warm_voices:
                _synth_pool.get(voice, OUTPUT_FORMAT_WAV)
        except Exception:
            pass

    threading.Thread(target=_do_warm, daemon=True, name="tts-prewarm").start()


_prewarm_default_voice()

# ── In-memory audio cache (text → WAV bytes) — avoids re-synthesising ────
# Keyed by (text_hash, voice).  Capped at 64 entries (LRU-style via OrderedDict).
from collections import OrderedDict as _ODict

_MAX_CACHE = 128
_audio_cache: _ODict = _ODict()

# Preloaded full-response cache used to make the first assistant response start instantly.
_preloaded_audio: dict[tuple[str, str], bytes] = {}
_preloaded_audio_lock = threading.Lock()

# Pygame mixer warm state (initialise once and reuse).
_mixer_ready = False
_mixer_lock = threading.Lock()
_music_state_lock = threading.Lock()
_current_music_temp_path: Optional[str] = None
_cleanup_paths_in_progress: set[str] = set()


def _preload_cache_key(clean_text: str, lang_code: str) -> tuple[str, str]:
    import hashlib as _hl
    return (lang_code, _hl.md5(clean_text.encode("utf-8")).hexdigest())


def _ensure_mixer_ready() -> bool:
    """Initialise pygame mixer once and keep it warm for low-latency playback."""
    global _mixer_ready

    if not HAS_PYGAME:
        return False

    with _mixer_lock:
        try:
            if pygame.mixer.get_init() and _mixer_ready:
                return True

            if not pygame.mixer.get_init():
                pygame.mixer.pre_init(frequency=24000, size=-16, channels=1, buffer=256)
                pygame.mixer.init(buffer=256)

            if pygame.mixer.get_num_channels() < 8:
                pygame.mixer.set_num_channels(8)

            _mixer_ready = True
            return True
        except Exception as exc:
            print(f"[AUDIO] mixer warm-init failed: {exc}")
            return False


def _prewarm_audio_system() -> None:
    """Warm audio backend in background during startup."""
    def _do_warm() -> None:
        _ensure_mixer_ready()

    threading.Thread(target=_do_warm, daemon=True, name="audio-prewarm").start()


def preload_tts_text(text: str, lang_code: str = "te") -> None:
    """Pre-generate and cache full response audio so first playback starts faster."""
    if not text or not text.strip():
        return

    clean = _strip_markdown(text)
    if not clean:
        return

    voice = VOICE_MAP.get(lang_code, AZURE_VOICE)
    audio = _azure_to_bytes(clean, voice, OUTPUT_FORMAT_WAV)
    if not audio:
        return

    cache_key = _preload_cache_key(clean, lang_code)
    with _preloaded_audio_lock:
        _preloaded_audio[cache_key] = audio


def _take_preloaded_audio(clean_text: str, lang_code: str) -> Optional[bytes]:
    cache_key = _preload_cache_key(clean_text, lang_code)
    with _preloaded_audio_lock:
        return _preloaded_audio.pop(cache_key, None)


_prewarm_audio_system()


# ══════════════════════════════════════════════════════════════════════════
#  Helper: strip markdown before TTS
# ══════════════════════════════════════════════════════════════════════════

def _strip_markdown(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*",     r"\1", text)
    text = re.sub(r"#{1,6}\s*",     "",    text)
    text = re.sub(r"[━─═]+",        "",    text)
    for ch in ["•", "🎓", "🏠", "🔬", "🎯", "📖", "🏫", "📋", "📞", "😊", "🎉"]:
        text = text.replace(ch, "")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# ══════════════════════════════════════════════════════════════════════════
#  SSML helpers — natural pauses + warm expressive voice
# ══════════════════════════════════════════════════════════════════════════

def _prepare_for_ssml(raw: str) -> str:
    """
    Convert raw counselling text to SSML inner body content.

    Strategy:
      1. HTML-escape first (prevents any user text from injecting SSML)
      2. Insert <break> tags at natural speech pause points:
           paragraph breaks → 520ms
           sentence ends (. ? !)  → 420ms
           list items (line break) → 280ms
           commas               → 180ms
           ellipsis             → 600ms (thoughtful pause)
    """
    # 1. Escape — only &  <  >  "  ' are affected; newlines/punctuation unchanged
    text = _html.escape(raw)

    # 2. Paragraph breaks → long pause
    text = re.sub(r'\n{2,}', '<break time="520ms"/>', text)

    # 3. Single line breaks (bullet list lines etc.) → medium pause
    text = re.sub(r'\n', '<break time="280ms"/>', text)

    # 4. Ellipsis → thoughtful pause
    text = re.sub(r'\.\.\.|…', '<break time="600ms"/>', text)

    # 5. Sentence-ending punctuation followed by a capital letter or Telugu/
    #    Devanagari character — insert a natural beat between sentences.
    #    Unicode ranges: Telugu \u0C00-\u0C7F, Hindi \u0900-\u097F
    text = re.sub(
        r'([.?!])\s{1,2}(?=[A-Z\u0C00-\u0C7F\u0900-\u097F\u0B80-\u0BFF\u0C80-\u0CFF])',
        r'\1<break time="420ms"/>',
        text,
    )

    # 6. Commas → short breath
    text = re.sub(r',\s', ', <break time="180ms"/>', text)

    return text.strip()


def _build_ssml(text: str, voice: str) -> str:
    """
    Build expressive SSML for a warm South-Indian female counselling voice.

    Uses:
      • mstts:express-as  style="friendly"  styledegree="1.5"
        → warm, conversational delivery (Azure gracefully ignores on voices
          that don't support it, so it is always safe to include)
      • prosody  rate="0.92"  pitch="+3%"  volume="+2%"
        → slightly slower/higher/louder = clearer and more pleasant
      • Natural <break> tags at sentence/paragraph/list boundaries
    """
    body = _prepare_for_ssml(text)
    lang = voice[:5]   # e.g. "te-IN" from "te-IN-ShrutiNeural"
    return (
        '<speak version="1.0"\n'
        '  xmlns="http://www.w3.org/2001/10/synthesis"\n'
        '  xmlns:mstts="http://www.w3.org/2001/mstts"\n'
        f'  xml:lang="{lang}">\n'
        f'  <voice name="{voice}">\n'
        '    <mstts:express-as style="friendly" styledegree="1.5">\n'
        '      <prosody rate="0.95" pitch="+2%" volume="+2%">\n'
        f'        {body}\n'
        '      </prosody>\n'
        '    </mstts:express-as>\n'
        '  </voice>\n'
        '</speak>'
    )


def _build_ssml_basic(text: str, voice: str) -> str:
    """
    Fallback SSML — prosody only, no mstts:express-as.
    Used when the voice/region doesn't support the express-as style element.
    """
    body = _prepare_for_ssml(text)
    lang = voice[:5]
    return (
        '<speak version="1.0"\n'
        '  xmlns="http://www.w3.org/2001/10/synthesis"\n'
        f'  xml:lang="{lang}">\n'
        f'  <voice name="{voice}">\n'
        '    <prosody rate="0.95" pitch="+2%">\n'
        f'      {body}\n'
        '    </prosody>\n'
        '  </voice>\n'
        '</speak>'
    )


# ══════════════════════════════════════════════════════════════════════════
#  Azure TTS core — uses persistent synthesizer pool + audio cache
# ══════════════════════════════════════════════════════════════════════════

def _cancellation_detail(result) -> str:
    """Safely extract error detail from a cancelled synthesis result."""
    try:
        details = speechsdk.CancellationDetails.from_result(result)
        return details.error_details or str(details.reason)
    except Exception:
        pass
    try:
        # Older SDK versions expose it directly on the result
        return str(result.cancellation_details)
    except Exception:
        return "unknown"


def _azure_to_bytes(text: str, voice: str, output_format: str = OUTPUT_FORMAT_WAV) -> Optional[bytes]:
    """
    Synthesise text via Azure Neural TTS.  Returns WAV bytes or None.

    Optimisations applied:
      - Reuses persistent SpeechSynthesizer from _synth_pool (no re-init per call)
      - LRU audio cache: identical (text, voice) pairs skip network entirely
    """
    if not HAS_AZURE:
        print(f"[Azure TTS] ERROR: Azure SDK not installed (HAS_AZURE=False)")
        return None
    
    if not AZURE_KEY:
        print(f"[Azure TTS] ERROR: AZURE_SPEECH_KEY not set in environment")
        return None

    format_name = _normalize_output_format(output_format)

    _voice_log(f"Speech synthesis started (voice={voice})")

    # ── Synthesise ───────────────────────────────────────────────────────
    synth = _synth_pool.get(voice, format_name)
    if synth is None:
        print(f"[Azure TTS] ERROR: Failed to get/create synthesizer for voice={voice}")
        return None
    synth_lock = _synth_pool.lock_for(voice, format_name)

    try:
        with synth_lock:
            # Single-call synthesis path (one Azure request per response).
            ssml = _build_ssml(text, voice)
            print(f"[Azure TTS] Sending SSML request to Azure (voice={voice}, {len(text)} chars)")
            result = synth.speak_ssml_async(ssml).get()

            if result.reason == speechsdk.ResultReason.SynthesizingAudioCompleted:
                audio_data = result.audio_data
                print(f"[Azure TTS] OK (expressive) — voice={voice}, format={format_name}, {len(audio_data)} bytes")
                _voice_log("Azure TTS generated audio")
                return audio_data

            if result.reason == speechsdk.ResultReason.Canceled:
                print(f"[Azure TTS] Cancelled: {_cancellation_detail(result)}")

        return None

    except Exception as exc:
        print(f"[Azure TTS] ERROR: {exc}")
        import traceback
        traceback.print_exc()
        _synth_pool.invalidate(voice, format_name)
        return None


# ══════════════════════════════════════════════════════════════════════════
#  Single-request TTS playback path
# ══════════════════════════════════════════════════════════════════════════


def speak_streaming(text: str, lang_code: str = "te") -> None:
    """
    Single-call synthesis + blocking local playback.

    This function performs one Azure request for the full response and waits
    until playback completes before returning.
    """
    if not text or not text.strip():
        return

    clean = _strip_markdown(text)
    voice = VOICE_MAP.get(lang_code, AZURE_VOICE)

    _ensure_mixer_ready()

    wav_audio = _take_preloaded_audio(clean, lang_code)
    if wav_audio is None:
        wav_audio = _azure_to_bytes(clean, voice, OUTPUT_FORMAT_WAV)

    if not wav_audio:
        # Fallback path when Azure fails.
        text_to_speech(clean, lang_code)
        return

    _play_bytes(wav_audio, suffix=".wav")


# ══════════════════════════════════════════════════════════════════════════
#  Translation + single-request TTS
# ══════════════════════════════════════════════════════════════════════════

def speak_streaming_translated(text: str, lang_code: str) -> None:
    """
        Translate full text once, then run single-request synthesis playback.
    """
    if not text or not text.strip():
        return

    clean = _strip_markdown(text)

    try:
        from deep_translator import GoogleTranslator
        translator = GoogleTranslator(source="en", target=lang_code)
    except ImportError:
        # deep_translator not installed — play English TTS as-is
        speak_streaming(text, "en")
        return

    translated = clean
    try:
        maybe = translator.translate(clean)
        if maybe:
            translated = maybe
    except Exception:
        pass

    speak_streaming(translated, lang_code)


# ══════════════════════════════════════════════════════════════════════════
#  Public API
# ══════════════════════════════════════════════════════════════════════════

def text_to_speech_bytes(
    text: str,
    lang_code: str = "te",
    audio_format: str = OUTPUT_FORMAT_WAV,
) -> bytes:
    """
    Convert text to speech and return WAV/MP3 bytes.

    Priority:  Azure Neural TTS  →  gTTS  →  empty bytes

    Args:
        text:      Plain text (markdown will be stripped automatically).
        lang_code: ISO-639-1 code like 'te', 'hi', 'en'.

    Returns:
        Audio bytes (WAV from Azure, MP3 from gTTS), or b'' on total failure.
    """
    if not text or not text.strip():
        return b""

    text = _strip_markdown(text)
    voice = VOICE_MAP.get(lang_code, AZURE_VOICE)
    format_name = _normalize_output_format(audio_format)

    # 1 — Azure
    audio = _azure_to_bytes(text, voice, format_name)
    if audio:
        return audio

    # 2 — gTTS → MP3 bytes
    if HAS_GTTS:
        try:
            slow = lang_code in INDIAN_LANGS
            tts = gTTS(text=text, lang=lang_code, slow=slow)
            buf = io.BytesIO()
            tts.write_to_fp(buf)
            buf.seek(0)
            data = buf.read()
            print(f"[gTTS] fallback OK — {len(data)} bytes")
            return data
        except Exception as exc:
            print(f"[gTTS] Error: {exc}")

    print("[TTS] All backends failed — returning empty bytes.")
    return b""


def iter_sentence_tts_segments(
    text: str,
    lang_code: str = "te",
    audio_format: str = OUTPUT_FORMAT_WAV,
    min_chars: int = 80,
) -> Iterator[dict[str, object]]:
    """Yield a single full-response audio segment (single Azure synthesis call)."""
    if not text or not text.strip():
        return

    format_name = _normalize_output_format(audio_format)
    default_mime_type, default_suffix = get_audio_format_details(format_name)

    clean = _strip_markdown(text)
    voice = VOICE_MAP.get(lang_code, AZURE_VOICE)
    audio_bytes = _azure_to_bytes(clean, voice, OUTPUT_FORMAT_WAV)
    if not audio_bytes:
        audio_bytes = text_to_speech_bytes(clean, lang_code, audio_format=format_name)
    if not audio_bytes:
        return

    mime_type, suffix = default_mime_type, default_suffix
    if audio_bytes[:4] == b"RIFF":
        mime_type, suffix = get_audio_format_details(OUTPUT_FORMAT_WAV)

    yield {
        "index": 0,
        "text": clean,
        "audio_bytes": audio_bytes,
        "mime_type": mime_type,
        "suffix": suffix,
    }


def text_to_speech(text: str, lang_code: str = "te",
                   output_path: Optional[str] = None) -> bool:
    """
    Convert text to speech and play on local speakers.
    Optionally saves the audio to `output_path` (e.g. 'output.wav').

    Priority:  Azure Neural TTS  →  gTTS+pygame/WinMCI  →  pyttsx3

    Returns True if audio was produced, False on total failure.
    
    Environment variable FORCE_AZURE_TTS=1 skips all fallbacks (Azure only).
    """
    if not text or not text.strip():
        return False

    force_azure_only = os.getenv("FORCE_AZURE_TTS", "0").strip().lower() in {"1", "true", "yes", "on"}
    
    clean = _strip_markdown(text)
    voice = VOICE_MAP.get(lang_code, AZURE_VOICE)

    # ── 1: Azure → WAV → play ─────────────────────────────────────────────
    print(f"[TTS] Attempting Azure TTS (lang={lang_code}, voice={voice})")
    wav_bytes = _azure_to_bytes(clean, voice)
    if wav_bytes:
        if output_path:
            Path(output_path).write_bytes(wav_bytes)
            print(f"[Azure TTS] Saved to {output_path}")
        return _play_bytes(wav_bytes, suffix=".wav")
    
    if force_azure_only:
        print(f"[TTS] FORCE_AZURE_TTS=1: Azure failed, not attempting fallback")
        return False
    
    print(f"[TTS] Azure failed or returned empty; attempting fallback to gTTS")

    # ── 2: gTTS → MP3 → play ─────────────────────────────────────────────
    if HAS_GTTS:
        try:
            slow = lang_code in INDIAN_LANGS
            tts  = gTTS(text=clean, lang=lang_code, slow=slow)
            tmp  = tempfile.mktemp(suffix=".mp3")
            tts.save(tmp)
            if output_path:
                import shutil
                shutil.copy(tmp, output_path)
                print(f"[gTTS] Saved to {output_path}")
            result = _play_file(tmp)
            _safe_unlink(tmp)
            if result:
                return True
        except Exception as exc:
            print(f"[gTTS] Error: {exc}")

    # ── 3: pyttsx3 (English only — offline final fallback) ────────────────
    if HAS_PYTTSX3:
        try:
            eng = pyttsx3.init("sapi5") if sys.platform == "win32" else pyttsx3.init()
            eng.setProperty("rate", 165)
            eng.setProperty("volume", 1.0)
            eng.say(clean)
            eng.runAndWait()
            try:
                eng.stop()
            except Exception:
                pass
            del eng
            return True
        except Exception as exc:
            print(f"[pyttsx3] Error: {exc}")

    print("[TTS] All backends failed.")
    return False


# ══════════════════════════════════════════════════════════════════════════
#  Non-blocking playback engine
#  WAV  → winsound in a daemon thread  (Python built-in, zero extra packages)
#  MP3  → WinMCI in a daemon thread    (Windows built-in)
#  Both methods are non-blocking on the main thread; use _play_bytes() which
#  internally calls handle.wait_done() so speech finishes before mic opens.
# ══════════════════════════════════════════════════════════════════════════

class _PlayHandle:
    """
    Lightweight handle returned by _play_file_async().
    The actual audio runs in a daemon thread; this object lets the
    caller wait for completion cleanly and interruptibly.
    """

    def __init__(self) -> None:
        self._done = threading.Event()

    def _mark_done(self) -> None:
        self._done.set()

    def wait_done(self, timeout: Optional[float] = None) -> None:
        """
        Block the calling thread until audio finishes (or timeout).
        KeyboardInterrupt (Ctrl+C) is propagated correctly.
        """
        # Poll in small slices so Ctrl+C wakes the main thread quickly.
        import time
        deadline = time.monotonic() + (timeout or 3600.0)
        while not self._done.is_set():
            remaining = min(0.05, deadline - time.monotonic())
            if remaining <= 0:
                break
            self._done.wait(timeout=remaining)

    def is_playing(self) -> bool:
        return not self._done.is_set()

    def stop(self) -> None:
        """Signal the handle as done (thread continues but caller stops waiting)."""
        self._done.set()


def _play_file_async(path: str, _owner: bool = False) -> _PlayHandle:
    """
    Start audio playback in a daemon thread.  Returns immediately.
    Call handle.wait_done() when you need to block until audio finishes.

    WAV files  → winsound.PlaySound  (Python stdlib)
    MP3 files  → WinMCI mciSendStringW
    """
    handle = _PlayHandle()

    if sys.platform != "win32":
        handle._mark_done()
        return handle

    is_wav = path.lower().endswith(".wav")

    if is_wav:
        def _runner():
            try:
                import winsound
                winsound.PlaySound(path, winsound.SND_FILENAME)
            except Exception as exc:
                print(f"[winsound] Error: {exc}")
            finally:
                if _owner:
                    _safe_unlink(path)
                handle._mark_done()
    else:
        def _runner():
            try:
                import ctypes
                winmm = ctypes.windll.winmm
                alias = f"svc_{threading.get_ident()}"
                winmm.mciSendStringW(
                    f'open "{path}" type mpegvideo alias {alias}',
                    None, 0, None,
                )
                winmm.mciSendStringW(f"play {alias} wait", None, 0, None)
                winmm.mciSendStringW(f"close {alias}", None, 0, None)
            except Exception as exc:
                print(f"[WinMCI] Error: {exc}")
            finally:
                if _owner:
                    _safe_unlink(path)
                handle._mark_done()

    t = threading.Thread(target=_runner, daemon=True, name="tts-play")
    t.start()
    return handle


def _play_wav_bytes_async(data: bytes) -> bool:
    """
    Play WAV bytes in blocking mode.
    """
    global _current_music_temp_path

    if not HAS_PYGAME:
        print("[AUDIO] ERROR: pygame not available for async WAV playback")
        return False

    if not _ensure_mixer_ready():
        return False

    temp_path: Optional[str] = None
    old_path: Optional[str] = None

    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f:
            f.write(data)
            temp_path = f.name

        with _music_state_lock:
            old_path = _current_music_temp_path
            _current_music_temp_path = temp_path

        try:
            if pygame.mixer.music.get_busy():
                pygame.mixer.music.stop()
        except Exception:
            pass

        try:
            pygame.mixer.music.stop()
            pygame.mixer.music.unload()
        except Exception:
            pass

        pygame.mixer.music.load(temp_path)
        pygame.mixer.music.play()
        print("[AUDIO] Playback started")

        while pygame.mixer.music.get_busy():
            pygame.time.Clock().tick(20)

        print("[AUDIO] Playback completed")

        if old_path and old_path != temp_path:
            _safe_unlink(old_path)
        with _music_state_lock:
            if _current_music_temp_path == temp_path:
                _current_music_temp_path = None
                try:
                    pygame.mixer.music.unload()
                except Exception:
                    pass

        _safe_unlink(temp_path)

        return True
    except Exception as exc:
        print(f"[AUDIO] ERROR starting async playback: {exc}")
        if temp_path:
            _safe_unlink(temp_path)
        return False


def _play_bytes(data: bytes, suffix: str = ".wav") -> bool:
    """
    Play audio bytes using pygame.mixer in blocking mode.
    """
    global current_channel
    
    if suffix != ".wav" or not HAS_PYGAME:
        print(f"[AUDIO] ERROR: pygame.mixer requires WAV format (got {suffix})")
        return False
    
    temp_path: Optional[str] = None

    try:
        import time as _time

        if not _ensure_mixer_ready():
            return False

        pygame.mixer.stop()  # stop previous audio

        # Save full Azure WAV bytes to a temp file for clean pygame decoding.
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f:
            f.write(data)
            temp_path = f.name

        try:
            if pygame.mixer.music.get_busy():
                pygame.mixer.music.stop()
        except Exception:
            pass

        # Load sound from temp WAV file
        try:
            sound = pygame.mixer.Sound(temp_path)
        except Exception as e:
            print(f"[AUDIO] Failed to load sound: {e}")
            return False
        
        # Start playback on an explicit mixer channel for fast stop control
        channel = pygame.mixer.find_channel(force=True)
        if channel is None:
            print("[AUDIO] Failed to allocate mixer channel")
            return False
        channel.play(sound)
        current_channel = channel
        if current_channel is None:
            print("[AUDIO] Failed to acquire playback channel")
            return False
        print("[AUDIO] Playback started")
        
        while current_channel.get_busy():
            _time.sleep(0.01)

        print("[AUDIO] Playback completed")
        return True
        
    except KeyboardInterrupt:
        print("[AUDIO] Keyboard interrupt during playback")
        raise
    except Exception as exc:
        print(f"[AUDIO] ERROR: {exc}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        if temp_path:
            try:
                os.remove(temp_path)
            except Exception:
                pass


def _play_file(path: str) -> bool:
    """Play an audio file (blocking until done). Kept for backward compatibility."""
    handle = _play_file_async(path, _owner=False)
    try:
        handle.wait_done()
    except KeyboardInterrupt:
        handle.stop()
        raise
    return True


def _safe_unlink(path: str) -> None:
    try:
        os.unlink(path)
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════════════════
#  STT  (microphone → text)
# ══════════════════════════════════════════════════════════════════════════

def speech_to_text(lang_code: str = "te") -> str:
    """
    Listen from default microphone and return recognised text.
    
    Uses single Azure Speech Recognizer instance for stability.
    No fallbacks, no retry loops, no device selection logic.

    Args:
        lang_code: ISO-639-1 code ('te', 'hi', 'en', …)

    Returns:
        Recognised text string, or "" on failure / silence,
        or "__no_mic__" if no microphone is available at all.
    """
    try:
        recognizer = _get_azure_recognizer(lang_code)
        if recognizer is None:
            return "__no_mic__"
        
        print("Listening...")
        result = recognizer.recognize_once_async().get()

        if result.reason == speechsdk.ResultReason.RecognizedSpeech:
            print(f"[ mic ] Heard: {result.text}")
            return result.text

        if result.reason == speechsdk.ResultReason.NoMatch:
            return ""

        if result.reason == speechsdk.ResultReason.Canceled:
            details = speechsdk.CancellationDetails.from_result(result)
            print(f"[ mic error ] {details.error_details or details.reason}")
            return ""
            
    except Exception as exc:
        print(f"[ mic error ] {exc}")
        return "__no_mic__"


# ══════════════════════════════════════════════════════════════════════════
#  Quick CLI test
# ══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Azure TTS + STT test")
    parser.add_argument("--text",  default="నమస్కారం, విగ్నన్ యూనివర్సిటీకి స్వాగతం!")
    parser.add_argument("--lang",  default="te")
    parser.add_argument("--save",  default="output.wav", help="Save TTS audio to file")
    parser.add_argument("--stt",   action="store_true",  help="Test microphone input too")
    args = parser.parse_args()

    key_status = "ENABLED (key loaded)" if AZURE_KEY else "NOT configured — will use gTTS"
    print(f"Azure : {key_status}")
    print(f"Region: {AZURE_REGION}")
    print()

    print(f"--- TTS test ---")
    print(f"Text : {args.text}")
    ok = text_to_speech(args.text, args.lang, output_path=args.save)
    print("Result:", "OK — audio played" if ok else "FAILED")

    if args.stt:
        print()
        print("--- STT test (speak something into your mic) ---")
        heard = speech_to_text(args.lang)
        print(f"Heard: {repr(heard)}")

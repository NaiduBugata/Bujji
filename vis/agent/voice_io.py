"""voice_io.py — Unified Voice I/O for the Vignan Counselling Assistant.

Combines all voice features from rag_engine (HybridTTS, pyttsx3, gTTS,
Azure Speech, multilingual support) into one clean module used by
counselling_main.py.

Features:
    • Speech-to-text  (Azure microphone input only)
  • Text-to-speech  (HybridTTS: AI4Bharat → gTTS → pyttsx3 cascade)
  • 9 Indian languages + English
  • Auto-translate query → English for RAG; response → user language
  • Consecutive failure tracking → graceful fallback to text mode
  • Hot-switch voice ↔ text during a session
  • Strip markdown symbols before speaking (**, ##, •, ━)
"""

from __future__ import annotations

import gc
import os
import re
import sys
import tempfile
import time
from pathlib import Path

# ── Optional imports ──────────────────────────────────────────────────────

try:
    import pyttsx3
    HAS_PYTTSX3 = True
except ImportError:
    HAS_PYTTSX3 = False

try:
    from gtts import gTTS
    HAS_GTTS = True
except ImportError:
    HAS_GTTS = False

try:
    import pygame
    HAS_PYGAME = True
except ImportError:
    HAS_PYGAME = False

try:
    from deep_translator import GoogleTranslator
    HAS_TRANSLATOR = True
except ImportError:
    HAS_TRANSLATOR = False

# ── Language table (matches existing config.py) ───────────────────────────

LANGUAGES = {
    "english":   {"code": "en", "sr_code": "en-IN",  "name": "English"},
    "hindi":     {"code": "hi", "sr_code": "hi-IN",  "name": "Hindi"},
    "telugu":    {"code": "te", "sr_code": "te-IN",  "name": "Telugu"},
    "tamil":     {"code": "ta", "sr_code": "ta-IN",  "name": "Tamil"},
    "kannada":   {"code": "kn", "sr_code": "kn-IN",  "name": "Kannada"},
    "malayalam": {"code": "ml", "sr_code": "ml-IN",  "name": "Malayalam"},
    "marathi":   {"code": "mr", "sr_code": "mr-IN",  "name": "Marathi"},
    "bengali":   {"code": "bn", "sr_code": "bn-IN",  "name": "Bengali"},
    "gujarati":  {"code": "gu", "sr_code": "gu-IN",  "name": "Gujarati"},
}

# ══════════════════════════════════════════════════════════════════════════
#  TTS  (speak)
# ══════════════════════════════════════════════════════════════════════════

def _strip_markdown(text: str) -> str:
    """Remove markdown formatting so TTS reads clean text."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)   # **bold**
    text = re.sub(r"\*(.+?)\*",     r"\1", text)   # *italic*
    text = re.sub(r"#{1,6}\s*",     "",    text)   # ### headings
    text = re.sub(r"[━─═]+",        "",    text)   # box-drawing chars
    text = text.replace("•", "-").replace("🎓","").replace("🏠","")
    text = text.replace("🔬","").replace("🎯","").replace("📖","")
    text = text.replace("🏫","").replace("📋","").replace("📞","")
    text = text.replace("😊","").replace("🎉","")
    # Collapse blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _translate(text: str, target_code: str) -> str:
    if not HAS_TRANSLATOR or target_code == "en":
        return text
    try:
        return GoogleTranslator(source="en", target=target_code).translate(text)
    except Exception:
        return text


def _translate_to_english(text: str, source_code: str) -> str:
    if not HAS_TRANSLATOR or source_code == "en":
        return text
    for src in [source_code, "auto"]:
        try:
            result = GoogleTranslator(source=src, target="en").translate(text)
            if result:
                return result
        except Exception:
            continue
    return text


class TTSEngine:
    """Multi-tier TTS: Azure Neural → AI4Bharat → gTTS → pyttsx3 fallback."""

    INDIC_TTS_API = "https://api.dhruva.ai4bharat.org/services/inference/tts"
    INDIC_LANGS   = {"te","hi","ta","kn","ml","mr","gu","bn"}

    def __init__(self) -> None:
        self._has_pyttsx3 = HAS_PYTTSX3
        self._indic_failures = 0
        self._indic_disabled = False

        # Lazy-import speech_service so missing azure SDK doesn't crash startup
        self._speech_service = None
        try:
            import speech_service as _ss
            self._speech_service = _ss
            print("[TTS] Azure Speech Service loaded.")
        except Exception:
            pass

        if HAS_PYGAME:
            try:
                if not pygame.mixer.get_init():
                    pygame.mixer.init()
            except Exception:
                pass

        # pyttsx3 is initialised lazily in _try_pyttsx3 to avoid Windows
        # interpreter-shutdown edge cases with persistent engine objects.

    def speak(self, text: str, lang_code: str = "en") -> None:
        """Speak text. Chain: Azure Neural → AI4Bharat → gTTS → pyttsx3."""
        text = _strip_markdown(text)
        if not text:
            return

        # ── 1: Azure Neural TTS (best quality, online) ─────────────────────
        if self._speech_service is not None:
            try:
                if self._speech_service.text_to_speech(text, lang_code):
                    return
            except Exception as exc:
                print(f"[TTS] Azure error: {exc}")

        # ── 2: AI4Bharat Indic TTS (Indian languages, online)  ─────────────
        if lang_code in self.INDIC_LANGS and not self._indic_disabled:
            if self._try_indic_tts(text, lang_code):
                return

        # ── 3: pyttsx3 SAPI5 (English, offline) ────────────────────────────
        if lang_code == "en" and self._has_pyttsx3:
            if self._try_pyttsx3(text):
                return

        if HAS_GTTS:
            if self._try_gtts(text, lang_code):
                return

        # Final fallback: pyttsx3 regardless of language
        if self._has_pyttsx3:
            self._try_pyttsx3(text)

    # ── private TTS backends ──────────────────────────────────────────────

    def _try_pyttsx3(self, text: str) -> bool:
        try:
            # Fresh engine per utterance (avoids Windows audio suppression)
            engine = pyttsx3.init("sapi5")
            voices = engine.getProperty("voices")
            if voices and len(voices) > 1:
                engine.setProperty("voice", voices[1].id)
            engine.setProperty("rate", 165)
            engine.setProperty("volume", 1.0)
            engine.say(text)
            engine.runAndWait()
            try:
                engine.stop()
            except Exception:
                pass
            del engine
            gc.collect()
            return True
        except Exception as e:
            print(f"[TTS] pyttsx3 error: {e}")
            return False

    def _try_gtts(self, text: str, lang_code: str) -> bool:
        try:
            indian = {"te","hi","ta","kn","ml","mr","gu","bn"}
            slow   = lang_code in indian
            mode   = "SLOW/CLEAR" if slow else "NORMAL"
            print(f"[TTS] gTTS ({lang_code.upper()} – {mode})")
            tts = gTTS(text=text, lang=lang_code, slow=slow)

            # Save to temp file — BytesIO is unreliable with pygame on Windows
            tmp_mp3 = tempfile.mktemp(suffix=".mp3")
            tts.save(tmp_mp3)

            played = False

            # ── Try pygame (file path, not BytesIO) ──
            if HAS_PYGAME:
                try:
                    if not pygame.mixer.get_init():
                        pygame.mixer.pre_init(22050, -16, 2, 512)
                        pygame.mixer.init()
                    pygame.mixer.music.load(tmp_mp3)
                    pygame.mixer.music.play()
                    time.sleep(0.3)  # let play() actually start
                    while pygame.mixer.music.get_busy():
                        time.sleep(0.1)
                    print("[TTS] pygame playback: OK")
                    played = True
                except Exception as pe:
                    print(f"[TTS] pygame error: {pe}")

            # ── Windows MCI fallback (zero extra packages, always available) ──
            if not played and sys.platform == "win32":
                try:
                    import ctypes
                    winmm = ctypes.windll.winmm
                    alias = "gtts_playback"
                    winmm.mciSendStringW(f'open "{tmp_mp3}" type mpegvideo alias {alias}', None, 0, None)
                    winmm.mciSendStringW(f"play {alias} wait", None, 0, None)
                    winmm.mciSendStringW(f"close {alias}", None, 0, None)
                    played = True
                except Exception as we:
                    print(f"[TTS] WinMCI error: {we}")

            if not played:
                print("[TTS] No audio playback available — text shown above.")

            try:
                os.unlink(tmp_mp3)
            except Exception:
                pass

            return True
        except Exception as e:
            print(f"[TTS] gTTS error: {e}")
            return False

    def _try_indic_tts(self, text: str, lang_code: str) -> bool:
        try:
            import requests, base64
        except ImportError:
            return False
        try:
            lang_names = {"te":"telugu","hi":"hindi","ta":"tamil","kn":"kannada",
                          "ml":"malayalam","mr":"marathi","gu":"gujarati","bn":"bengali"}
            payload = {
                "input": [{"source": text}],
                "config": {
                    "language": {"sourceLanguage": lang_names.get(lang_code, lang_code)},
                    "gender": "female",
                    "samplingRate": 22050,
                },
            }
            resp = requests.post(self.INDIC_TTS_API, json=payload, timeout=8)
            resp.raise_for_status()
            data = resp.json()
            if "audio" in data:
                audio_bytes = base64.b64decode(data["audio"][0]["audioContent"])
            elif "audioContent" in data:
                audio_bytes = base64.b64decode(data["audioContent"])
            else:
                raise ValueError("No audio in API response")

            if HAS_PYGAME and pygame.mixer.get_init():
                with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f:
                    f.write(audio_bytes)
                    tmp = f.name
                try:
                    pygame.mixer.music.load(tmp)
                    pygame.mixer.music.play()
                    while pygame.mixer.music.get_busy():
                        pygame.time.Clock().tick(10)
                finally:
                    try:
                        os.unlink(tmp)
                    except Exception:
                        pass
            return True
        except Exception as e:
            self._indic_failures += 1
            if self._indic_failures >= 3:
                self._indic_disabled = True
            return False


# ══════════════════════════════════════════════════════════════════════════
#  STT  (listen)
# ══════════════════════════════════════════════════════════════════════════

class STTEngine:
    """Speech-to-text using Azure microphone only (no fallback engines)."""

    def __init__(self) -> None:
        self._failures = 0
        # Lazy-import speech_service for Azure STT only
        self._speech_service = None
        try:
            import speech_service as _ss
            self._speech_service = _ss
        except Exception:
            pass

    @property
    def consecutive_failures(self) -> int:
        return self._failures

    def listen(self, sr_code: str = "te-IN") -> str:
        """
        Capture microphone input using Azure Speech SDK only.

        Returns:
            - recognized text
            - "" on silence/no-match
            - "__no_mic__" when microphone/Azure STT is unavailable
        """
        lang_code = sr_code.split("-")[0].lower() if "-" in sr_code else sr_code.lower()

        if self._speech_service is None:
            self._failures += 1
            return "__no_mic__"

        try:
            text = self._speech_service.speech_to_text(lang_code)
            if text == "__no_mic__":
                self._failures += 1
                return "__no_mic__"
            if text:
                self._failures = 0
                return text
            self._failures += 1
            return ""
        except Exception as exc:
            mic_debug = os.getenv("MIC_DEBUG", "0").strip().lower() in {"1", "true", "yes", "on"}
            if mic_debug:
                print(f"[ mic ] Azure STT error: {exc}")
            self._failures += 1
            return ""


# ══════════════════════════════════════════════════════════════════════════
#  VoiceIO  — unified interface used by counselling_main.py
# ══════════════════════════════════════════════════════════════════════════

class VoiceIO:
    """
    Provides two public methods:
      speak(text)   — TTS output in current language
      get_input()   — returns raw user text (voice or typed)

    Manages voice ↔ text mode switching transparently.
    """

    def __init__(self, use_voice: bool = False, language: str = "english") -> None:
        self.use_voice  = use_voice
        self.language   = language if language in LANGUAGES else "english"
        self._tts       = TTSEngine()
        self._stt       = STTEngine()

    # ── Public ────────────────────────────────────────────────────────────

    def speak(self, text: str) -> None:
        """Translate (if needed) and speak the text."""
        lang_info = LANGUAGES[self.language]
        lang_code = lang_info["code"]

        # Print always (even in voice mode) so terminal shows progress
        display = text
        if lang_code != "en" and HAS_TRANSLATOR:
            try:
                display = GoogleTranslator(source="en", target=lang_code).translate(text)
                print(f"\nCounsellor [{lang_info['name']}]: {display}\n")
            except Exception:
                print(f"\nCounsellor: {text}\n")
                display = text
        else:
            print(f"\nCounsellor: {text}\n")

        if self.use_voice:
            self._tts.speak(display, lang_code)

    def get_input(self) -> str:
        """
        Get user input — voice or text depending on current mode.
        Returns the raw transcribed/typed string, or '' if nothing captured.
        """
        if self.use_voice:
            lang_info = LANGUAGES[self.language]
            voice_debug = os.getenv("VOICE_DEBUG", "0").strip().lower() in {"1", "true", "yes", "on"}
            if voice_debug:
                print(f"[ mic ] Azure STT — speak now… ({lang_info['sr_code']})")
            raw = self._stt.listen(lang_info["sr_code"])

            # No mic / no SR installed: keep voice-mode preference; let the
            # caller decide whether to end session or offer text mode.
            if raw in ("__no_mic__", "__no_sr__"):
                return raw
            
            # Translate non-English speech → English for the RAG pipeline
            if raw:
                lang_code = LANGUAGES[self.language]["code"]
                if lang_code != "en":
                    translated = _translate_to_english(raw, lang_code)
                    if translated != raw:
                        print(f"[ translate ] {raw}  →  {translated}")
                    return translated
            return raw

        return self._text_input()

    # ── Mode / language switching (called from conversation_manager) ──────

    def switch_to_voice(self, language: str = "english") -> str:
        lang = language if language in LANGUAGES else "english"
        self.language  = lang
        self.use_voice = True
        return (
            f"Voice mode enabled in {LANGUAGES[lang]['name']}. "
            "I am now listening. Speak clearly after the prompt."
        )

    def switch_to_text(self) -> str:
        self.use_voice = False
        return "Switched to text mode. Please type your questions."

    def set_language(self, language: str) -> str:
        if language not in LANGUAGES:
            return f"Language '{language}' not supported. Choose from: {', '.join(LANGUAGES.keys())}"
        old = LANGUAGES[self.language]["name"]
        self.language = language
        return f"Language changed from {old} to {LANGUAGES[language]['name']}."

    @property
    def mode_label(self) -> str:
        lang = LANGUAGES[self.language]["name"]
        return f"{'🎤 VOICE' if self.use_voice else '⌨  TEXT'} | {lang}"

    def print_mode_banner(self) -> None:
        lang_list = ", ".join(info["name"] for info in LANGUAGES.values())
        mode = "VOICE" if self.use_voice else "TEXT"
        lang = LANGUAGES[self.language]["name"]
        print("-" * 55)
        print(f"  Mode     : {mode}")
        print(f"  Language : {lang}")
        if self.use_voice:
            print("  Commands : 'switch to text' | 'switch to voice'")
        else:
            print("  Commands : 'switch to voice'")
        print("  Note     : Session language is locked after selection")
        print(f"  Languages: {lang_list}")
        print("-" * 55)

    # ── Private ───────────────────────────────────────────────────────────

    def _text_input(self) -> str:
        try:
            return input("You: ").strip()
        except EOFError:
            return ""
        except KeyboardInterrupt:
            return "exit"

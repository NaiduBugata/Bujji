"""
vad_detector.py — Voice Activity Detection with VALID SPEECH validation.

Implements the 3-stage interrupt trigger:
  Stage 1: Voice Activity Detection (VAD) — detect if there is actual speech
  Stage 2: Fast Speech-to-Text — convert audio chunk to text
  Stage 3: TEXT VALIDATION — ensure text is real words, not noise/filler

Supports:
  • webrtcvad for low-latency VAD (preferred)
  • Energy-based VAD fallback
  • Azure Speech SDK partial recognition (fast STT)
  • Configurable noise word filtering

Usage:
  detector = VADDetector(language="en")
  
  # From microphone input loop:
  is_speech = detector.detect_voice_activity(audio_bytes)
  if is_speech:
      text = detector.recognize_partial(audio_bytes, language="en")
      if detector.is_valid_interrupt(text):
          process_utterance(text)
"""

import re
from typing import Optional, Set
from math import sqrt


# Optional webrtcvad import (prefer if available)
try:
    import webrtcvad
    HAS_WEBRTCVAD = True
except ImportError:
    HAS_WEBRTCVAD = False


# Filler/noise words that should NOT trigger interruption
# These are common speech artifacts, fillers, and non-word vocalizations
NOISE_WORDS: Set[str] = {
    # English fillers
    "uh", "um", "hmm", "aaa", "mmm", "ohh", "uh-huh", "uhhh",
    "er", "err", "like", "uhm", "ehhh", "ahhh",
    
    # Common interjections (non-meaningful)
    "oh", "ah", "eh", "uh", "huh", "mm",
    
    # Single letters (likely noise)
    "a", "e", "i", "o", "u",
    
    # Telugu fillers
    "అం", "ఏం", "ఈ", "ఉ", "ఆ", "అరేయ", "అవుటా",
    
    # Hindi fillers
    "हम्म", "अरे", "उह", "आह", "अह",
}


class VADDetector:
    """
    Voice Activity Detection + Speech Validation for interrupt detection.
    
    Implements smart filtering:
      1. Detects if audio contains human speech (not silence)
      2. Attempts fast STT on detected speech
      3. Validates result: must be real words, not noise/filler
    """
    
    def __init__(self, lang_code: str = "en", aggressiveness: int = 2):
        """
        Initialize VAD detector.
        
        Args:
            lang_code: Language code (en, te, hi, ta, etc.)
            aggressiveness: webrtcvad aggressiveness level (0-3, higher=stricter)
        """
        self.lang_code = lang_code
        self.aggressiveness = aggressiveness
        self._vad = None
        
        # Initialize webrtcvad if available
        if HAS_WEBRTCVAD:
            try:
                self._vad = webrtcvad.Vad(aggressiveness)
                print(f"[VAD] webrtcvad loaded (aggressiveness={aggressiveness})")
            except Exception as e:
                print(f"[VAD] webrtcvad init failed: {e}, using energy-based fallback")
        
        # Energy threshold for speech detection (can be calibrated)
        self.energy_threshold = 0.02
        
    # ──────────────────────────────────────────────────────────────────────
    # Stage 1: Voice Activity Detection
    # ──────────────────────────────────────────────────────────────────────
    
    def detect_voice_activity(
        self,
        audio_bytes: bytes,
        sample_rate: int = 16000,
        frame_duration_ms: int = 30,
    ) -> bool:
        """
        Detect if audio frame contains voice activity.
        
        Args:
            audio_bytes: Raw audio bytes (16-bit PCM)
            sample_rate: Sample rate in Hz (16000 is standard for VAD)
            frame_duration_ms: Frame size (webrtcvad requires 10, 20, or 30ms)
            
        Returns:
            True if speech detected, False if silence/noise
        """
        if self._vad:
            return self._detect_vad_webrtc(audio_bytes, sample_rate, frame_duration_ms)
        else:
            return self._detect_vad_energy(audio_bytes)
    
    def _detect_vad_webrtc(
        self,
        audio_bytes: bytes,
        sample_rate: int,
        frame_duration_ms: int,
    ) -> bool:
        """Use webrtcvad for high-accuracy speech detection."""
        if not self._vad or len(audio_bytes) < 2:
            return False
        
        try:
            # webrtcvad expects 10, 20, or 30ms frames at 16kHz
            if sample_rate != 16000:
                return False
            
            return self._vad.is_speech(audio_bytes, sample_rate)
        except Exception as e:
            print(f"[VAD] webrtcvad error: {e}")
            return False
    
    def _detect_vad_energy(self, audio_bytes: bytes) -> bool:
        """Fallback: energy-based voice activity detection."""
        if len(audio_bytes) < 2:
            return False
        
        try:
            # Convert bytes to 16-bit samples
            import struct
            samples = struct.unpack("<" + "h" * (len(audio_bytes) // 2), audio_bytes)
            
            # Compute RMS energy
            rms = sqrt(sum(s ** 2 for s in samples) / len(samples)) / 32768.0
            
            # Threshold: energy above ~2% max indicates speech
            return rms > self.energy_threshold
        except Exception:
            return False
    
    # ──────────────────────────────────────────────────────────────────────
    # Stage 2: Fast Speech-to-Text (delegated to speech_service)
    # ──────────────────────────────────────────────────────────────────────
    
    def get_recognized_text(
        self,
        audio_bytes: Optional[bytes] = None,
        text_hint: Optional[str] = None,
    ) -> Optional[str]:
        """
        Placeholder for STT integration point.
        Actual recognition is done by speech_service or voice_io modules.
        This is called from the background listening thread with audio chunk.
        
        Args:
            audio_bytes: Raw audio chunk (optional, may come from external sources)
            text_hint: Partial/interim recognition result (if available)
            
        Returns:
            Recognized text or None
        """
        return text_hint
    
    # ──────────────────────────────────────────────────────────────────────
    # Stage 3: TEXT VALIDATION - Core interrupt validation logic
    # ──────────────────────────────────────────────────────────────────────
    
    def is_valid_interrupt(self, text: Optional[str]) -> bool:
        """
        MANDATORY Stage 3: Validate that recognized text is actual speech.
        
        Checks:
          1. Text length >= 3 characters
          2. Contains alphabet characters (not just numbers/punctuation)
          3. Not a noise/filler word
          4. Not excessive repetition of same character
          
        Args:
            text: Recognized speech text
            
        Returns:
            True if this is valid speech that should interrupt, False otherwise
        """
        if not text:
            return False
        
        text = text.lower().strip()
        
        # Rule 1: Minimum length
        if len(text) < 3:
            return False
        
        # Rule 2: Must contain at least one alphabetic character
        if not any(c.isalpha() for c in text):
            return False
        
        # Rule 3: Not in noise word list
        if text in NOISE_WORDS:
            return False
        
        # Rule 4: Avoid excessive repetition (e.g., "aaaaaaa" or "hahahaha")
        if len(text) > 2:
            # Check if 70%+ of chars are the same
            most_common_char = max(set(text), key=text.count)
            if text.count(most_common_char) / len(text) > 0.7:
                return False
        
        # Rule 5: Very short texts that are just filler sounds
        if len(text) <= 4:
            # Single vowel repetitions like "iii", "ooo"
            if all(c in "aeiouáéíóúąęėīūœæ" for c in text):
                return False
        
        # All validations passed
        return True
    
    # ──────────────────────────────────────────────────────────────────────
    # Helper: Validate a batch of candidates (useful for partial results)
    # ──────────────────────────────────────────────────────────────────────
    
    def find_first_valid_text(self, texts: list[str]) -> Optional[str]:
        """
        Given a list of text candidates (e.g., partial recognition results),
        return the first one that passes validation.
        
        Args:
            texts: List of recognized text candidates
            
        Returns:
            First valid text, or None if none are valid
        """
        for t in texts:
            if self.is_valid_interrupt(t):
                return t
        return None
    
    # ──────────────────────────────────────────────────────────────────────
    # Configuration/tuning
    # ──────────────────────────────────────────────────────────────────────
    
    def set_energy_threshold(self, threshold: float) -> None:
        """Adjust energy threshold for sensitivity (0.01=sensitive, 0.05=strict)."""
        self.energy_threshold = threshold
    
    def calibrate_from_background(self, audio_bytes: bytes) -> None:
        """
        Calibrate energy threshold from a sample of background noise.
        Sets threshold to ~3x the noise energy.
        """
        if len(audio_bytes) < 2:
            return
        
        try:
            import struct
            samples = struct.unpack("<" + "h" * (len(audio_bytes) // 2), audio_bytes)
            rms = sqrt(sum(s ** 2 for s in samples) / len(samples)) / 32768.0
            self.energy_threshold = max(0.01, min(0.05, rms * 3))
            print(f"[VAD] Calibrated energy threshold to {self.energy_threshold:.4f}")
        except Exception as e:
            print(f"[VAD] Calibration failed: {e}")

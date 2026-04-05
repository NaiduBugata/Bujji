"""
REAL-TIME INTERRUPTIBLE VOICE ASSISTANT — Complete Implementation Guide

========================
PROJECT OVERVIEW
========================

This upgrade adds true real-time interruptible voice interaction to the Vignan
University counselling assistant. The system now:

 ✅ Keeps microphone ALWAYS ON (even during playback)
 ✅ Interrupts ONLY on VALID speech (not noise)
 ✅ Immediately stops audio + clears buffer on interrupt
 ✅ Never continues old responses after interruption
 ✅ Uses short, 1-2 sentence response chunks

Feels natural like Google Gemini, while respecting Azure SDK limitations.

========================
NEW MODULES CREATED
========================

1. interrupt_manager.py (core state management)
   • Global singleton interrupt state
   • Thread-safe interrupt flag + interrupt text
   • Audio queue for streaming playback
   • Methods: set_interrupt(), is_interrupted(), clear_audio_queue()

2. vad_detector.py (voice activity detection)
   • 3-stage interrupt trigger system
   • Stage 1: VAD (webrtcvad or energy-based)
   • Stage 2: Fast STT (delegate to speech_service)
   • Stage 3: TEXT VALIDATION (mandatory noise filtering)
   • Validates: min 3 chars, alpha characters, not noise words

3. voice_listening_background.py (continuous listening)
   • Background thread that runs always-on
   • Monitors mic for speech activity
   • Validates recognized text
   • Automatically signals interrupts
   • Methods: start(), stop(), pause(), resume()

4. speech_streaming_interruptible.py (interrupt-aware playback)
   • Wraps existing speech_service TTS
   • speak_chunked() for safe playback
   • Respects interrupt flags between chunks
   • Clears audio queue on interrupt

========================
MODIFIED FILES
========================

1. response_generator.py
   • Added chunk_response() - splits full response into 1-2 sentence chunks
   • Added stream_response() - generator that yields chunks with interrupt checking
   • Chunks target ~300 chars max (~15 seconds audio)

2. conversation_manager.py (to be modified)
   • Import interrupt_manager
   • Add handle_interrupt() method
   • Check interrupt state in process() method

3. counselling_main.py (to be modified)
   • Start background listener after engine init
   • Use stream_response() for generation
   • Use speak_chunked() for playback
   • Stop listener on app exit

========================
ARCHITECTURE DIAGRAM
========================

    ┌─ Background Listening Thread ─────────────────┐
    │                                                 │
    │  Microphone → PCM → VAD → STT → Validate      │
    │                                    ↓           │
    │                              interrupt_flag = True
    │                                    ↓           │
    └────────────────────→ InterruptManager ←────────┘
                               ↑         ↑
                               │         │
                               │         └──→ Audio Queue
                               │
                         Main Thread Checks
                               │
         ┌─────────────────────┼──────────────────────┐
         │                     │                      │
    Response        Playback Check         Clear State
    Generation           ↓                     ↓
         │          is_interrupted?    Reset Memory
         │               ↓              Reset Queue
         │          STOP PLAYBACK    Process New Input
         │          CLEAR QUEUE
         │          Process New
         │
    Chunk Response
         ↓
    speak_chunked()
         ↓
    For each chunk {
      if interrupted → break
      play chunk
    }

========================
REAL-TIME VOICE FLOW (with interruption)
========================

USER:  "What are the fees?" 
       ↓
[CONV_MANAGER] Process query → detect intent = "fees"
       ↓
[RESPONSE_GEN] Generate full response:
   "B.Tech CSE fees are ₹280,000 per year in annual installments..."
       ↓
[RESPONSE_GEN.chunk()] Split into chunks:
   CHUNK 1: "B.Tech CSE fees are ₹280,000 per year."
   CHUNK 2: "Annual installments are available."
   CHUNK 3: "Would you like to know about scholarships?"
       ↓
[SPEECH_INTERRUPTIBLE.speak_chunked()] Start playback:
   → CHUNK 1 sent to TTS → Audio starts playing...
   → CHUNK 2 queued
   
        [USER INTERRUPTS] "What about ECE?"
             ↓
   [BACKGROUND_LISTENER] Detects "What about ECE"
             ↓
   [VAD_DETECTOR] Validates: length ✓, alpha ✓, not noise ✓
             ↓
   [INTERRUPT_MGR] set_interrupt("What about ECE?")
             ↓
   [SPEECH_INTERRUPTIBLE] Checks interrupt_flag → BREAK
             ↓
   ✓ Audio stops immediately
   ✓ Remaining chunks (2,3) never play
   ✓ Audio queue cleared
             ↓
[CONV_MANAGER] handle_interrupt() processes "What about ECE?"
             ↓
New response generated and played normally

========================
CONFIGURATION & TUNING
========================

Voice Activity Detection (VAD):

  • aggressiveness (0-3): Higher = stricter VAD
    - 0: Most permissive (may catch background noise)
    - 1: Permissive (normal speech + some noise)
    - 2: Optimized (default, recommended)
    - 3: Strictest (may miss soft speech)
  
  Usage:
    listener = BackgroundVoiceListener(language="en", vad_aggressiveness=2)

Text Validation Thresholds:

  • Minimum text length: 3 characters (to reject "uh", "oh")
  • Must contain alphabetic characters
  • Noise word list: 40+ common fillers (English + Indic languages)
  • Repetition check: Reject if >70% same character ("aaaaa")
  
  Edit vad_detector.py → is_valid_interrupt() for custom tuning

Response Chunking:

  • Default max chunk size: 320 characters (~15 seconds at normal speech rate)
  • Adjustable: response_generator.chunk_response(text, max_chunk_chars=300)
  • Chunks split at sentence boundaries for semantic completeness

Audio Queue:

  • Default max queue depth: 128 chunks
  • Adjustable: interrupt_manager.py → InterruptManager.__init__(max_audio_queue=256)
  • Older chunks auto-dropped when queue full

========================
INTEGRATION CHECKLIST
========================

□ Copy all new files to vis/agent/:
  □ interrupt_manager.py
  □ vad_detector.py
  □ voice_listening_background.py
  □ speech_streaming_interruptible.py
  □ INTERRUPT_INTEGRATION_GUIDE.md
  □ REAL_TIME_VOICE_README.md (this file)

□ Update existing files:
  □ response_generator.py → chunk_response(), stream_response()
  □ conversation_manager.py → add interrupt handling
  □ counselling_main.py → start listener, use speak_chunked()

□ Install optional dependencies:
  □ pip install webrtcvad  (for low-latency VAD)
  □ pip install sounddevice  (for fallback audio input)
  
  Note: Both are optional; system falls back to existing imports if unavailable

□ Test the system:
  □ Run: python counselling_main.py
  □ Verify background listener starts
  □ Interrupt during playback (speak valid word)
  □ Verify playback stops immediately
  □ Verify noise does NOT interrupt (say "uhh")

□ Enable debug logging (optional):
  □ Set environment variables:
     VAD_DEBUG=1
     STATE_DEBUG=1
     INTERRUPT_DEBUG=1

========================
DEBUGGING
========================

1. Background Listener Not Starting:
   Error: "[BackgroundListener] No interrupt manager available"
   Fix: Ensure interrupt_manager.py is in vis/agent/ and importable
   
2. VAD Always Active (noise triggers easily):
   Error: Frequent false interrupts
   Fix: Increase vad_aggressiveness (use 3 instead of 2)
       Or adjust noise_words list in vad_detector.py
   
3. Interrupts Not Detected:
   Error: Speaking doesn't stop playback
   Fix: Ensure BackgroundVoiceListener is started in counselling_main.py
       Check that voice_io STT is working (test with non-interrupt flow)
   
4. Audio Dropout (silence between chunks):
   Error: Audible gaps between response chunks
   Fix: Reduce max_chunk_chars in speak_chunked()
       Check TTS latency (Azure may be slow if no key configured)
   
5. Memory Leak (audio queue grows):
   Error: Memory usage increases over time
   Fix: Ensure interrupt_mgr.clear_audio_queue() called after playback
       Check that old audio blobs are garbage collected

Debug Output Examples:

   [InterruptManager] set_interrupt('fees') →
   [BackgroundListener] Valid interrupt: 'fees'
   [SpeechChunked] Interrupted after chunk 2/5
   [ResponseGenerator] Interrupted during response generation

========================
PRODUCTION CHECKLIST
========================

Performance:
  □ Background listener CPU < 5% idle
  □ Memory overhead < 20 MB per session
  □ First sound within 500 ms
  □ Interrupt latency < 200 ms

Reliability:
  □ System handles rapid interrupts (>3 per conversation)
  □ Graceful fallback if background listener fails
  □ No crashes on invalid audio input
  □ Proper cleanup on app exit

User Experience:
  □ Response chunks feel natural (1-2 sentences)
  □ Noise does not interrupt
  □ Interrupt processing smooth and fast
  □ No "phantom" interrupts on silence

Monitoring:
  □ Log all valid interrupts for analytics
  □ Track false positive rate (noise vs valid)
  □ Monitor TTS latency by language
  □ Alert if background listener crashes

========================
TROUBLESHOOTING MATRIX
========================

[ Issue ]                      [ Cause ]                  [ Solution ]
─────────────────────────────────────────────────────────────────────────
Frequent false interrupts      VAD too sensitive          ↑ aggressiveness
System ignores valid speech    VAD too strict             ↓ aggressiveness
Slow first audio chunk         Azure SDK slow startup     Use cached voices
Memory growing over time       Audio queue not cleared    Call clear_audio_queue()
Mic input not working          voice_io not initialized   Check voice_io.py
Interrupt text empty           STT failed                 Check STT config
App crashes on startup         Missing vad_detector       pip install webrtcvad
Audio playback errors          pygame/simpleaudio failed  Check audio deps

========================
DEPENDENCIES
========================

Required (already installed):
  • threading (stdlib)
  • re (stdlib)
  • typing (stdlib)
  • interrupt_manager, vad_detector, voice_listening_background (provided)

Optional (recommended):
  • webrtcvad (better VAD accuracy)
  • sounddevice (audio input fallback)

Optional (already in system):
  • speech_service (Azure TTS)
  • voice_io (mic input via PyAudio/sounddevice)
  • response_generator (response generation)
  • conversation_manager (dialogue flow)

Installation:
  pip install webrtcvad sounddevice    # optional but recommended

========================
API REFERENCE
========================

--- interrupt_manager.py ---

get_interrupt_manager() → InterruptManager
  Returns global singleton instance

InterruptManager.set_interrupt(text: str)
  Signal valid speech detected; trigger interrupt

InterruptManager.is_interrupted() → bool
  Check if interrupt flag is set

InterruptManager.get_interrupt_text() → Optional[str]
  Get recognized text that triggered interrupt

InterruptManager.clear()
  Reset all interrupt state

InterruptManager.enqueue_audio(chunk: bytes)
InterruptManager.dequeue_audio() → Optional[bytes]
InterruptManager.has_audio() → bool
  Audio queue management for streaming

--- vad_detector.py ---

VADDetector(lang_code: str, aggressiveness: int)
  Create detector; aggressiveness 0-3

VADDetector.detect_voice_activity(audio_bytes, sample_rate=16000) → bool
  Detect if audio contains speech

VADDetector.is_valid_interrupt(text: str) → bool
  MANDATORY: Validate interrupt text (Stage 3)

VADDetector.find_first_valid_text(texts: list[str]) → Optional[str]
  Find first valid text from list of candidates

VADDetector.set_energy_threshold(threshold: float)
  Tune energy-based VAD sensitivity

--- voice_listening_background.py ---

BackgroundVoiceListener(language: str, vad_aggressiveness: int)
  Create background listener

BackgroundVoiceListener.start()
  Start listening thread (safe to call while running)

BackgroundVoiceListener.stop(timeout: float = 2.0)
  Stop listening thread

BackgroundVoiceListener.pause() / .resume()
  Pause/resume listening temporarily

BackgroundVoiceListener.get_stats() → dict
  Get listener statistics

start_background_listening(language: str) → BackgroundVoiceListener
  Convenience function to start global listener

stop_background_listening()
  Stop global listener

--- speech_streaming_interruptible.py ---

speak_interruptible(text: str, lang_code: str, on_chunk_callback)
  Speak text with interrupt awareness

speak_chunked(chunks: list[str], lang_code: str) → bool
  Speak chunk list; returns True if completed, False if interrupted

get_voice_info(lang_code: str) → dict
  Get voice configuration for language

--- response_generator.py (new methods) ---

ResponseGenerator.chunk_response(full_response: str, max_chunk_chars=320) → list[str]
  Split response into chunks

ResponseGenerator.stream_response(intent, retrieval, memory, user_text) → Iterator[str]
  Generate response as stream of chunks (respects interrupt flag)

========================
TESTING
========================

Unit Tests (vis/agent/test_*.py):
  
  test_vad_detector.py:
    • Test is_valid_interrupt() with various inputs
    • Test noise word filtering
    • Test energy-based VAD
  
  test_interrupt_manager.py:
    • Test set_interrupt() / is_interrupted()
    • Test audio queue operations
    • Test thread safety
  
  test_response_chunking.py:
    • Test chunk_response() with various lengths
    • Test sentence boundary detection
    • Test edge cases (very long sentences, short responses)

Integration Tests:
  
  test_interrupt_flow.py:
    • Start background listener
    • Generate response
    • Simulate interrupt mid-playback
    • Verify audio stops and new input processed

End-to-End Tests:
  
  Run counselling_main.py manually and:
    1. Test interrupt with valid speech
    2. Test noise rejection (no false positives)
    3. Test rapid consecutive interrupts
    4. Test cross-language interruption (speak Telugu during English response)

========================
KNOWN LIMITATIONS
========================

1. Interrupt Text Unavailable:
   If STT fails to recognize, interrupt may trigger without text.
   Handled: interrupt_text will be None, conversation manager uses empty input.

2. Azure STT Latency:
   First recognition result may take 500+ ms.
   Workaround: Use Fast Audio Streaming mode or reduce patience timeout.

3. Overlapping Speech:
   If user speaks simultaneously with assistant, detection may be delayed.
   By design: Interrupt waits for audio to end before recognition starts.

4. Low Microphone Volume:
   Energy-based VAD may fail with poor audio input.
   Solution: Use webrtcvad (more robust) or adjust energy_threshold.

5. Multiple Users:
   System is single-user; interrupt from any mic input.
   Workaround: Use speech recognition confidence scores to filter out faint sounds.

========================
FUTURE ENHANCEMENTS
========================

□ Confidence scores for interrupt text (reject if StDeviation < 0.7)
□ Per-branch placement stats query optimization
□ Multilingual interrupt response (e.g., user says "ఫీజు" during English response)
□ Adaptive sensitivity: learn from conversation history
□ Analytics: Track interrupts by topic/time-of-day
□ Barge-in detection: Resume assistant speech if user is silent > 1s
□ Voice print enrollment: Personalized voice recognition
□ Streaming TTS cost optimization: Cache + serve to mobile client

========================
SUPPORT & CONTRIBUTIONS
========================

Issues:
  • Check TROUBLESHOOTING MATRIX above
  • Enable debug logging (VAD_DEBUG=1, etc)
  • Check conversational_manager.py for state conflicts

Contributions:
  • Extend vad_detector.NOISE_WORDS with regional dialects
  • Improve chunk_response() for better sentence boundary detection
  • Add unit tests in test_*.py files
  • Benchmark performance on different hardware

Contact:
  Senior AI Systems Engineer
  Focus: Real-time voice interaction, low-latency TTS, interrupt handling

"""

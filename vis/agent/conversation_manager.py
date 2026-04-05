"""Conversation Manager — structured counselling flow with language session lock.

Design goals:
1. Ask language once at session start and lock it for the full session.
2. Follow a deterministic counselling state machine.
3. Retrieve only topic-relevant information for each counselling stage.
"""

import re
import os
from typing import Optional, TYPE_CHECKING

from memory_manager import ConversationMemory
from intent_detector import IntentDetector
from query_normalizer import QueryNormalizer
from retrieval_engine import RetrievalEngine
from response_generator import _best_snippet, _build_address, _get_courses

try:
    from verified_financial_dataset import format_verified_answer
except Exception:
    format_verified_answer = None  # type: ignore

if TYPE_CHECKING:
    from voice_io import VoiceIO


STATE_DEBUG = os.getenv("STATE_DEBUG", "0").strip().lower() not in {"0", "false", "no", "off"}


class ConversationManager:
    """Orchestrates every turn of the counselling conversation."""

    STATES = [
        "GREETING",
        "NAME_COLLECTION",
        "EDUCATION_BACKGROUND",
        "COURSE_INTEREST",
        "COURSE_SUGGESTION",
        "COURSE_EXPLANATION",
        "FEES_INFORMATION",
        "SCHOLARSHIP_INFORMATION",
        "HOSTEL_INFORMATION",
        "PLACEMENT_INFORMATION",
        "ADMISSION_GUIDANCE",
    ]

    _STATE_INTENT = {
        "FEES_INFORMATION": "fees",
        "SCHOLARSHIP_INFORMATION": "scholarships",
        "HOSTEL_INFORMATION": "hostel",
        "PLACEMENT_INFORMATION": "placements",
        "ADMISSION_GUIDANCE": "admission",
    }

    _QA_INTENTS = {
        "admission", "courses", "fees", "hostel", "transport", "labs", "placements",
        "scholarships", "prospectus", "campus", "documents", "contact",
        "research", "international",
    }

    _STATE_ALLOWED_INTENTS = {
        "FEES_INFORMATION": {"fees"},
        "SCHOLARSHIP_INFORMATION": {"scholarships"},
        "HOSTEL_INFORMATION": {"hostel"},
        "PLACEMENT_INFORMATION": {"placements"},
        "ADMISSION_GUIDANCE": {"admission", "documents", "contact", "prospectus"},
    }

    _STATE_TOPIC_KEYWORDS = {
        "FEES_INFORMATION": {
            "fee", "fees", "tuition", "cost", "amount", "charge", "charges",
            "admission fee", "course fee", "payment", "payments", "installment", "installments",
            "bus fee", "ఫీజు", "ఫీజులు", "రుసుము", "చార్జ్", "చార్జీలు", "చెల్లింపు",
            "फीस", "शुल्क", "भुगतान", "पेमेंट",
        },
        "SCHOLARSHIP_INFORMATION": {"scholarship", "scholarships", "waiver", "reimbursement", "merit", "eamcet"},
        "HOSTEL_INFORMATION": {
            "hostel", "hostels", "room", "rooms", "mess", "accommodation", "ac", "non-ac", "non ac",
            "హాస్టల్", "హాస్టెల్", "హాస్టల్ ఫీజు", "हॉस्टल", "होस्टल", "हॉस्टल फीस",
        },
        "PLACEMENT_INFORMATION": {"placement", "placements", "package", "packages", "recruiter", "recruiters", "job", "training"},
        "ADMISSION_GUIDANCE": {"admission", "apply", "application", "document", "documents", "certificate", "counselling", "rank"},
    }

    _INTENT_FLOW_FOLLOWUPS = {
        "courses": {
            "te": "మీకు ఈ కోర్సులో careers లేదా admissions గురించి తెలుసుకోవాలా?",
            "en": "Would you like to know about careers or admissions in this course?",
        },
        "fees": {
            "te": "మీకు scholarships గురించి కూడా తెలుసుకోవాలా?",
            "en": "Would you like to know about scholarships as well?",
        },
        "placements": {
            "te": "మీకు companies లేదా package ranges గురించి తెలుసుకోవాలా?",
            "en": "Would you like to know about companies or package ranges?",
        },
        "scholarships": {
            "te": "మీ అర్హత చెక్ చేయాలా? మీ ర్యాంక్ చెబితే నేను అంచనా చెప్పగలను.",
            "en": "Would you like me to check your scholarship eligibility from your rank?",
        },
        "hostel": {
            "te": "మీకు హాస్టల్ ఫీజులు లేదా సదుపాయాల గురించి వివరంగా తెలుసుకోవాలా?",
            "en": "Would you like details about hostel fees or facilities?",
        },
        "admission": {
            "te": "మీకు admissions కి అవసరమైన documents గురించి తెలుసుకోవాలా?",
            "en": "Would you like to know the required admission documents?",
        },
    }

    _LANG_MAP = {
        "english": "english",
        "eng": "english",
        "telugu": "telugu",
        "tel": "telugu",
        "తెలుగు": "telugu",
        "hindi": "hindi",
        "hin": "hindi",
        "हिंदी": "hindi",
        "tamil": "tamil",
        "tam": "tamil",
        "தமிழ்": "tamil",
        "kannada": "kannada",
        "kan": "kannada",
        "ಕನ್ನಡ": "kannada",
        "malayalam": "malayalam",
        "mal": "malayalam",
        "മലയാളം": "malayalam",
        "marathi": "marathi",
        "mar": "marathi",
        "मराठी": "marathi",
        "bengali": "bengali",
        "ben": "bengali",
        "বাংলা": "bengali",
        "gujarati": "gujarati",
        "guj": "gujarati",
        "ગુજરાતી": "gujarati",
    }

    _VOICE_KEYWORDS = {"voice", "speak", "mic", "microphone", "audio", "talk"}
    _TEXT_KEYWORDS = {"text", "type", "typing", "keyboard", "write"}
    _SWITCH_KEYWORDS = {"switch", "change", "enable", "use", "turn", "mode"}

    def __init__(self, retrieval_engine: RetrievalEngine) -> None:
        self.memory = ConversationMemory()
        self.intent_detector = IntentDetector()
        self.normalizer = QueryNormalizer()
        self.retrieval = retrieval_engine
        self.voice_io: Optional["VoiceIO"] = None
        self._skip_style_enforcement_once = False
        self._preserve_literal_response_once = False
        self._awaiting_resume_followup = False

    # ------------------------------------------------------------------
    # Public: process one user turn
    # ------------------------------------------------------------------

    def process(self, raw_input: str) -> str:
        """Full pipeline with language lock + deterministic state flow."""
        self._skip_style_enforcement_once = False
        self._preserve_literal_response_once = False
        if not raw_input or not raw_input.strip():
            if not self.memory.language_locked:
                return self._language_prompt()
            return self._finalize_response("I did not catch that clearly. Please continue.")

        # 0. Language must be selected once at session start.
        if not self.memory.language_locked:
            response = self._handle_language_selection(raw_input)
            response = self._finalize_response(response)
            self.memory.add_user_turn(raw_input)
            self.memory.add_assistant_turn(response)
            return response

        # 1. Allow voice/text mode switches, but keep language locked.
        switch_response = self._handle_mode_switch(raw_input)
        if switch_response is not None:
            switch_response = self._finalize_response(switch_response)
            self.memory.add_user_turn(raw_input)
            self.memory.add_assistant_turn(switch_response)
            return switch_response

        # 2. Keep style language pinned to selected session language.
        self.memory.language_style = self.memory.session_language or "english"

        # 2b. Self-heal state from already-collected metadata (prevents repeats).
        self._sync_state_with_collected_metadata()

        # 2c. Name collection still supports question-first behaviour.
        if self.memory.conversation_state == "NAME_COLLECTION":
            normalized = self.normalizer.normalize(raw_input)
            self._update_memory(raw_input, normalized)

            detected_intent = self._keyword_intent_from_raw(raw_input) or self.intent_detector.detect(normalized)
            if detected_intent == "farewell":
                response = self._farewell_message()
                response = self._finalize_response(response)
                self.memory.add_user_turn(raw_input)
                self.memory.add_assistant_turn(response)
                return response

            question_first = self._handle_question_priority(raw_input, normalized, detected_intent)
            if question_first is not None:
                question_first = self._finalize_response(question_first)
                self.memory.add_user_turn(raw_input)
                self.memory.add_assistant_turn(question_first)
                return question_first

            self._state_log("[STATE] NAME_COLLECTION")
            self._state_log(f"[INPUT] {raw_input}")
            response = self._handle_name_collection_input(raw_input)
            response = self._finalize_response(response)
            self.memory.add_user_turn(raw_input)
            self.memory.add_assistant_turn(response)
            return response

        # 3. Update profile memory.
        normalized = self.normalizer.normalize(raw_input)
        self._update_memory(raw_input, normalized)
        self._sync_state_with_collected_metadata()

        # 4. Handle farewell directly.
        detected_intent = self._keyword_intent_from_raw(raw_input) or self.intent_detector.detect(normalized)
        if detected_intent == "farewell":
            self._awaiting_resume_followup = False
            response = self._farewell_message()
            response = self._finalize_response(response)
            self.memory.add_user_turn(raw_input)
            self.memory.add_assistant_turn(response)
            return response

        if self._awaiting_resume_followup:
            if self._should_apply_resume_followup(raw_input, normalized):
                self._awaiting_resume_followup = False
                response = self._advance_state(raw_input, normalized, detected_intent)
                response = self._finalize_response(response)
                self.memory.add_user_turn(raw_input)
                self.memory.add_assistant_turn(response)
                return response
            if not self._is_low_information_reply(raw_input):
                self._awaiting_resume_followup = False

        question_first = self._handle_question_priority(raw_input, normalized, detected_intent)
        if question_first is not None:
            self._awaiting_resume_followup = False
            question_first = self._finalize_response(question_first)
            self.memory.add_user_turn(raw_input)
            self.memory.add_assistant_turn(question_first)
            return question_first

        # 5. Execute strict counselling state machine.
        response = self._advance_state(raw_input, normalized, detected_intent)
        response = self._finalize_response(response)

        self.memory.add_user_turn(raw_input)
        self.memory.add_assistant_turn(response)
        return response

    def _state_log(self, message: str) -> None:
        if STATE_DEBUG:
            print(message)

    def _handle_name_collection_input(self, raw_input: str) -> str:
        """Capture user name from NAME_COLLECTION turn without retrieval."""
        if self.memory.collected_name and self.memory.user_name:
            self._state_log("[STATE UPDATE] user_name already present")
            self._state_log("[STATE] EDUCATION_BACKGROUND")
            self.memory.conversation_state = "EDUCATION_BACKGROUND"
            self.memory.pending_question = "stream"
            addr = _build_address(self.memory.user_name, self.memory.language_style)
            if self._is_telugu_session():
                return (
                    f"ధన్యవాదాలు, {addr}.\n"
                    "మీరు ఇంటర్మీడియట్‌లో ఏ గ్రూప్ చదివారో చెబుతారా? MPC, BiPC, CEC, MEC, లేక డిప్లొమా?"
                )
            return (
                f"Thank you, {addr}.\n"
                "May I know which group you studied in Intermediate? MPC, BiPC, CEC, MEC, or Diploma?"
            )

        name = self._extract_name_for_collection(raw_input)
        if not name:
            # Ask once more if STT output is too noisy to infer a name.
            if self._is_telugu_session():
                return "మీ పేరు స్పష్టంగా వినిపించలేదు. ఇంకోసారి మీ పేరు చెబుతారా?"
            return "I didn't catch your name clearly. May I know your name once again, please?"

        response = self._store_name_and_continue(name)
        self._state_log("[STATE UPDATE] user_name stored")
        self._state_log("[STATE] EDUCATION_BACKGROUND")
        return response

    # ------------------------------------------------------------------
    # Session language lock
    # ------------------------------------------------------------------

    def opening_message(self) -> str:
        """Initial prompt: force explicit language selection."""
        msg = self._language_prompt()
        self.memory.pending_question = "session_language"
        self.memory.add_assistant_turn(msg)
        return msg

    def _language_prompt(self) -> str:
        return (
            "నమస్కారం! విజ్ఞాన్ యూనివర్సిటీ అడ్మిషన్ సపోర్ట్‌కి స్వాగతం.\n"
            "మీకు కోర్సులు, ఫీజులు, స్కాలర్షిప్స్, హాస్టల్, ప్లేస్‌మెంట్స్ వంటి వివరాలు అందించగలను.\n"
            "దయచేసి మీకు కావాల్సిన భాషను ఎంచుకోండి:\n"
            "తెలుగు\n"
            "English"
        )

    def _handle_language_selection(self, text: str) -> str:
        lang = self._detect_language_choice(text)
        if not lang:
            return (
                "I could not identify the language selection.\n"
                + self._language_prompt()
            )

        self.memory.session_language = lang
        self.memory.language_style = lang
        self.memory.language_locked = True
        self.memory.conversation_state = "NAME_COLLECTION"
        self.memory.pending_question = "name"

        if self.voice_io is not None:
            self.voice_io.set_language(lang)

        if lang == "telugu":
            self._skip_style_enforcement_once = True
            self._preserve_literal_response_once = True
            return (
                "ఇప్పటి నుండి మీతో సంభాషణ పూర్తిగా తెలుగులో కొనసాగుతుంది.\n"
                "ముందుగా మీ పేరు చెప్పగలరా?"
            )

        return (
            f"Certainly. I will continue in {lang.title()} for this session.\n\n"
            "I'm here to help you with admissions, courses, fees, hostel, or placements.\n"
            "May I know your name, please?"
        )

    def _detect_language_choice(self, text: str) -> Optional[str]:
        lower = text.strip().lower()
        tokens = re.findall(r"[\w\u0900-\u0D7F\u0980-\u09FF\u0A80-\u0AFF]+", lower)
        for token in tokens:
            if token in self._LANG_MAP:
                return self._LANG_MAP[token]
        for token, lang in self._LANG_MAP.items():
            if len(token) >= 4 and token in lower:
                return lang
        return None

    def _is_telugu_session(self) -> bool:
        return (self.memory.session_language or self.memory.language_style) == "telugu"

    @staticmethod
    def _contains_telugu_script(text: str) -> bool:
        return bool(re.search("[\u0C00-\u0C7F]", text or ""))

    @staticmethod
    def _contains_english_words(text: str) -> bool:
        return bool(re.search(r"\b[A-Za-z]{3,}\b", text or ""))

    @staticmethod
    def _is_mostly_english(text: str) -> bool:
        tokens = re.findall(r"[A-Za-z]+|[\u0C00-\u0C7F]+", text or "")
        if not tokens:
            return False
        english = sum(1 for token in tokens if re.fullmatch(r"[A-Za-z]+", token))
        telugu = sum(1 for token in tokens if re.fullmatch(r"[\u0C00-\u0C7F]+", token))
        if telugu == 0:
            return english > 0
        return english >= (telugu * 2)

    def _translate_to_telugu(self, text: str) -> Optional[str]:
        try:
            from deep_translator import GoogleTranslator
            translated = GoogleTranslator(source="auto", target="te").translate(text)
            return translated.strip() if translated else None
        except Exception:
            return None

    def _localize_telugu_terms(self, text: str) -> str:
        """Best-effort conversion of common English counselling terms into Telugu."""
        localized = (text or "").strip()
        if not localized:
            return localized

        replacements = [
            (r"\bCSE\b", "సీఎస్‌ఈ"),
            (r"\bECE\b", "ఈసీఈ"),
            (r"\bEEE\b", "ఈఈఈ"),
            (r"\bAIML\b", "ఏఐఎంఎల్"),
            (r"\bAI\s*[&/]\s*ML\b", "ఏఐఎంఎల్"),
            (r"\bIT\b", "ఐటీ"),
            (r"\bMBA\b", "ఎంబీఏ"),
            (r"\bMCA\b", "ఎంసీఏ"),
            (r"\badmission\s+fee\b", "అడ్మిషన్ ఫీజు"),
            (r"\btuition\s+fee\b", "ట్యూషన్ ఫీజు"),
            (r"\bfee\s+details\b", "ఫీజు వివరాలు"),
            (r"\bpayment\s+options\b", "చెల్లింపు ఎంపికలు"),
            (r"\btraining\s+support\b", "శిక్షణ సహాయం"),
            (r"\bstudent\s+services\b", "విద్యార్థి సేవలు"),
            (r"\bcareer\s+guidance\b", "కెరీర్ మార్గదర్శకత"),
            (r"\bstep\s+by\s+step\b", "దశల వారీగా"),
            (r"\bbranch\b", "బ్రాంచ్"),
            (r"\bcourse\b", "కోర్స్"),
            (r"\bcourses\b", "కోర్సులు"),
            (r"\bprogram\b", "ప్రోగ్రామ్"),
            (r"\bprograms\b", "ప్రోగ్రామ్‌లు"),
            (r"\bscholarship\b", "స్కాలర్‌షిప్"),
            (r"\bscholarships\b", "స్కాలర్‌షిప్‌లు"),
            (r"\bhostel\b", "హాస్టల్"),
            (r"\bfacilities\b", "సదుపాయాలు"),
            (r"\bfacility\b", "సదుపాయం"),
            (r"\bdetails\b", "వివరాలు"),
            (r"\boptions\b", "ఎంపికలు"),
            (r"\bpayment\b", "చెల్లింపు"),
            (r"\bcareer\b", "కెరీర్"),
            (r"\badmission\b", "అడ్మిషన్"),
            (r"\btuition\b", "ట్యూషన్"),
            (r"\bfee\b", "ఫీజు"),
            (r"\bfees\b", "ఫీజులు"),
            (r"\bAC\b", "ఏసీ"),
            (r"\bNon-AC\b", "నాన్-ఏసీ"),
        ]

        for pattern, replacement in replacements:
            localized = re.sub(pattern, replacement, localized, flags=re.IGNORECASE)

        return localized

    def _sanitize_internal_language(self, text: str) -> str:
        """Remove internal/system wording from user-facing responses."""
        cleaned = (text or "").strip()
        if not cleaned:
            return cleaned

        if self._is_telugu_session():
            replacements = {
                r"structured financial dataset": "అధికారిక ఫీజు వివరాలు",
                r"structured fee data": "అధికారిక ఫీజు వివరాలు",
                r"structured hostel data": "అధికారిక హాస్టల్ వివరాలు",
                r"structured transport data": "అధికారిక ట్రాన్స్పోర్ట్ వివరాలు",
            }
        else:
            replacements = {
                r"structured financial dataset": "official fee records",
                r"structured fee data": "official fee records",
                r"structured hostel data": "official hostel records",
                r"structured transport data": "official transport records",
            }

        for pattern, replacement in replacements.items():
            cleaned = re.sub(pattern, replacement, cleaned, flags=re.IGNORECASE)

        return cleaned

    def _fallback_telugu_response(self, text: str) -> str:
        """Local Telugu fallback when online translation is unavailable."""
        source = (text or "").strip()
        lower = source.lower()
        course = self._extract_course_choice(source, []) or self.memory.profile.preferred_course
        amounts = [match.replace(" ", "") for match in re.findall(r"₹\s?\d[\d,]*", source)]

        if any(token in lower for token in ("fee", "fees", "tuition", "cost", "amount", "admission fee", "ఫీజు", "రుసుము")):
            if len(amounts) >= 2:
                course_label = f"{course} కోర్సుకు " if course else "ఈ కోర్సుకు "
                return (
                    f"{course_label}అడ్మిషన్ ఫీజు {amounts[0]} ఉంటుంది. "
                    f"ట్యూషన్ ఫీజు సంవత్సరానికి {amounts[1]} ఉంటుంది. "
                    "ఇంకా ఫీజు రాయితీలు లేదా చెల్లింపు విధానాలు కూడా చెప్పాలా?"
                )
            if amounts:
                course_label = f"{course} కోర్సుకు " if course else "ఈ కోర్సుకు "
                return (
                    f"{course_label}ఫీజు సుమారు {amounts[0]} ఉంటుంది. "
                    "ఖచ్చితమైన అడ్మిషన్, ట్యూషన్ విభజన కూడా వెంటనే చెబుతాను."
                )
            return "ఈ కోర్సుకు అధికారిక ఫీజు వివరాలు చెబుతాను. మీరు కోర్స్ పేరు చెబుతారా?"

        if course and any(token in lower for token in ("course", "program", "engineering", "curriculum", "career", "industry", "learning")):
            return (
                f"{course} అనేది పరిశ్రమకు సిద్ధం చేసే అభ్యాసానికి ఉపయోగపడే కోర్స్. "
                "ఇందులో ప్రధాన సబ్జెక్టులు మరియు ప్రాక్టికల్ శిక్షణ ఉంటాయి. "
                "ఈ కోర్స్ ద్వారా సాఫ్ట్‌వేర్, కోర్, ఉన్నత చదువుల వంటి కెరీర్ అవకాశాలు ఉంటాయి. "
                "ఈ కోర్స్ ఫీజు వివరాలు కూడా చెప్పాలా?"
            )

        if any(token in lower for token in ("hostel", "mess", "ac", "non-ac", "facility", "facilities")):
            return (
                "హాస్టల్‌లో ఏసీ, నాన్-ఏసీ ఎంపికలు, మెస్, మరియు ప్రాథమిక సదుపాయాలు అందుబాటులో ఉంటాయి. "
                "మీకు కావాలంటే ఫీజు వివరాలు కూడా చెబుతాను."
            )

        if any(token in lower for token in ("placement", "placements", "job", "career", "recruit", "lpa")):
            return (
                "ప్లేస్‌మెంట్ శిక్షణ మరియు కంపెనీల నియామక సహాయం గురించి స్పష్టంగా గైడ్ చేస్తాను. "
                "మీ బ్రాంచ్‌కు సంబంధించిన అవకాశాలు కూడా చెబుతాను."
            )

        return "మీ ప్రశ్నకు సహాయం చేస్తాను. మీరు కోర్స్ లేదా టాపిక్ పేరు చెబితే వివరంగా చెబుతాను."

    def _finalize_response(self, text: str) -> str:
        """Apply final language/style normalization before returning a response."""
        if not (text or "").strip():
            return text

        finalized = self._sanitize_internal_language(text.strip())

        if self._skip_style_enforcement_once:
            self._skip_style_enforcement_once = False
            self._preserve_literal_response_once = False
            return finalized

        if self._is_telugu_session():
            has_telugu = self._contains_telugu_script(finalized)
            has_english = self._contains_english_words(finalized)
            needs_telugu = (not has_telugu) or has_english
            if needs_telugu:
                translated = self._translate_to_telugu(finalized)
                if translated and self._contains_telugu_script(translated):
                    finalized = translated
                elif self._preserve_literal_response_once:
                    # Keep authoritative workbook text if translation is unavailable.
                    finalized = finalized
                elif not has_telugu:
                    finalized = self._fallback_telugu_response(finalized)
                else:
                    # Preserve response intent if translation is unavailable,
                    # while reducing English leakage in Telugu sessions.
                    finalized = self._localize_telugu_terms(finalized)

            finalized = self._localize_telugu_terms(finalized)

        finalized = self._sanitize_internal_language(finalized)

        return self._enforce_medium_counsellor_style(finalized)

    def _enforce_medium_counsellor_style(self, text: str) -> str:
        """Keep answers clear, conversational, and medium-length (3-5 sentences)."""
        normalized = re.sub(r"\s+", " ", (text or "").strip())
        if not normalized:
            return normalized

        sentences = self._sentence_list(normalized)
        if not sentences:
            return normalized

        # Keep responses concise while avoiding one-line robotic answers.
        bridge_markers = (
            "coming back to our discussion",
            "మన counselling flow ని కొనసాగిస్తే",
            "మన counselling discussion కి తిరిగి వస్తే",
        )
        bridge_idx = next(
            (
                i for i, sentence in enumerate(sentences)
                if any(marker in sentence.lower() for marker in bridge_markers)
            ),
            -1,
        )

        if len(sentences) > 5:
            if bridge_idx != -1:
                head = sentences[:3]
                tail = sentences[bridge_idx:bridge_idx + 2]
                sentences = (head + tail)[:5]
            else:
                sentences = sentences[:5]

        while len(sentences) < 3:
            supporting = self._supportive_sentence_for_context(normalized)
            if supporting in sentences:
                break
            sentences.append(supporting)

        if not self._has_gentle_followup(sentences):
            sentences.append(self._default_followup_sentence())

        if len(sentences) > 5:
            # Preserve a gentle follow-up while trimming to the 3-5 sentence target.
            followup = sentences[-1]
            sentences = sentences[:4] + [followup]

        return self._join_sentences(sentences)

    def _has_gentle_followup(self, sentences: list[str]) -> bool:
        tail = " ".join(sentences[-2:])
        tail_lower = tail.lower()
        if "?" in tail:
            return True
        cues = (
            "would you like", "shall i", "if you want", "let me know", "do you want",
            "మీకు కావాలంటే", "ఇంకా వివరాలు", "చెప్పాలా", "తెలుసుకోవాలనుకుంటున్నారా",
            "क्या आप", "और जानकारी",
        )
        return any(cue in tail_lower for cue in cues)

    def _supportive_sentence_for_context(self, text: str) -> str:
        lower = (text or "").lower()
        if any(k in lower for k in ("fee", "fees", "tuition", "admission fee", "₹", "rs", "ఫీజు", "शुल्क")):
            if self._is_telugu_session():
                return "ఖచ్చితమైన మొత్తాలు అధికారిక ఫీజు వివరాల ఆధారంగా మాత్రమే చెబుతాను."
            return "I will share only verified amounts from official fee records."

        if any(k in lower for k in ("hostel", "facility", "facilities", "campus", "lab", "library", "sports", "placement", "placements", "హాస్టల్", "సదుపాయాలు")):
            if self._is_telugu_session():
                return "సదుపాయాలు, శిక్షణ సహాయం, మరియు విద్యార్థి సేవల గురించి కూడా స్పష్టంగా చెబుతాను."
            return "I can also explain facilities, training support, and student services in brief."

        if self._is_telugu_session():
            return "మీ లక్ష్యానికి సరిపోయే కోర్స్, అడ్మిషన్, మరియు కెరీర్ మార్గదర్శకతను దశల వారీగా చెబుతాను."
        return "I can guide you step by step with courses, admissions, and career planning."

    def _default_followup_sentence(self) -> str:
        if self._is_telugu_session():
            return "మీకు కావాలంటే, ఇంకా వివరాలు కూడా చెప్పాలా?"
        return "If you want, I can also share more details."

    # ------------------------------------------------------------------
    # State machine
    # ------------------------------------------------------------------

    def _advance_state(self, raw: str, normalized: str, detected_intent: str) -> str:
        state = self.memory.conversation_state

        if state == "GREETING":
            self.memory.conversation_state = "NAME_COLLECTION"
            self.memory.pending_question = "name"
            if self._is_telugu_session():
                return "ముందుగా మీ పేరు చెబుతారా?"
            return "May I know your name, please?"

        if state == "NAME_COLLECTION":
            return self._state_name_collection(raw, normalized)

        if state == "EDUCATION_BACKGROUND":
            return self._state_education_background(raw, normalized)

        if state == "COURSE_INTEREST":
            return self._state_course_interest(raw, normalized)

        if state == "COURSE_SUGGESTION":
            return self._state_course_suggestion(raw, normalized)

        if state == "COURSE_EXPLANATION":
            return self._state_course_explanation(raw, normalized)

        if state == "FEES_INFORMATION":
            return self._state_topic_info(raw, "FEES_INFORMATION", detected_intent)

        if state == "SCHOLARSHIP_INFORMATION":
            return self._state_topic_info(raw, "SCHOLARSHIP_INFORMATION", detected_intent)

        if state == "HOSTEL_INFORMATION":
            return self._state_topic_info(raw, "HOSTEL_INFORMATION", detected_intent)

        if state == "PLACEMENT_INFORMATION":
            return self._state_topic_info(raw, "PLACEMENT_INFORMATION", detected_intent)

        return self._state_topic_info(raw, "ADMISSION_GUIDANCE", detected_intent)

    def _state_name_collection(self, raw: str, normalized: str) -> str:
        if self.memory.collected_name and self.memory.profile.name:
            self.memory.pending_question = "stream"
            self.memory.conversation_state = "EDUCATION_BACKGROUND"
            addr = _build_address(self.memory.profile.name, self.memory.language_style)
            if self._is_telugu_session():
                self._skip_style_enforcement_once = True
                self._preserve_literal_response_once = True
                return (
                    f"సంతోషం {addr or self.memory.profile.name}!\n"
                    "మీరు ఇంటర్మీడియట్‌లో ఏ గ్రూప్ చదివారు? (MPC / BiPC / Commerce)"
                )
            return (
                f"Thank you, {addr}.\n"
                "May I know which group you studied in Intermediate? MPC, BiPC, CEC, MEC, or Diploma?"
            )

        name = self._extract_bare_name(raw) or self.intent_detector.extract_name(raw + " " + normalized)
        if not name:
            self.memory.pending_question = "name"
            if self._is_telugu_session():
                return "మీ పేరు చెబితే, నేను మీకు ఇంకా బాగా గైడ్ చేయగలను."
            return "May I know your name, please? That will help me guide you properly."

        return self._store_name_and_continue(name)

    def _state_education_background(self, raw: str, normalized: str) -> str:
        stream = self.intent_detector.detect_stream(raw + " " + normalized)
        if not stream:
            self.memory.pending_question = "stream"
            if self._is_telugu_session():
                return (
                    "పర్లేదు, నేను స్టెప్ బై స్టెప్ గైడ్ చేస్తాను.\n"
                    "మీరు ఇంటర్మీడియట్‌లో ఏ గ్రూప్ చదివారు? (MPC / BiPC / Commerce)"
                )
            return (
                "Don't worry, I'll guide you step by step.\n"
                "Which group did you study in Intermediate? MPC, BiPC, CEC, MEC, or Diploma?"
            )

        self.memory.set_stream(stream)
        self.memory.pending_question = "interest"
        self.memory.conversation_state = "COURSE_INTEREST"

        addr = _build_address(self.memory.profile.name, self.memory.language_style)
        if addr:
            if self._is_telugu_session():
                if (stream or "").upper() == "MPC":
                    self._skip_style_enforcement_once = True
                    self._preserve_literal_response_once = True
                    return (
                        "బాగుంది! MPC స్టూడెంట్స్‌కి చాలా మంచి కోర్సులు ఉన్నాయి.\n"
                        "మీ ఆసక్తి ఏ ఫీల్డ్‌లో ఉంది?\n"
                        "Software / IT\n"
                        "Core Engineering\n"
                        "Management\n"
                        "Science"
                    )
                return (
                    f"సరే, {addr}.\n"
                    f"{stream} బ్యాక్‌గ్రౌండ్ ఉంటే, మీకు ఏ ఫీల్డ్ మీద ఆసక్తి ఉంది? సాఫ్ట్‌వేర్, కోర్ ఇంజినీరింగ్, రీసెర్చ్, లేదా మేనేజ్‌మెంట్?"
                )
            return (
                f"Thank you, {addr}.\n"
                f"With a {stream} background, which field are you interested in? Software, core engineering, research, or management?"
            )
        if self._is_telugu_session():
            if (stream or "").upper() == "MPC":
                self._skip_style_enforcement_once = True
                self._preserve_literal_response_once = True
                return (
                    "బాగుంది! MPC స్టూడెంట్స్‌కి చాలా మంచి కోర్సులు ఉన్నాయి.\n"
                    "మీ ఆసక్తి ఏ ఫీల్డ్‌లో ఉంది?\n"
                    "Software / IT\n"
                    "Core Engineering\n"
                    "Management\n"
                    "Science"
                )
            return (
                f"{stream} బ్యాక్‌గ్రౌండ్ ఉంటే, మీకు ఏ ఫీల్డ్ మీద ఆసక్తి ఉంది? "
                "సాఫ్ట్‌వేర్, కోర్ ఇంజినీరింగ్, రీసెర్చ్, లేదా మేనేజ్‌మెంట్?"
            )
        return (
            f"With a {stream} background, which field are you interested in? "
            "software, core engineering, research, or management?"
        )

    def _state_course_interest(self, raw: str, normalized: str) -> str:
        interest = self.intent_detector.detect_interest(raw + " " + normalized)
        if not interest:
            self.memory.pending_question = "interest"
            if self._is_telugu_session():
                if (self.memory.profile.intermediate_stream or "").upper() == "MPC":
                    self._skip_style_enforcement_once = True
                    self._preserve_literal_response_once = True
                    return (
                        "బాగుంది! MPC స్టూడెంట్స్‌కి చాలా మంచి కోర్సులు ఉన్నాయి.\n"
                        "మీ ఆసక్తి ఏ ఫీల్డ్‌లో ఉంది?\n"
                        "Software / IT\n"
                        "Core Engineering\n"
                        "Management\n"
                        "Science"
                    )
                return "మీకు ఏ ఏరియా మీద ఆసక్తి ఉందో చెబుతారా? సాఫ్ట్‌వేర్, కోర్ ఇంజినీరింగ్, రీసెర్చ్, లేదా మేనేజ్‌మెంట్?"
            return "Please tell me your area of interest. Are you looking at software, core engineering, research, or management?"

        self.memory.set_interest(interest)
        self.memory.pending_question = "course_detail_choice"
        self.memory.conversation_state = "COURSE_SUGGESTION"
        return self._state_course_suggestion("", "")

    def _state_course_suggestion(self, raw: str = "", normalized: str = "") -> str:
        stream = self.memory.profile.intermediate_stream
        interest = self.memory.profile.interests
        courses = _get_courses(stream, interest)
        top_courses = courses[:4]
        if top_courses:
            self.memory.profile.preferred_course = self.memory.profile.preferred_course or top_courses[0]

        pending = self.memory.pending_question or "course_detail_choice"
        text = f"{raw} {normalized}".strip()

        if not text or pending not in {"course_detail_choice", "fee_consent"}:
            self.memory.pending_question = "course_detail_choice"
            self.memory.conversation_state = "COURSE_SUGGESTION"
            return self._build_course_suggestion_prompt(stream, interest, top_courses)

        if pending == "course_detail_choice":
            selected_course = self._extract_course_choice(text, top_courses)
            if selected_course or self._is_affirmative_reply(text):
                chosen = selected_course or self.memory.profile.preferred_course or (top_courses[0] if top_courses else "CSE")
                self.memory.profile.preferred_course = chosen
                query = f"{chosen} course details Vignan University"
                retrieval_result = self.retrieval.retrieve(query, "courses")
                course_response = self._compose_topic_reply("courses", retrieval_result, query)
                self.memory.pending_question = "fee_consent"
                self.memory.conversation_state = "COURSE_EXPLANATION"
                return course_response

            interest_only = self.intent_detector.detect_interest(text) is not None
            if interest_only and not self._looks_like_specific_question(raw, normalized):
                self.memory.pending_question = "course_detail_choice"
                self.memory.conversation_state = "COURSE_SUGGESTION"
                return self._build_course_suggestion_prompt(stream, interest, top_courses)

            if self._is_negative_reply(text):
                self.memory.pending_question = "hostel"
                self.memory.conversation_state = "HOSTEL_INFORMATION"
                if self._is_telugu_session():
                    return "పర్లేదు. మన counselling flow ని కొనసాగిస్తే, హాస్టల్ సదుపాయాలు గురించి చెప్పాలా?"
                return "No problem. Shall I continue our counselling flow with hostel facilities next?"

            self.memory.pending_question = "course_detail_choice"
            if self._is_telugu_session():
                return "ఈ suggested courses లో మీకు ఏ course గురించి వివరంగా తెలుసుకోవాలనుకుంటున్నారో చెబుతారా?"
            return "Please tell me which suggested course you want to know in detail."

        # pending == "fee_consent": ask fee details only when user agrees.
        fee_like = any(token in text.lower() for token in ("fee", "fees", "tuition", "cost", "amount", "ఫీజు", "రుసుము", "शुल्क"))
        if fee_like or self._is_affirmative_reply(text):
            self.memory.pending_question = "fees"
            self.memory.conversation_state = "FEES_INFORMATION"
            preferred = self.memory.profile.preferred_course or "CSE"
            fee_query = text if fee_like else f"{preferred} fee details"
            return self._state_topic_info(fee_query, "FEES_INFORMATION", "fees")

        if self._is_negative_reply(text):
            self.memory.pending_question = "hostel"
            self.memory.conversation_state = "HOSTEL_INFORMATION"
            if self._is_telugu_session():
                return "సరే. మన counselling flow ని కొనసాగిస్తే, హాస్టల్ సదుపాయాలు గురించి చెప్పాలా?"
            return "Sure. Shall I continue our counselling flow with hostel facilities next?"

        if self._is_telugu_session():
            return "ఈ కోర్స్ ఫీజు వివరాలు కూడా చెప్పాలా?"
        return "Would you like me to share the fee details for this course as well?"

    def _state_course_explanation(self, raw: str, normalized: str) -> str:
        text = f"{raw} {normalized}".strip()
        lower = text.lower()

        preferred = self.memory.profile.preferred_course or "CSE"
        suggested = _get_courses(self.memory.profile.intermediate_stream, self.memory.profile.interests)[:4]

        # Allow changing course during explanation phase.
        selected_course = self._extract_course_choice(text, suggested)
        course_explain_cues = ("about", "tell", "explain", "details", "గురించి", "చెప్పు", "చెప్పండి", "వివరాలు", "కోర్స్")
        wants_course_explanation = any(cue in lower for cue in course_explain_cues)
        if selected_course and (selected_course != preferred or wants_course_explanation):
            self.memory.profile.preferred_course = selected_course
            query = f"{selected_course} course details Vignan University"
            retrieval_result = self.retrieval.retrieve(query, "courses")
            self.memory.pending_question = "fee_consent"
            self.memory.conversation_state = "COURSE_EXPLANATION"
            return self._compose_topic_reply("courses", retrieval_result, query)

        fee_like = any(token in lower for token in (
            "fee", "fees", "tuition", "cost", "amount", "ఫీజు", "రుసుము", "शुल्क"
        ))
        if fee_like or self._is_affirmative_reply(text):
            self.memory.pending_question = "fees"
            self.memory.conversation_state = "FEES_INFORMATION"
            fee_query = text if fee_like else f"{preferred} fee details"
            return self._state_topic_info(fee_query, "FEES_INFORMATION", "fees")

        if self._is_negative_reply(text):
            self.memory.pending_question = "hostel"
            self.memory.conversation_state = "HOSTEL_INFORMATION"
            if self._is_telugu_session():
                return "సరే. మన counselling flow ని కొనసాగిస్తే, హాస్టల్ సదుపాయాలు గురించి చెప్పాలా?"
            return "Sure. Shall I continue our counselling flow with hostel facilities next?"

        if self._is_telugu_session():
            return "ఈ కోర్స్ ఫీజు వివరాలు కూడా చెప్పాలా?"
        return "Would you like me to share the fee details for this course as well?"

    def _build_course_suggestion_prompt(self, stream: str, interest: str, top_courses: list[str]) -> str:
        course_list = ", ".join(top_courses[:3]) if top_courses else "CSE, ECE, Mechanical Engineering"
        if self._is_telugu_session():
            if (stream or "").upper() == "MPC" and (interest or "").lower() == "software":
                self._skip_style_enforcement_once = True
                self._preserve_literal_response_once = True
                return (
                    "Software ఫీల్డ్‌లో ఈ క్రింది ప్రముఖ కోర్సులు ఉన్నాయి:\n"
                    "• Computer Science and Engineering (CSE)\n"
                    "• Artificial Intelligence & Machine Learning (AI & ML)\n"
                    "• Data Science\n"
                    "• Cyber Security\n"
                    "• Internet of Things (IoT)\n\n"
                    "మీరు ఏ కోర్సు ఎంచుకోవాలనుకుంటున్నారు?"
                )
            interest_te = {
                "software": "సాఫ్ట్‌వేర్",
                "core": "కోర్ ఇంజినీరింగ్",
                "research": "రీసెర్చ్",
                "management": "మేనేజ్‌మెంట్",
            }.get((interest or "").lower(), interest)
            return (
                f"మీ {stream} బ్యాక్‌గ్రౌండ్, {interest_te} పై ఆసక్తి ప్రకారం {course_list} వంటి కోర్సులు మంచి ఆప్షన్స్ అవుతాయి.\n\n"
                "ఈ కోర్సుల్లో ఏదైనా గురించి వివరంగా తెలుసుకోవాలనుకుంటున్నారా?"
            )
        return (
            f"Based on your {stream} background and interest in {interest}, {course_list} are good options for you.\n\n"
            "Would you like detailed information about any of these courses?"
        )

    def _extract_course_choice(self, text: str, top_courses: list[str]) -> Optional[str]:
        normalized = self._normalize_course_alias(text)
        compact = normalized.replace(" ", "")
        tokens = set(normalized.split())

        alias_groups = {
            "CSE": {
                "cse", "c s e", "csc", "computer science", "computer science engineering",
                "computer science and engineering", "సీఎస్‌ఈ", "సిఎస్ఈ", "సిఎస్ఇ", "సీఎస్ఈ", "సీఎసఈ", "సీఎస్‌సీ", "సీఎససీ", "సీఎస్సీ", "సిఎస్సీ", "సి ఎస్ ఈ",
            },
            "AIML": {
                "ai ml", "a i ml", "aiml", "ai&ml", "ai and ml", "artificial intelligence",
                "artificial intelligence and machine learning", "machine learning and ai", "ఎఐఎంఎల్", "ఏఐఎంఎల్", "ఎఐ ఎంఎల్",
            },
            "Data Science": {
                "data science", "ds", "cse data science", "computer science data science",
                "డేటా సైన్స్", "సిఎస్ డేటా సైన్స్", "సీఎస్ డేటా సైన్స్",
            },
            "Bioinformatics": {
                "bioinformatics", "bio informatics", "bio information", "bio info",
                "బయో ఇన్ఫర్మేటిక్స్", "బయో ఇన్ఫర్మేషన్", "బయోఇన్ఫర్మేటిక్స్",
            },
            "Biotechnology": {"biotechnology", "bio technology", "బయోటెక్నాలజీ"},
            "ECE": {"ece", "electronics and communication", "electronics and communication engineering"},
            "EEE": {"eee", "electrical and electronics", "electrical and electronics engineering"},
            "IT": {"it", "information technology"},
            "Mechanical": {"mechanical", "mechanical engineering"},
            "Civil": {"civil", "civil engineering"},
            "MBA": {"mba", "business administration"},
            "MCA": {"mca", "computer applications"},
        }

        for canonical, aliases in alias_groups.items():
            for alias in aliases:
                alias_norm = self._normalize_course_alias(alias)
                alias_compact = alias_norm.replace(" ", "")

                # Short aliases like CSE/DS should match as full tokens.
                if len(alias_norm) <= 3 and " " not in alias_norm and alias_norm.isascii():
                    if alias_norm in tokens:
                        top_match = self._match_top_course(canonical, top_courses)
                        return top_match or canonical
                elif alias_norm in normalized or (alias_compact and alias_compact in compact):
                    top_match = self._match_top_course(canonical, top_courses)
                    return top_match or canonical

        for course in top_courses:
            if not course:
                continue
            course_norm = self._normalize_course_alias(course)
            if course_norm in normalized:
                return course
        return None

    def _match_top_course(self, canonical: str, top_courses: list[str]) -> Optional[str]:
        canon_norm = self._normalize_course_alias(canonical)
        for course in top_courses:
            course_norm = self._normalize_course_alias(course)
            if canon_norm and canon_norm in course_norm:
                return course
        return None

    @staticmethod
    def _normalize_course_alias(text: str) -> str:
        base = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", (text or "").lower())
        base = re.sub(r"[^0-9a-z\u0c00-\u0c7f]+", " ", base)
        return re.sub(r"\s+", " ", base).strip()

    @staticmethod
    def _is_affirmative_reply(text: str) -> bool:
        lower = (text or "").lower().strip()
        lower = re.sub(r"\s+", " ", lower)

        strong_yes_phrases = (
            "yes", "yes please", "tell me", "please tell me", "go ahead", "continue",
            "అవును", "చెప్పు", "చెప్పండి", "ఆ చెప్పండి", "వివరాలు చెప్పండి", "ఫీజు వివరాలు చెప్పండి", "కొనసాగించండి",
            "avunu", "cheppu", "cheppandi", "a cheppandi", "vivaralu cheppandi",
            "haan", "haanji", "हाँ", "हां", "ठीक है",
        )
        if any(phrase in lower for phrase in strong_yes_phrases):
            return True

        positives = {
            "yes", "yeah", "yep", "sure", "ok", "okay", "please", "go ahead", "continue", "tell me",
            "avunu", "sare", "cheppu", "haa", "ha", "అవును", "సరే", "చెప్పు", "చెప్పండి", "కొనసాగించండి",
            "haan", "haanji", "ji", "हाँ", "हां", "ठीक है",
        }
        if lower in positives:
            return True

        tokens = set(re.findall(r"[a-zA-Z\u0c00-\u0c7f\u0900-\u097f]+", lower))
        if tokens & positives:
            return True

        return any(p in lower for p in ("tell", "explain", "details", "cheppu", "చెప్ప", "detail", "వివరాలు"))

    @staticmethod
    def _is_negative_reply(text: str) -> bool:
        lower = (text or "").lower().strip()
        lower = re.sub(r"\s+", " ", lower)

        negatives = {
            "no", "nope", "nah", "not now", "skip", "later", "don't", "do not",
            "వద్దు", "వొద్దు", "వద్ద", "వదదు", "కాదు", "లేదు", "ఇప్పుడు వద్దు", "ippudu vaddu", "vaddu", "oddu",
            "nahi", "नहीं", "नही", "मत",
        }
        if lower in negatives:
            return True

        token_negatives = {
            "no", "nope", "nah", "వద్దు", "వొద్దు", "కాదు", "లేదు", "vaddu", "oddu", "nahi", "नहीं",
        }
        tokens = set(re.findall(r"[a-zA-Z\u0c00-\u0c7f\u0900-\u097f]+", lower))
        if tokens & token_negatives:
            return True

        return any(phrase in lower for phrase in ("not now", "do not", "don't", "ఇప్పుడు వద్దు", "sare vaddu"))

    def _state_topic_info(self, raw: str, state: str, detected_intent: str) -> str:
        intent = self._STATE_INTENT.get(state, "admission")
        explicit_intent = self._keyword_intent_from_raw(raw)
        if self._matches_state_topic(raw, raw, state):
            effective_intent = intent
        else:
            if explicit_intent in self._QA_INTENTS:
                effective_intent = explicit_intent
            else:
                effective_intent = detected_intent if detected_intent in self._QA_INTENTS else intent
        query = self._topic_query(raw, effective_intent)
        topic = self._detect_topic(raw or query)

        retrieval_result = self.retrieval.retrieve(query, effective_intent)
        retrieval_result, has_relevant = self._apply_strict_relevance_filter(query, topic, retrieval_result)
        base = self._compose_topic_reply(effective_intent, retrieval_result, query)
        answer_source = self._answer_source_label(retrieval_result)

        if not has_relevant and topic in {"biotech", "cse", "it", "fees", "placements"}:
            base = self._topic_fallback(topic)
            answer_source = "NONE"

        try:
            print(f"[QUERY] {query}")
            print(f"[TOPIC] {topic}")
            print(f"[ANSWER SOURCE] {answer_source}")
        except Exception:
            pass

        # Hybrid rule: answer user topic first, then continue with follow-up for that topic.
        # Do not force current-state follow-up when user switched topics.
        if effective_intent != intent:
            followup = self._followup_for_topic(topic, effective_intent)
            try:
                print(f"[FLOW] {topic} followup")
            except Exception:
                pass
            return base + "\n\n" + followup

        if state == "FEES_INFORMATION":
            self.memory.pending_question = "scholarship"
            self.memory.conversation_state = "SCHOLARSHIP_INFORMATION"
            followup = self._followup_for_intent("fees")
            try:
                print("[FLOW] fees followup")
            except Exception:
                pass
            return base + "\n\n" + followup

        if state == "SCHOLARSHIP_INFORMATION":
            self.memory.pending_question = "hostel"
            self.memory.conversation_state = "HOSTEL_INFORMATION"
            followup = self._followup_for_intent("scholarships")
            try:
                print("[FLOW] scholarships followup")
            except Exception:
                pass
            return base + "\n\n" + followup

        if state == "HOSTEL_INFORMATION":
            self.memory.pending_question = "placements"
            self.memory.conversation_state = "PLACEMENT_INFORMATION"
            followup = self._followup_for_intent("hostel")
            try:
                print("[FLOW] hostel followup")
            except Exception:
                pass
            return base + "\n\n" + followup

        if state == "PLACEMENT_INFORMATION":
            self.memory.pending_question = "admission"
            self.memory.conversation_state = "ADMISSION_GUIDANCE"
            followup = self._followup_for_intent("placements")
            try:
                print("[FLOW] placements followup")
            except Exception:
                pass
            return base + "\n\n" + followup

        self.memory.pending_question = "admission"
        self.memory.conversation_state = "ADMISSION_GUIDANCE"
        followup = self._followup_for_intent("admission")
        try:
            print("[FLOW] admission followup")
        except Exception:
            pass
        return base + "\n\n" + followup

    # Keyword-to-intent override table: more-specific topics listed first.
    # When the NLP intent detector is ambiguous (e.g. returns 'fees' for
    # 'hostel fee entha'), the first keyword match wins.
    _KEYWORD_INTENT_PRIORITY = [
        ("transport",   {
            "transport", "transports", "bus", "buses", "route", "routes", "pickup", "drop",
            "bus fee", "transport fee", "transport charges",
            "ట్రాన్స్పోర్ట్", "ట్రాన్స్‌పోర్ట్", "ట్రాన్స్పోర్ట్స్", "ట్రాన్స్‌పోర్ట్స్", "బస్", "బస్సు", "రూట్",
            "परिवहन", "बस", "रूट", "बस फीस",
        }),
        ("hostel",      {
            "hostel", "accommodation", "mess", "pg", "room", "rooms", "hostel fee", "hostel fees",
            "హాస్టల్", "హాస్టెల్", "రూమ్", "హాస్టల్ ఫీజు",
            "हॉस्टल", "होस्टल", "हॉस्टल फीस",
        }),
        ("labs",        {"lab", "labs", "laboratory", "laboratories", "workshop", "classroom", "infrastructure", "ల్యాబ్", "ల్యాబ్స్"}),
        ("campus",      {"campus", "facility", "facilities", "library", "sports", "canteen", "wifi", "auditorium", "క్యాంపస్"}),
        ("scholarships",{"scholarship", "scholarships", "waiver", "reimbursement", "merit", "స్కాలర్"}),
        ("placements",  {"placement", "placements", "package", "recruiter", "lpa", "salary", "ప్లేస్"}),
        ("admission",   {"admission", "apply", "document", "eligibility", "rank", "అడ్మిషన్", "డాక్యుమెంట్"}),
        ("fees",        {
            "fee", "fees", "tuition", "cost", "amount", "charge", "charges", "payment", "payments",
            "pay", "payable", "installment", "installments",
            "ఫీజు", "ఫీజులు", "ఫీస్", "రుసుము", "చార్జ్", "చార్జీలు", "చెల్లింపు",
            "फीस", "शुल्क", "भुगतान", "पेमेंट", "kitna", "entha",
        }),
        ("courses",     {
            "course", "courses", "branch", "cse", "ece", "mechanical", "కోర్స్", "బ్రాంచ్",
            "biotech", "biotechnology", "bio technology", "bioinformatics", "aiml", "data science",
            "బయోటెక్నాలజీ", "బయో టెక్నాలజీ",
        }),
        ("documents",   {"document", "documents", "certificate", "tc", "marksheet", "డాక్యుమెంట్"}),
        ("contact",     {"contact", "phone", "helpline", "email", "address", "సంప్రదించ"}),
        ("research",    {"research", "phd", "publication", "paper", "innovation", "రిసెర్చ్"}),
        ("international", {"international", "foreign", "visa", "frro", "nri"}),
    ]

    def _keyword_intent_from_raw(self, raw: str) -> Optional[str]:
        """Return the most-specific intent inferred from explicit topic keywords."""
        lower = (raw or "").lower()
        for intent, keywords in self._KEYWORD_INTENT_PRIORITY:
            if any(kw in lower for kw in keywords):
                return intent
        return None

    def _looks_like_specific_question(self, raw: str, normalized: str) -> bool:
        text = f"{raw} {normalized}".lower()
        if "?" in (raw or ""):
            return True
        cues = {
            "about", "tell", "explain", "details", "what", "how", "which",
            "గురించి", "ఎలా", "ఎంత", "ఎంటి", "ఎక్కడ",
            "kaise", "kitna", "kya", "batao",
        }
        return any(cue in text for cue in cues)

    def _handle_question_priority(self, raw: str, normalized: str, detected_intent: str) -> Optional[str]:
        """Always answer a user question first, then resume counselling flow."""
        state = self.memory.conversation_state
        is_question = self._looks_like_specific_question(raw, normalized)
        explicit_intent = self._keyword_intent_from_raw(raw)
        routed_intent = explicit_intent or detected_intent
        text = f"{raw} {normalized}".strip()

        # Generic confirmations should stay in the current flow step,
        # especially after prompts like scholarship/hostel follow-ups.
        if state in self._STATE_ALLOWED_INTENTS:
            if self._is_affirmative_reply(text) or self._is_negative_reply(text) or self._is_low_information_reply(raw):
                return None

        # Pure metadata input should not be treated as a side question.
        if state == "NAME_COLLECTION" and self._is_name_only_input(raw):
            return None

        if state in {"COURSE_SUGGESTION", "COURSE_EXPLANATION"}:
            suggested = _get_courses(self.memory.profile.intermediate_stream, self.memory.profile.interests)[:4]
            if self._extract_course_choice(text, suggested):
                return None
            if self._is_affirmative_reply(text) or self._is_negative_reply(text):
                return None

        # If intent classification misses but this is clearly a question,
        # still answer it and then resume the structured counselling step.
        if detected_intent not in self._QA_INTENTS:
            if not is_question and not explicit_intent:
                return None
            if routed_intent not in self._QA_INTENTS:
                routed_intent = "admission"

        # In course-suggestion/explanation phases, course/fee intents should continue guided flow.
        if state in {"COURSE_SUGGESTION", "COURSE_EXPLANATION"} and routed_intent in {"courses", "fees"}:
            return None

        # In topic states, low-information confirmations should continue normal flow,
        # but explicit topic switches like "placements companies" should still be answered first.
        if not is_question and state in self._STATE_ALLOWED_INTENTS:
            allowed = self._STATE_ALLOWED_INTENTS.get(state, set())
            explicit_topic_switch = routed_intent in self._QA_INTENTS and routed_intent not in allowed
            if routed_intent in allowed or (self._is_low_information_reply(raw) and not explicit_topic_switch):
                return None

        if self._is_telugu_session() and is_question and routed_intent in self._QA_INTENTS:
            return self._answer_knowledge_question(raw, routed_intent)

        return self._answer_interruption_and_resume(raw, routed_intent, state)

    def _handle_interruption(self, raw: str, normalized: str, detected_intent: str) -> Optional[str]:
        """Answer side questions, then bring the user back to current counselling stage."""
        state = self.memory.conversation_state

        if detected_intent not in self._QA_INTENTS:
            return None

        # If the input matches the current state's topic keywords, never treat it as
        # an interruption — let the state machine answer it directly.
        if self._matches_state_topic(raw, normalized, state):
            return None

        if state == "NAME_COLLECTION":
            if not (self._extract_bare_name(raw) or self.intent_detector.extract_name(raw + " " + normalized)):
                kw = self._keyword_intent_from_raw(raw) or detected_intent
                return self._answer_interruption_and_resume(raw, kw, state)

        if state == "EDUCATION_BACKGROUND":
            if not self.intent_detector.detect_stream(raw + " " + normalized):
                kw = self._keyword_intent_from_raw(raw) or detected_intent
                return self._answer_interruption_and_resume(raw, kw, state)

        if state == "COURSE_INTEREST":
            if not self.intent_detector.detect_interest(raw + " " + normalized):
                kw = self._keyword_intent_from_raw(raw) or detected_intent
                return self._answer_interruption_and_resume(raw, kw, state)

        if state == "COURSE_SUGGESTION":
            kw = self._keyword_intent_from_raw(raw) or detected_intent
            return self._answer_interruption_and_resume(raw, kw, state)

        allowed = self._STATE_ALLOWED_INTENTS.get(state)
        if allowed is not None and detected_intent not in allowed:
            kw = self._keyword_intent_from_raw(raw) or detected_intent
            return self._answer_interruption_and_resume(raw, kw, state)

        return None

    def _answer_interruption_and_resume(self, raw: str, intent: str, state: str) -> str:
        previous_state = self.memory.conversation_state
        previous_pending = self.memory.pending_question
        topic = self._detect_topic(raw)
        try:
            answer = self._answer_knowledge_question(raw, intent)
        finally:
            # Ensure we always return to the same counselling step after interruption.
            self.memory.conversation_state = previous_state
            self.memory.pending_question = previous_pending

        followup = self._followup_for_topic(topic, intent)
        self._awaiting_resume_followup = False
        try:
            print(f"[FLOW] {topic} followup")
        except Exception:
            pass
        return f"{answer}\n\n{followup}"

    def _followup_for_intent(self, intent: str) -> str:
        lang_key = "te" if self._is_telugu_session() else "en"
        bank = self._INTENT_FLOW_FOLLOWUPS.get(intent) or self._INTENT_FLOW_FOLLOWUPS.get("admission", {})
        return bank.get(lang_key, bank.get("en", "Would you like more details?"))

    def _followup_for_topic(self, topic: str, intent: str) -> str:
        if topic == "biotech":
            if self._is_telugu_session():
                return "మీకు biotechలో careers లేదా admissions గురించి తెలుసుకోవాలా?"
            return "Would you like to know about careers or admissions in biotech?"
        return self._followup_for_intent(intent)

    def _topic_fallback(self, topic: str) -> str:
        if topic == "biotech":
            if self._is_telugu_session():
                return "క్షమించండి, బయోటెక్‌కు సంబంధించిన సమాచారం ప్రస్తుతం అందుబాటులో లేదు."
            return "Sorry, I do not have biotech-related information available right now."
        if self._is_telugu_session():
            return "క్షమించండి, ఈ ప్రశ్నకు సంబంధించిన ఖచ్చితమైన సమాచారం ప్రస్తుతం లభించలేదు."
        return "Sorry, I could not find relevant information for this query right now."

    def _detect_topic(self, query: str) -> str:
        q = (query or "").lower()

        if "biotech" in q or "biotechnology" in q or "బయోటెక్నాలజీ" in q:
            return "biotech"
        if "cse" in q or "computer science" in q:
            return "cse"
        if re.search(r"\bit\b", q) or "information technology" in q:
            return "it"
        if "fees" in q or "fee" in q or "ఫీజు" in q:
            return "fees"
        if "placement" in q or "placements" in q or "ప్లేస్" in q:
            return "placements"
        return "general"

    @staticmethod
    def _is_relevant(query: str, text: str) -> bool:
        keywords = [word for word in (query or "").lower().split() if word.strip()]
        haystack = (text or "").lower()
        match_count = sum(1 for word in keywords if word in haystack)
        return match_count >= 1

    def _apply_strict_relevance_filter(self, query: str, topic: str, retrieval_result: dict) -> tuple[dict, bool]:
        faiss_results = retrieval_result.get("faiss_results") or []
        valid_results = []

        for result in faiss_results:
            text = " ".join(
                str(result.get(key, ""))
                for key in ("text", "explanation", "definition")
            ).strip()

            relevant = self._is_relevant(query, text)
            if topic == "biotech":
                lower_text = text.lower()
                if "biotech" not in lower_text and "biotechnology" not in lower_text:
                    relevant = False

            try:
                print(f"[RELEVANCE] {'TRUE' if relevant else 'FALSE'}")
                if not relevant:
                    print("[REJECTED] relevance mismatch")
            except Exception:
                pass

            if relevant:
                valid_results.append(result)

        if not valid_results:
            return dict(retrieval_result, faiss_results=[]), False
        return dict(retrieval_result, faiss_results=valid_results), True

    @staticmethod
    def _answer_source_label(retrieval_result: dict) -> str:
        if (retrieval_result.get("priority_answer") or "").strip():
            return "KB"
        if retrieval_result.get("faiss_results"):
            return "KB"
        if (retrieval_result.get("static_content") or "").strip() or (retrieval_result.get("static_kb_result") or "").strip():
            return "KB"
        return "NONE"

    def _should_apply_resume_followup(self, raw: str, normalized: str) -> bool:
        text = f"{raw} {normalized}".strip()
        if not text:
            return False

        if self._is_affirmative_reply(text) or self._is_negative_reply(text):
            return True

        compact = re.sub(r"\s+", " ", text.lower()).strip()
        generic_resume_words = {
            "ok", "okay", "sure", "continue", "next", "go ahead",
            "సరే", "అవును", "చెప్పు", "చెప్పండి", "కొనసాగించు", "కొనసాగించండి",
            "avunu", "sare", "cheppu", "cheppandi",
        }
        return compact in {word.lower() for word in generic_resume_words}

    def _answer_knowledge_question(self, raw: str, intent: str) -> str:
        # For interruption answers, keep the literal user wording first so
        # high-priority QA matching is not diluted by template fallback queries.
        query = (raw or "").strip() or self._topic_query(raw, intent)
        topic = self._detect_topic(raw or query)
        retrieval_result = self.retrieval.retrieve(query, intent)
        retrieval_result, has_relevant = self._apply_strict_relevance_filter(query, topic, retrieval_result)

        if not has_relevant and topic in {"biotech", "cse", "it", "fees", "placements"}:
            answer_source = "NONE"
            try:
                print(f"[QUERY] {query}")
                print(f"[TOPIC] {topic}")
                print(f"[ANSWER SOURCE] {answer_source}")
            except Exception:
                pass
            return self._topic_fallback(topic)

        answer_source = self._answer_source_label(retrieval_result)
        try:
            print(f"[QUERY] {query}")
            print(f"[TOPIC] {topic}")
            print(f"[ANSWER SOURCE] {answer_source}")
        except Exception:
            pass
        return self._compose_topic_reply(intent, retrieval_result, query)

    def _resume_prompt_for_state(self, state: str) -> str:
        addr = _build_address(self.memory.profile.name, self.memory.language_style)

        if state == "NAME_COLLECTION":
            if self._is_telugu_session():
                return "ముందుగా మీ పేరు చెబుతారా? అప్పుడు నేను మీకు సరిగ్గా గైడ్ చేయగలను."
            return "May I know your name, please, so I can continue helping you?"
        if state == "EDUCATION_BACKGROUND":
            if self._is_telugu_session():
                if addr:
                    return f"అదే కాకుండా, {addr}, మీరు ఇంటర్మీడియట్‌లో ఏ గ్రూప్ చదివారో చెబుతారా?"
                return "అదే కాకుండా, మీరు ఇంటర్మీడియట్‌లో ఏ గ్రూప్ చదివారో చెబుతారా?"
            if addr:
                return f"By the way, {addr}, may I know your Intermediate group? MPC, BiPC, CEC, MEC, or Diploma."
            return "By the way, may I know your Intermediate group? MPC, BiPC, CEC, MEC, or Diploma?"
        if state == "COURSE_INTEREST":
            if self._is_telugu_session():
                if addr:
                    return f"సరే {addr}, మీకు ఏ ఫీల్డ్ మీద ఆసక్తి ఉందో కూడా చెబుతారా?"
                return "సరే, మీకు ఏ ఫీల్డ్ మీద ఆసక్తి ఉందో కూడా చెబుతారా?"
            if addr:
                return f"One more thing, {addr}, which field are you interested in? Software, core engineering, research, or management?"
            return "One more thing, which field are you interested in? Software, core engineering, research, or management?"
        if state == "COURSE_SUGGESTION":
            if self._is_telugu_session():
                if self.memory.pending_question == "fee_consent":
                    return "ఈ కోర్సు ఫీజు వివరాలు కూడా చెప్పాలా?"
                return "ఈ suggested courses లో మీకు ఏది వివరంగా తెలుసుకోవాలనుకుంటున్నారు?"
            if self.memory.pending_question == "fee_consent":
                return "Would you like me to share the fee details for this course next?"
            return "Now let me suggest a few suitable programs based on your background and interest."
        if state == "COURSE_EXPLANATION":
            if self._is_telugu_session():
                return "ఈ కోర్స్ ఫీజు వివరాలు కూడా చెప్పాలా?"
            return "Would you like me to share the fee details for this course as well?"
        if state == "FEES_INFORMATION":
            if self._is_telugu_session():
                return "ఇప్పుడు ఫీజు వివరాలు కూడా చెప్పాలా?"
            return "Shall I continue with the fee details for your preferred course?"
        if state == "SCHOLARSHIP_INFORMATION":
            if self._is_telugu_session():
                return "ఫీజు రాయితీ అర్హత గురించి కూడా చెప్పాలా?"
            return "Shall I continue with scholarship details and eligibility?"
        if state == "HOSTEL_INFORMATION":
            if self._is_telugu_session():
                return "హాస్టల్ సదుపాయాలు, ఫీజులు గురించి కూడా తెలుసుకోవాలనుకుంటున్నారా?"
            return "Shall I continue with hostel facilities and fees?"
        if state == "PLACEMENT_INFORMATION":
            if self._is_telugu_session():
                return "ప్లేస్‌మెంట్ అవకాశాలు గురించి కూడా చెబుతాను, వినాలనుకుంటున్నారా?"
            return "Shall I continue with placement opportunities?"
        if self._is_telugu_session():
            return "అడ్మిషన్ ప్రక్రియ కూడా వివరంగా చెప్పాలా?"
        return "Shall I continue with the admission process?"

    # ------------------------------------------------------------------
    # Retrieval/topic helpers
    # ------------------------------------------------------------------

    def _topic_query(self, raw: str, intent: str) -> str:
        # Only use the user's literal words — never pad with old context turns.
        cleaned = (raw or "").strip()
        explicit_intent = self._keyword_intent_from_raw(cleaned)
        if self._is_low_information_reply(cleaned) and explicit_intent != intent:
            cleaned = ""

        preferred = self.memory.profile.preferred_course or "CSE"
        stream = self.memory.profile.intermediate_stream or ""
        if intent == "fees":
            base = f"{preferred} fee structure Vignan University"
            return cleaned if cleaned and any(
                t in cleaned.lower()
                for t in (
                    "fee", "fees", "cost", "tuition", "amount", "charge", "charges",
                    "payment", "payments", "installment", "installments", "₹", "rs",
                    "ఫీజు", "ఫీజులు", "రుసుము", "చార్జ్", "చార్జీలు", "చెల్లింపు",
                    "फीस", "शुल्क", "भुगतान", "पेमेंट",
                )
            ) else base
        if intent == "scholarships":
            base = "Vignan scholarships merit category eligibility fee waivers"
            return cleaned if cleaned and any(t in cleaned.lower() for t in ("scholar", "waiver", "merit", "reimbursement")) else base
        if intent == "hostel":
            base = "Vignan hostel fees AC non-AC room mess charges"
            return cleaned if cleaned and any(
                t in cleaned.lower()
                for t in ("hostel", "room", "mess", "ac", "హాస్టల్", "హాస్టెల్", "హాస్టల్ ఫీజు", "हॉस्टल", "होस्टल")
            ) else base
        if intent == "transport":
            base = "Vignan transport bus routes pickup drop points transport fee"
            return cleaned if cleaned and any(
                t in cleaned.lower()
                for t in ("transport", "bus", "route", "pickup", "drop", "ట్రాన్స్పోర్ట్", "ట్రాన్స్‌పోర్ట్", "బస్", "బస్సు", "परिवहन", "बस", "रूट")
            ) else base
        if intent == "placements":
            base = f"Vignan placements package recruiter {preferred}"
            return cleaned if cleaned and any(t in cleaned.lower() for t in ("placement", "package", "company", "recruiter", "salary", "lpa")) else base
        if intent == "labs":
            base = f"Vignan {preferred} labs infrastructure workshops facilities"
            return cleaned if cleaned and any(t in cleaned.lower() for t in ("lab", "labs", "laboratory", "infrastructure", "workshop", "equipment")) else base
        if intent == "campus":
            base = "Vignan campus facilities library sports hostel wifi auditorium"
            return cleaned if cleaned and any(t in cleaned.lower() for t in ("campus", "facilities", "library", "sports", "canteen", "wifi", "auditorium")) else base
        if intent == "documents":
            base = "Vignan admission documents required certificates marks memo tc"
            return cleaned if cleaned and any(t in cleaned.lower() for t in ("document", "documents", "certificate", "marksheet", "tc", "id")) else base
        if intent == "contact":
            base = "Vignan university admissions helpline email address"
            return cleaned if cleaned and any(t in cleaned.lower() for t in ("contact", "phone", "helpline", "email", "address", "location")) else base
        if intent == "research":
            base = "Vignan research centres funding phd publications"
            return cleaned if cleaned and any(t in cleaned.lower() for t in ("research", "phd", "publication", "funding", "lab", "innovation")) else base
        if intent == "international":
            base = "Vignan international admissions visa eligibility frro"
            return cleaned if cleaned and any(t in cleaned.lower() for t in ("international", "foreign", "visa", "frro", "nri", "oci")) else base
        if intent == "courses":
            base = f"Vignan B.Tech courses {stream}"
            return cleaned if cleaned else base
        base = "Vignan admission process documents eligibility"
        return cleaned if cleaned and any(t in cleaned.lower() for t in ("admission", "apply", "document", "eligibility", "rank")) else base

    def _matches_state_topic(self, raw: str, normalized: str, state: str) -> bool:
        keywords = self._STATE_TOPIC_KEYWORDS.get(state)
        if not keywords:
            return False
        haystack = f"{raw} {normalized}".lower()
        return any(keyword in haystack for keyword in keywords)

    @staticmethod
    def _is_low_information_reply(text: str) -> bool:
        lower = text.lower()
        low_info = {
            "yes", "no", "ok", "okay", "sure", "continue", "next", "go ahead",
            "ha", "haan", "avunu", "sare", "hmm",
        }
        return (not lower) or lower in low_info or len(lower.split()) <= 2

    def _compose_topic_reply(self, intent: str, retrieval_result: dict, query: str) -> str:
        priority_answer = (retrieval_result.get("priority_answer") or "").strip()
        if priority_answer:
            # Return authoritative workbook answer as-is for high-confidence hits.
            self._skip_style_enforcement_once = True
            self._preserve_literal_response_once = True
            return priority_answer

        snippet = _best_snippet(retrieval_result.get("faiss_results", []), query=query, max_chars=320)
        static_content = retrieval_result.get("static_content") or ""
        structured_numeric = retrieval_result.get("structured_numeric")

        if structured_numeric and intent in {"fees", "hostel", "transport"}:
            return self._summarize_structured_numeric(intent, structured_numeric)

        if retrieval_result.get("is_numeric_query") and intent in {"fees", "hostel", "transport"}:
            if self._is_telugu_session():
                return "ప్రస్తుతం ఖచ్చితమైన మొత్తాన్ని structured data లో కనుగొనలేకపోయాను. మీరు branch లేదా year చెబితే మళ్లీ చెక్ చేస్తాను."
            return "I do not have the exact amount available right now from the structured sheet. If you share branch or year, I will check again."

        if intent == "fees":
            return self._summarize_fees(query, snippet, static_content)
        if intent == "hostel":
            return self._summarize_hostel(query, snippet, static_content)
        if intent == "transport":
            return self._summarize_transport(query, snippet, static_content)
        if intent == "scholarships":
            return self._summarize_scholarships(snippet, static_content)
        if intent == "placements":
            return self._summarize_placements(query, snippet, static_content)
        if intent == "admission":
            return self._summarize_admission(snippet, static_content)
        if intent == "courses":
            return self._summarize_courses(query, snippet, static_content)
        if intent == "labs":
            return self._summarize_labs(snippet, static_content)
        if intent == "campus":
            return self._summarize_campus(snippet, static_content)

        if snippet:
            return self._shorten_text(snippet)
        if static_content:
            return self._shorten_text(static_content)

        if intent == "fees":
            if self._is_telugu_session():
                return "ఖచ్చితమైన ఫీజు మొత్తాన్ని చెప్పడానికి కోర్స్ పేరు చెబండి. నేను అధికారిక ఫీజు వివరాల ఆధారంగా చెబుతాను."
            return "To share exact fees, please tell me the course name. I will provide only verified official fee amounts."
        if intent == "scholarships":
            if self._is_telugu_session():
                return "విజ్ఞాన్‌లో మెరిట్ మరియు కేటగిరీ ఆధారంగా ఫీజు రాయితీ పథకాలు ఉంటాయి."
            return "Vignan offers merit scholarships based on V-SAT ranks and eligible government scholarship schemes."
        if intent == "hostel":
            if self._is_telugu_session():
                return "విజ్ఞాన్‌లో boys, girls కి వేరువేరు hostels ఉంటాయి. AC, Non-AC options తో mess facility కూడా ఉంటుంది."
            return "Vignan offers separate hostels for boys and girls, with AC and non-AC options and mess facilities."
        if intent == "placements":
            if self._is_telugu_session():
                return "విజ్ఞాన్‌లో placement support బాగా ఉంటుంది. TCS, Infosys, Wipro, Cognizant లాంటి companies campus కి వస్తుంటాయి."
            return "Vignan has strong placement support with recruiters like TCS, Infosys, Wipro, and Cognizant."
        if self._is_telugu_session():
            return "అడ్మిషన్ entrance eligibility, document verification, fee payment పూర్తయ్యాక confirm అవుతుంది."
        return "Admissions are based on entrance eligibility, document verification, and fee payment confirmation."

    def _summarize_fees(self, query: str, snippet: str, static_content: str) -> str:
        lower_query = (query or "").lower()
        candidates = [snippet or "", static_content or ""]

        if self._is_telugu_session() and any(term in lower_query for term in ("cse", "computer science", "సిఎస్ఈ", "సీఎస్ఈ")):
            self._skip_style_enforcement_once = True
            self._preserve_literal_response_once = True
            return (
                "CSE ఫీజు వివరాలు (2026-27):\n\n"
                "Category-A (V-SAT / EAPCET / JEE ద్వారా):\n"
                "• అడ్మిషన్ ఫీ: ₹20,000\n"
                "• ట్యూషన్ ఫీ: ₹2,80,000 ప్రతి సంవత్సరం\n\n"
                "Category-B (Management quota):\n"
                "• అడ్మిషన్ ఫీ: ₹20,000\n"
                "• ట్యూషన్ ఫీ: ₹3,80,000 ప్రతి సంవత్సరం\n\n"
                "కోర్సు వ్యవధి: 4 సంవత్సరాలు"
            )

        branch_fee_bands = [
            ("₹2,80,000", ("cse", "computer science", "cs bs", "cs-bs", "aiml", "ai ml", "cyber", "data science", "iot", "it")),
            ("₹2,00,000", ("ece", "vlsi", "biotechnology", "bioinformatics", "biomedical")),
            ("₹1,20,000", ("agricultural", "chemical", "civil", "eee", "mechanical", "robotics", "food technology")),
            ("₹1,00,000", ("textile", "technical textiles")),
        ]
        for tuition, keys in branch_fee_bands:
            if any(key in lower_query for key in keys):
                admission = "₹20,000"
                if self._is_telugu_session():
                    return (
                        f"ఈ కోర్సుకు admission fee {admission}, మరియు tuition fee సంవత్సరానికి {tuition} ఉంటుంది. "
                        "ఇవి అధికారిక ఫీజు వివరాల ఆధారంగా చెబుతున్నాను."
                    )
                return (
                    f"For this course, the admission fee is {admission}, and the tuition fee is {tuition} per year. "
                    "These amounts are based on the official fee details."
                )

        combined = " ".join(part for part in candidates if part)
        admission_generic = self._extract_currency(combined, "admission fee")
        tuition_generic = (
            self._extract_currency(combined, "tuition fee")
            or self._extract_currency(combined, "annual fee")
            or self._extract_currency(combined, "yearly fee")
        )

        if admission_generic and tuition_generic:
            if self._is_telugu_session():
                return (
                    f"ఈ కోర్సుకు admission fee {admission_generic}, మరియు tuition fee సంవత్సరానికి {tuition_generic} ఉంటుంది. "
                    "ఇవి అధికారిక ఫీజు వివరాల ఆధారంగా చెబుతున్నాను."
                )
            return (
                f"For this course, the admission fee is {admission_generic}, and the tuition fee is {tuition_generic} per year. "
                "These amounts are based on the official structured financial data."
            )

        if any(term in lower_query for term in ("cse", "computer science")):
            admission_fee = self._extract_currency(snippet or "", "admission fee")
            tuition_fee = self._extract_currency(snippet or "", "tuition fee")
            if self._is_telugu_session():
                if admission_fee:
                    return f"కంప్యూటర్ సైన్స్ ఇంజినీరింగ్ కోర్సుకు సంవత్సరానికి ట్యూషన్ ఫీజు సుమారు {tuition_fee} ఉంటుంది, అడ్మిషన్ ఫీజు {admission_fee} ఉంటుంది."
                if tuition_fee:
                    return f"కంప్యూటర్ సైన్స్ ఇంజినీరింగ్ కోర్సుకు సంవత్సరానికి ట్యూషన్ ఫీజు {tuition_fee} ఉంటుంది. హాస్టల్, మెస్ ఛార్జీలు వేరుగా ఉంటాయి."
                return "ఖచ్చితమైన ఫీజు మొత్తాన్ని చెప్పడానికి కోర్స్ పేరు లేదా ప్రోగ్రామ్ టైప్ చెబండి. నేను అధికారిక ఫీజు వివరాలు చెక్ చేసి చెబుతాను."
            if admission_fee:
                return f"For Computer Science Engineering, the tuition fee is {tuition_fee} per year and the admission fee is {admission_fee}."
            if tuition_fee:
                return f"For Computer Science Engineering, the tuition fee is {tuition_fee} per year. Hostel and mess charges are separate."
            return "Please share the exact course/program name so I can provide the verified official fee."

        for text in candidates:
            money_sentences = self._money_sentences(text)
            if money_sentences:
                return self._shorten_text(self._join_sentences(money_sentences[:2]), max_sentences=1)
        if self._is_telugu_session():
            return "ఫీజు కోర్స్‌ను బట్టి మారుతుంది. మీరు ఏ బ్రాంచ్ గురించి అడుగుతున్నారో చెబితే అధికారిక ఫీజు మొత్తాన్ని చెబుతాను."
        return "The fee depends on the course. Tell me the exact branch and I will share the verified official amount."

    def _summarize_hostel(self, query: str, snippet: str, static_content: str) -> str:
        lower_query = (query or "").lower()
        fee_like = any(k in lower_query for k in ("fee", "fees", "cost", "amount", "charges", "rs", "₹", "ఫీజు", "రుసుము"))

        if not fee_like:
            info = snippet or static_content or ""
            if info:
                return self._shorten_text(info, max_sentences=2)
            if self._is_telugu_session():
                return "విజ్ఞాన్‌లో boys మరియు girls కోసం వేర్వేరు hostels, mess, security, study facilities అందుబాటులో ఉంటాయి."
            return "Vignan offers separate hostels for boys and girls with mess, security, and study facilities."

        year_key = "1st"
        if any(term in lower_query for term in ("2nd", "second")):
            year_key = "2nd"
        elif any(term in lower_query for term in ("3rd", "third")):
            year_key = "3rd"
        elif any(term in lower_query for term in ("4th", "fourth")):
            year_key = "4th"

        if self._is_telugu_session():
            return (
                "హాస్టల్ ఖచ్చితమైన ఛార్జీలు చెప్పడానికి year (1st/2nd/3rd/4th) మరియు AC/Non-AC వివరాలు చెబండి. "
                "నేను అధికారిక హాస్టల్ వివరాల ఆధారంగా మొత్తాన్ని చెబుతాను."
            )
        return (
            "Please share year (1st/2nd/3rd/4th) and AC/Non-AC preference for exact hostel charges. "
            "I will provide only verified official hostel charges."
        )

    def _summarize_transport(self, query: str, snippet: str, static_content: str) -> str:
        lower_query = (query or "").lower()
        if self._is_telugu_session() and any(term in lower_query for term in ("guntur", "గుంటూరు")):
            self._skip_style_enforcement_once = True
            self._preserve_literal_response_once = True
            return (
                "గుంటూరు నుండి యూనివర్సిటీకి ట్రాన్స్‌పోర్ట్ సౌకర్యం అందుబాటులో ఉంది.\n\n"
                "• ట్రాన్స్‌పోర్ట్ ఫీ: సుమారు ₹25,500 ప్రతి సంవత్సరం\n"
                "• సురక్షితమైన మరియు సమయానికి నడిచే బస్సులు\n"
                "• రోజువారీ సౌకర్యవంతమైన ప్రయాణం"
            )

        _ = query  # query reserved for future route-specific summarization
        text = snippet or static_content or ""
        transport_fee = self._extract_currency(text, "transport fee") or self._extract_currency(text, "bus fee")
        if self._is_telugu_session():
            if transport_fee:
                return (
                    f"విజ్ఞాన్ యూనివర్సిటీ నుండి అనేక ప్రాంతాలకు బస్సు సౌకర్యం ఉంది. "
                    f"రూట్‌ను బట్టి ట్రాన్స్పోర్ట్ ఫీజు సుమారు {transport_fee} ఉంటుంది."
                )
            return (
                "విజ్ఞాన్ యూనివర్సిటీ నుండి అనేక ప్రాంతాలకు బస్సు సౌకర్యం ఉంది. "
                "రూట్‌ను బట్టి ట్రాన్స్పోర్ట్ ఫీజు మారుతుంది."
            )
        if transport_fee:
            return (
                "Vignan University provides bus transport from multiple locations. "
                f"Based on route distance, the transport fee is around {transport_fee}."
            )
        return (
            "Vignan University provides bus transport from multiple locations. "
            "Transport fee depends on route distance and boarding point."
        )

    def _summarize_structured_numeric(self, intent: str, structured: dict) -> str:
        label = (structured.get("label") or "Structured details").strip()
        source = (structured.get("source") or "").strip()
        lang = "telugu" if self._is_telugu_session() else "english"
        components = structured.get("components") or []

        if intent == "fees" and components:
            admission_amount = self._extract_component_amount(
                components,
                ("admission", "registration", "one-time", "one time"),
            )
            tuition_amount = self._extract_component_amount(
                components,
                ("tuition", "annual", "yearly", "per year", "academic"),
            )

            if admission_amount and tuition_amount:
                if self._is_telugu_session():
                    return (
                        f"{label} కి అడ్మిషన్ ఫీజు {admission_amount}, ట్యూషన్ ఫీజు సంవత్సరానికి {tuition_amount} ఉంటుంది. "
                        "మీకు కావాలంటే ఫీజు రాయితీలు లేదా చెల్లింపు విధానాలు కూడా చెబుతాను."
                    )
                return (
                    f"For {label}, the admission fee is {admission_amount}, and the tuition fee is {tuition_amount} per year. "
                    "If you want, I can also explain scholarship or payment options."
                )

            if tuition_amount:
                if self._is_telugu_session():
                    return (
                        f"{label} కి ట్యూషన్ ఫీజు సంవత్సరానికి {tuition_amount} ఉంటుంది. "
                        "అడ్మిషన్ ఫీజు కూడా కావాలంటే వెంటనే చెబుతాను."
                    )
                return (
                    f"For {label}, the tuition fee is {tuition_amount} per year. "
                    "I can also share the admission fee if you want."
                )

            if admission_amount:
                if self._is_telugu_session():
                    return (
                        f"{label} కి అడ్మిషన్ ఫీజు {admission_amount} ఉంటుంది. "
                        "సంవత్సరానికి ట్యూషన్ ఫీజు కూడా కావాలంటే చెబుతాను."
                    )
                return (
                    f"For {label}, the admission fee is {admission_amount}. "
                    "I can also share the yearly tuition fee if you want."
                )

        if source == "verified_structured_financial_dataset" and callable(format_verified_answer):
            try:
                rendered = format_verified_answer(structured, language_style=lang)
                if rendered:
                    if intent == "fees":
                        return rendered + (" ఈ కోర్సు highlights కూడా చెప్పాలా?" if lang == "telugu" else " I can also explain the course highlights if you want.")
                    if intent == "hostel":
                        return rendered + (" హాస్టల్ సదుపాయాలు కూడా చెప్పాలా?" if lang == "telugu" else " I can also explain hostel facilities.")
                    return rendered + (" రూట్ వివరాలు కూడా చెప్పాలా?" if lang == "telugu" else " I can also share route details.")
            except Exception:
                pass

        if components:
            first = components[0]
            first_label = (first.get("label") or "Amount").strip()
            first_amount = (first.get("amount") or "").strip()
            if first_amount:
                if intent == "fees":
                    if self._is_telugu_session():
                        return f"అధికారిక ఫీజు వివరాల ప్రకారం {label} కి {first_label} {first_amount}."
                    return f"According to official fee records, for {label}, {first_label} is {first_amount}."
                if intent == "hostel":
                    if self._is_telugu_session():
                        return f"అధికారిక హాస్టల్ వివరాల ప్రకారం {label} కి {first_label} {first_amount}."
                    return f"According to official hostel records, for {label}, {first_label} is {first_amount}."
                if self._is_telugu_session():
                    return f"అధికారిక ట్రాన్స్పోర్ట్ వివరాల ప్రకారం {label} కి {first_label} {first_amount}."
                return f"According to official transport records, for {label}, {first_label} is {first_amount}."

        if self._is_telugu_session():
            return "ఈ ప్రశ్నకు ఖచ్చితమైన మొత్తం వెంటనే లభించలేదు. మీరు course/year వంటి వివరాలు చెబితే మళ్లీ చెక్ చేసి చెబుతాను."
        return "I could not find an exact amount for this query. Share more details and I will check again."

    @staticmethod
    def _extract_currency(text: str, anchor: str) -> Optional[str]:
        if not text:
            return None
        match = re.search(anchor + r"[^₹\d]*(₹\s?\d[\d,]*)", text, re.IGNORECASE)
        if match:
            return match.group(1).replace(" ", "")
        match = re.search(anchor + r"[^R\d]*(Rs\.?\s?\d[\d,]*)", text, re.IGNORECASE)
        if match:
            value = match.group(1).replace(".", "").replace(" ", "")
            return value.replace("Rs", "₹")
        return None

    @staticmethod
    def _extract_component_amount(components: list[dict], keywords: tuple[str, ...]) -> Optional[str]:
        for comp in components:
            label = (comp.get("label") or "").lower()
            if any(keyword in label for keyword in keywords):
                amount = (comp.get("amount") or "").strip()
                if amount:
                    return amount
        return None

    def _summarize_scholarships(self, snippet: str, static_content: str) -> str:
        if self._is_telugu_session():
            self._skip_style_enforcement_once = True
            self._preserve_literal_response_once = True
            return (
                "విజ్ఞాన్ యూనివర్సిటీ మెరిట్ ఆధారంగా స్కాలర్షిప్స్ ఇస్తుంది:\n\n"
                "75% స్కాలర్షిప్:\n"
                "• V-SAT Rank: 1 - 50\n"
                "• JEE Main: 95% పైగా\n"
                "• EAPCET Rank: 10,000 లోపు\n\n"
                "50% స్కాలర్షిప్:\n"
                "• V-SAT Rank: 51 - 200\n"
                "• JEE Main: 89 - 94.9\n"
                "• EAPCET Rank: 10,001 - 20,000\n"
                "• ఇంటర్మీడియట్ మార్కులు: 970+\n\n"
                "25% స్కాలర్షిప్:\n"
                "• V-SAT Rank: 201 - 2000\n"
                "• JEE Main: 80 - 88.9\n"
                "• EAPCET Rank: 20,001 - 35,000\n"
                "• ఇంటర్మీడియట్ మార్కులు: 950 - 969\n\n"
                "10% స్కాలర్షిప్:\n"
                "• JEE Main: 70 - 79.9\n"
                "• EAPCET Rank: 35,001 - 40,000\n"
                "• ఇంటర్మీడియట్ మార్కులు: 920 - 949\n\n"
                "ఈ స్కాలర్షిప్ 4 సంవత్సరాలు కొనసాగుతుంది (70% మార్కులు లేదా 7.0 CGPA maintain చేస్తే)"
            )

        text = snippet or static_content or ""
        lines = [line.strip("• ").strip() for line in text.splitlines() if line.strip()]
        selected = [line for line in lines if "scholar" in line.lower() or "waiver" in line.lower() or "reimbursement" in line.lower()]
        if selected:
            merit = next((line for line in selected if "merit" in line.lower()), None)
            reimbursement = next((line for line in selected if "reimbursement" in line.lower() or "sc/st" in line.lower()), None)
            if merit and reimbursement:
                if self._is_telugu_session():
                    return "మెరిట్, కేటగిరీ ఆధారంగా ఫీజు రాయితీ పథకాలు ఉంటాయి. మంచి EAMCET ర్యాంక్ ఉంటే మెరిట్ ఆధారిత రాయితీ వచ్చే అవకాశం ఉంటుంది. SC లేదా ST విద్యార్థులకు ప్రభుత్వ ఫీజు రీయింబర్స్‌మెంట్ కూడా అందుబాటులో ఉంటుంది."
                return (
                    "There are scholarship options based on merit and category. "
                    f"For example, {merit}. Also, {reimbursement}."
                )
            return self._shorten_text(" ".join(selected[:2]), max_sentences=2)
        if self._is_telugu_session():
            return "మెరిట్, కేటగిరీ, అర్హత ఆధారంగా ఫీజు రాయితీ పథకాలు ఉంటాయి."
        return self._shorten_text(text) if text else "There are scholarship options based on merit, category, and eligibility."

    def _summarize_placements(self, query: str, snippet: str, static_content: str) -> str:
        lower_query = (query or "").lower()
        if self._is_telugu_session() and any(term in lower_query for term in ("cse", "computer science", "సిఎస్ఈ", "సీఎస్ఈ")):
            name = (self.memory.profile.name or "").strip()
            addr = _build_address(name, self.memory.language_style) if name else ""
            intro = f"CSEలో ప్లేస్‌మెంట్స్ చాలా మంచి స్థాయిలో ఉంటాయి {addr}." if addr else "CSEలో ప్లేస్‌మెంట్స్ చాలా మంచి స్థాయిలో ఉంటాయి."
            self._skip_style_enforcement_once = True
            self._preserve_literal_response_once = True
            return (
                f"{intro}\n\n"
                "• ప్రతి సంవత్సరం 85% పైగా ప్లేస్‌మెంట్స్\n"
                "• CRT ట్రైనింగ్ (Aptitude, Coding, Communication)\n"
                "• ప్రముఖ కంపెనీలు: TCS, Accenture, Infosys, Cognizant, Amazon\n"
                "• అత్యధిక ప్యాకేజ్: ₹44 LPA వరకు\n"
                "• సాధారణ ప్యాకేజ్: ₹4–8 LPA"
            )

        text = snippet or static_content or ""
        sentences = self._sentence_list(text)
        selected = [s for s in sentences if any(word in s.lower() for word in ("recruit", "package", "lpa", "placement", "training"))]
        if selected:
            if self._is_telugu_session():
                return (
                    "విజ్ఞాన్‌లో ప్లేస్‌మెంట్ సెల్ యాక్టివ్‌గా ఉంటుంది. "
                    "TCS, Infosys, Wipro వంటి కంపెనీల్లో అవకాశాలు ఉంటాయి, "
                    "సాధారణంగా 4 నుండి 6 LPA పరిధిలో ప్యాకేజీలు కనిపిస్తాయి."
                )
            return self._join_sentences(selected[:2])
        if self._is_telugu_session():
            return "విజ్ఞాన్‌లో ప్లేస్‌మెంట్ సెల్ యాక్టివ్‌గా ఉంటుంది. ట్రైనింగ్, రిక్రూటర్ విజిట్స్ కూడా రెగ్యులర్‌గా జరుగుతాయి."
        return self._shorten_text(text) if text else "Vignan has an active placement cell and regular recruiter visits."

    def _summarize_admission(self, snippet: str, static_content: str) -> str:
        text = snippet or static_content or ""
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if len(lines) >= 4 and any("steps" in line.lower() for line in lines[:2]):
            useful = [line for line in lines[1:] if re.match(r"^\d+\.", line)]
            if useful:
                if self._is_telugu_session():
                    return "ముందుగా online application submit చేయాలి. తర్వాత documents verify చేసి, fee payment complete చేస్తే admission process పూర్తవుతుంది."
                return " ".join(useful[:3])
        if self._is_telugu_session():
            return "అడ్మిషన్ process entrance eligibility, document verification, fee payment ద్వారా పూర్తవుతుంది."
        return self._shorten_text(text) if text else "Admission is completed through entrance rank, document verification, and fee payment."

    def _summarize_courses(self, query: str, snippet: str, static_content: str) -> str:
        text = snippet or static_content or ""
        lower_query = (query or "").lower()
        query_tokens = set(re.findall(r"[a-zA-Z\u0c00-\u0c7f\u0900-\u097f]+", lower_query))

        course_name = None
        aliases = {
            "CSE": ("cse", "computer science", "computer science engineering", "సీఎస్‌ఈ", "సిఎస్ఇ", "సీఎస్‌సీ", "సీఎసఈ", "సీఎససీ", "సీఎస్సీ", "సిఎస్సీ"),
            "ECE": ("ece", "electronics and communication"),
            "EEE": ("eee", "electrical"),
            "IT": ("it", "information technology"),
            "Mechanical": ("mechanical",),
            "Civil": ("civil",),
            "AIML": ("aiml", "ai", "machine learning", "ai ml", "artificial intelligence and machine learning", "ఎఐఎంఎల్"),
            "Data Science": ("data science", "cse data science", "computer science data science", "ds", "డేటా సైన్స్"),
            "Bioinformatics": ("bioinformatics", "bio informatics", "bio information", "bio info", "బయో ఇన్ఫర్మేటిక్స్", "బయో ఇన్ఫర్మేషన్"),
            "Biotechnology": ("biotechnology", "bio technology", "బయోటెక్నాలజీ"),
        }
        for label, keys in aliases.items():
            matched = False
            for key in keys:
                key_norm = key.lower().strip()
                if " " in key_norm:
                    if key_norm in lower_query:
                        matched = True
                        break
                elif len(key_norm) <= 3 and key_norm.isascii():
                    if key_norm in query_tokens:
                        matched = True
                        break
                else:
                    if key_norm in lower_query:
                        matched = True
                        break
            if matched:
                course_name = label
                break

        if not course_name:
            lines = [line.strip("• ").strip() for line in text.splitlines() if line.strip()]
            selected = [line for line in lines if any(term in line.lower() for term in ("cse", "ece", "eee", "mechanical", "civil", "it", "mba", "mca"))]
            if selected:
                if self._is_telugu_session():
                    return "విజ్ఞాన్‌లో " + ", ".join(selected[:4]) + " వంటి కోర్సులు అందుబాటులో ఉంటాయి."
                return "At Vignan, you can consider programs like " + ", ".join(selected[:4]) + "."
            if self._is_telugu_session():
                return "విజ్ఞాన్‌లో B.Tech, PG, research programs అనేక బ్రాంచుల్లో అందుబాటులో ఉంటాయి."
            return self._shorten_text(text) if text else "Vignan offers B.Tech, PG, and research programs in multiple branches."

        # If the retrieved snippet does not actually mention the selected course,
        # ignore it and rely on the deterministic course template below.
        def _mentions_selected_course(source_text: str, label: str) -> bool:
            source = (source_text or "").lower()
            if not source:
                return False
            keys = aliases.get(label, ())
            for key in keys:
                key_norm = key.lower().strip()
                if not key_norm:
                    continue
                if " " in key_norm:
                    if key_norm in source:
                        return True
                elif len(key_norm) <= 3 and key_norm.isascii():
                    if re.search(rf"\b{re.escape(key_norm)}\b", source):
                        return True
                elif key_norm in source:
                    return True
            return False

        if text and not _mentions_selected_course(text, course_name):
            text = ""

        sentences = self._sentence_list(text)
        what_is = next((s for s in sentences if any(k in s.lower() for k in (course_name.lower(), "engineering", "program"))), "")
        subjects = next((s for s in sentences if any(k in s.lower() for k in ("subject", "curriculum", "programming", "data structures", "machine learning", "cloud", "circuits"))), "")
        skills = next((s for s in sentences if any(k in s.lower() for k in ("skill", "hands", "practical", "problem", "coding", "design", "innovation"))), "")
        careers = next((s for s in sentences if any(k in s.lower() for k in ("career", "job", "role", "placement", "recruit", "industry", "package"))), "")
        facilities = next((s for s in sentences if any(k in s.lower() for k in ("lab", "laboratory", "infrastructure", "workshop", "facility", "training"))), "")

        if not what_is:
            if self._is_telugu_session():
                what_is = f"{course_name} అనేది బలమైన టెక్నికల్ పునాది మరియు ప్రాక్టికల్ అభ్యాసంపై దృష్టి పెట్టే కోర్స్."
            else:
                what_is = f"{course_name} is a professional program focused on strong technical fundamentals and real-world applications."
        if not subjects:
            if self._is_telugu_session():
                subjects = "ఇందులో సాధారణంగా కోర్ సబ్జెక్టులు, ప్రోగ్రామింగ్ పునాది, విశ్లేషణాత్మక నైపుణ్యాలు, మరియు ఆధునిక టెక్నాలజీ అంశాలు నేర్పుతారు."
            else:
                subjects = "Students usually learn core domain subjects, programming and analytical foundations, and modern technology modules."
        if not skills:
            if self._is_telugu_session():
                skills = "ఈ కోర్స్ ద్వారా సమస్య పరిష్కరణ, టెక్నికల్ అమలు, కమ్యూనికేషన్, మరియు ప్రాజెక్ట్ నిర్వహణ నైపుణ్యాలు పెరుగుతాయి."
            else:
                skills = "The program helps students build problem-solving, technical implementation, communication, and project execution skills."
        if not careers:
            if self._is_telugu_session():
                careers = "కెరీర్ పరంగా సాఫ్ట్‌వేర్, కోర్ ఇండస్ట్రీ, ఉన్నత చదువులు, రీసెర్చ్, మరియు ఆంత్రప్రెన్యూర్షిప్ అవకాశాలు ఉంటాయి."
            else:
                careers = "Career opportunities include software and core industry roles, higher studies, research, and entrepreneurship pathways."
        if not facilities:
            if self._is_telugu_session():
                facilities = "విజ్ఞాన్‌లో ఆధునిక ల్యాబ్స్, ప్రాక్టికల్ వర్క్‌షాప్స్, మరియు ప్లేస్‌మెంట్‌కు ఉపయోగపడే శిక్షణ సహాయం అందుబాటులో ఉంటుంది."
            else:
                facilities = "At Vignan, students get access to modern labs, practical workshops, and placement-focused training support."

        if self._is_telugu_session():
            if course_name == "CSE":
                name = (self.memory.profile.name or "").strip()
                addr = _build_address(name, self.memory.language_style) if name else ""
                title = f"చాలా మంచి ఎంపిక {addr}!" if addr else "చాలా మంచి ఎంపిక!"
                self._skip_style_enforcement_once = True
                self._preserve_literal_response_once = True
                return (
                    f"{title}\n\n"
                    "CSE (Computer Science and Engineering) గురించి:\n"
                    "ఇది 4 సంవత్సరాల B.Tech కోర్సు.\n"
                    "ఈ కోర్సులో programming, data structures, artificial intelligence, cloud computing, software development వంటి టెక్నాలజీలను నేర్చుకుంటారు.\n"
                    "IT మరియు Software రంగంలో మంచి అవకాశాలు ఉంటాయి."
                )
            return (
                f"{course_name} అనేది ఇండస్ట్రీకి సిద్ధం చేసే అభ్యాసానికి ఉపయోగపడే కోర్స్. "
                f"{subjects} "
                f"{careers} "
                f"{facilities} "
                "ఈ కోర్స్ ఫీజు వివరాలు కూడా చెప్పాలా?"
            )
        return (
            f"{course_name} is a strong program for students aiming at industry-ready careers. "
            f"{subjects} "
            f"{careers} "
            f"{facilities} "
            "Would you like me to share the fee details for this course as well?"
        )

    def _summarize_labs(self, snippet: str, static_content: str) -> str:
        text = snippet or static_content or ""
        if text:
            return self._shorten_text(text, max_sentences=2)
        if self._is_telugu_session():
            return "విజ్ఞాన్‌లో modern computer labs, core engineering labs, మరియు practical workshops అందుబాటులో ఉన్నాయి."
        return "Vignan provides modern computer labs, core engineering laboratories, and practical workshops."

    def _summarize_campus(self, snippet: str, static_content: str) -> str:
        text = snippet or static_content or ""
        if text:
            return self._shorten_text(text, max_sentences=2)
        if self._is_telugu_session():
            return "విజ్ఞాన్ క్యాంపస్‌లో library, sports facilities, hostel, Wi-Fi, medical మరియు student support సదుపాయాలు ఉన్నాయి."
        return "Vignan campus offers library, sports facilities, hostel, Wi-Fi, medical, and student support services."

    @staticmethod
    def _sentence_list(text: str) -> list[str]:
        if not text:
            return []
        cleaned = re.sub(r"\s+", " ", text.replace("\n", " ")).strip()
        parts = re.split(r"(?<=[.!?])\s+", cleaned)
        return [part.strip() for part in parts if part.strip()]

    def _money_sentences(self, text: str) -> list[str]:
        return [
            sentence for sentence in self._sentence_list(text)
            if any(token in sentence.lower() for token in ("₹", "rs", "fee", "fees", "tuition", "lpa"))
        ]

    @staticmethod
    def _join_sentences(sentences: list[str]) -> str:
        joined = " ".join(sentence.strip() for sentence in sentences if sentence.strip())
        return re.sub(r"\s+", " ", joined).strip()

    def _shorten_text(self, text: str, max_sentences: int = 2) -> str:
        sentences = self._sentence_list(text)
        if not sentences:
            return text.strip()
        return self._join_sentences(sentences[:max_sentences])

    # ------------------------------------------------------------------
    # Voice/text mode controls
    # ------------------------------------------------------------------

    def _handle_mode_switch(self, text: str) -> Optional[str]:
        if self.voice_io is None:
            return None

        lower = text.lower().strip()
        words = set(lower.split())

        has_switch = bool(words & self._SWITCH_KEYWORDS) or "switch" in lower
        has_voice = bool(words & self._VOICE_KEYWORDS)
        has_text = bool(words & self._TEXT_KEYWORDS)
        requested_lang = self._detect_language_choice(text)

        if has_voice and has_switch:
            locked_lang = self.memory.session_language or self.voice_io.language
            return self.voice_io.switch_to_voice(locked_lang)

        if has_text and has_switch:
            return self.voice_io.switch_to_text()

        if requested_lang and (has_switch or len(lower.split()) <= 3):
            locked = (self.memory.session_language or "english").title()
            return f"Language is locked to {locked} for this session."

        return None

    # ------------------------------------------------------------------
    # Profile extraction helpers
    # ------------------------------------------------------------------

    def _extract_name_for_collection(self, text: str) -> Optional[str]:
        """Best-effort name extraction used only in NAME_COLLECTION."""
        structured = self.intent_detector.extract_name(text)
        if structured:
            return structured

        cleaned = re.sub(r"\s+", " ", (text or "").strip())
        if self._is_telugu_session() and self._contains_telugu_script(cleaned):
            blocked_patterns = (
                "mpc", "bipc", "cec", "mec", "commerce", "diploma",
                "software", "core", "management", "science",
                "cse", "ece", "eee", "it", "aiml", "fee", "fees", "scholarship", "placement", "hostel", "transport",
                "అవును", "కాదు", "వద్దు", "ఫీజు", "స్కాలర్", "ప్లేస్", "హాస్టల్", "ట్రాన్స్",
            )
            low = cleaned.lower()
            if len(cleaned.split()) <= 3 and not any(bp in low for bp in blocked_patterns):
                words = [w for w in cleaned.split() if w]
                if words:
                    return " ".join(words[:2])

        bare = self._extract_bare_name(text)
        if bare and self._is_name_only_input(text):
            return bare

        # Fallback for noisy STT transcripts: keep first 1-2 plausible words.
        tokens = re.findall(r"[^\W\d_]{2,}", text, flags=re.UNICODE)
        blocked = {
            "my", "name", "is", "i", "am", "this", "hello", "hi", "hey",
            "please", "fee", "fees", "hostel", "course", "admission", "placement",
            "scholarship", "mpc", "bipc", "cec", "mec", "diploma",
        }
        filtered = [t for t in tokens if t.lower() not in blocked]
        if not filtered:
            return None
        return " ".join(t.capitalize() for t in filtered[:2])

    def _extract_bare_name(self, text: str) -> Optional[str]:
        structured = self.intent_detector.extract_name(text)
        if structured:
            return structured
        stripped = re.sub(r"[.,!?;:]+", " ", text.strip())
        stripped = re.sub(r"\s+", " ", stripped)
        # Supports Unicode letters, not only A-Z (robust for STT output)
        if re.match(r"^[^\W\d_]{2,}(?:\s+[^\W\d_]{2,}){0,3}$", stripped, flags=re.UNICODE):
            non_name = {
                "hello", "hi", "hey", "yes", "no", "ok", "okay", "sure",
                "help", "want", "need", "how", "what", "when", "where", "which",
                "student", "parent", "sir", "madam", "please", "thanks",
                "admissions", "vignan", "university", "college",
            }
            words = stripped.lower().split()
            if not any(w in non_name for w in words):
                return " ".join(w.capitalize() for w in stripped.split())
        return None

    @staticmethod
    def _is_name_only_input(text: str) -> bool:
        cleaned = re.sub(r"[.,!?;:]+", " ", text.strip())
        cleaned = re.sub(r"\s+", " ", cleaned)
        # Name-like input should be short and not contain course/topic or question cues.
        if len(cleaned.split()) > 4:
            return False
        lower = cleaned.lower()
        blocked_words = {
            "fee", "fees", "hostel", "course", "courses", "admission", "placement", "placements",
            "scholarship", "how", "what", "when", "where", "why", "about", "tell", "details",
            "gurinchi", "cheppandi", "ela", "entha", "enti",
            "mpc", "bipc", "cec", "mec", "diploma", "cse", "ece", "eee", "it", "aiml",
            "mechanical", "civil", "mba", "mca", "bca", "computer", "science", "engineering",
            "software", "core", "research", "management", "exit", "stop", "yes", "no",
            "గురించి", "చెప్పండి", "ఎలా", "ఎంత", "ఏంటి", "కోర్స్", "ఫీజు", "హాస్టల్",
        }
        return not any(token in blocked_words for token in lower.split())

    def _store_name_and_continue(self, name: str) -> str:
        self.memory.set_name(name)
        self.memory.user_name = name
        self.memory.pending_question = "stream"
        self.memory.conversation_state = "EDUCATION_BACKGROUND"
        addr = _build_address(name, self.memory.language_style)

        if self._is_telugu_session():
            self._skip_style_enforcement_once = True
            self._preserve_literal_response_once = True
            return (
                f"సంతోషం {addr or name}!\n"
                "మీరు ఇంటర్మీడియట్‌లో ఏ గ్రూప్ చదివారు? (MPC / BiPC / Commerce)"
            )

        return (
            f"Nice to meet you, {addr}.\n"
            "May I know which group you studied in Intermediate? MPC, BiPC, CEC, MEC, or Diploma?"
        )

    def _sync_state_with_collected_metadata(self) -> None:
        """Make state transitions robust even if metadata was captured asynchronously."""
        state = self.memory.conversation_state
        if state == "NAME_COLLECTION" and self.memory.collected_name:
            self.memory.conversation_state = "EDUCATION_BACKGROUND"
            self.memory.pending_question = "stream"
            return
        if state == "EDUCATION_BACKGROUND" and self.memory.collected_stream:
            self.memory.conversation_state = "COURSE_INTEREST"
            self.memory.pending_question = "interest"
            return
        if state == "COURSE_INTEREST" and self.memory.collected_interest:
            self.memory.conversation_state = "COURSE_SUGGESTION"
            self.memory.pending_question = "course_detail_choice"

    def _update_memory(self, raw: str, normalized: str) -> None:
        combined = raw + " " + normalized
        inferred_intent = self._keyword_intent_from_raw(raw) or self.intent_detector.detect(normalized)
        is_side_question = inferred_intent in self._QA_INTENTS and self._looks_like_specific_question(raw, normalized)

        if is_side_question:
            return

        if not self.memory.profile.caller_type:
            caller = self.intent_detector.detect_caller(combined)
            if caller:
                self.memory.set_caller(caller)

        if not self.memory.profile.name:
            name = self.intent_detector.extract_name(combined)
            if name:
                self.memory.set_name(name)

        if not self.memory.collected_stream:
            stream = self.intent_detector.detect_stream(combined)
            if stream:
                self.memory.set_stream(stream)

        if not self.memory.collected_interest:
            interest = self.intent_detector.detect_interest(combined)
            if interest:
                self.memory.set_interest(interest)

        if self.memory.profile.hostel_required is None:
            hostel = self.intent_detector.detect_hostel(combined)
            if hostel is not None:
                self.memory.set_hostel(hostel)

    def _farewell_message(self) -> str:
        name = (self.memory.profile.name or "").strip()
        addr = _build_address(name, self.memory.language_style) if name else ""
        if self._is_telugu_session():
            if addr:
                self._skip_style_enforcement_once = True
                self._preserve_literal_response_once = True
                return (
                    f"ధన్యవాదాలు {addr}!\n"
                    "మీతో మాట్లాడటం ఆనందంగా ఉంది.\n"
                    "మీ విద్యాభవిష్యత్తుకు హృదయపూర్వక శుభాకాంక్షలు.\n"
                    "మరేదైనా సహాయం కావాలంటే ఎప్పుడైనా సంప్రదించండి."
                )
            self._skip_style_enforcement_once = True
            self._preserve_literal_response_once = True
            return (
                "ధన్యవాదాలు!\n"
                "మీతో మాట్లాడటం ఆనందంగా ఉంది.\n"
                "మీ విద్యాభవిష్యత్తుకు హృదయపూర్వక శుభాకాంక్షలు.\n"
                "మరేదైనా సహాయం కావాలంటే ఎప్పుడైనా సంప్రదించండి."
            )
        if addr:
            return (
                f"Thank you, {addr}. It was nice speaking with you. "
                "I wish you all the best for your admission journey at Vignan University. "
                "Have a wonderful day."
            )
        return (
            "Thank you. It was nice speaking with you. "
            "I wish you all the best for your admission journey at Vignan University. "
            "Have a wonderful day."
        )

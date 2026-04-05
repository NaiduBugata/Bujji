"""Memory Manager — tracks conversation context across the counselling session.

Stores student/parent profile details as they are revealed during the conversation
so that the assistant can give personalized, context-aware responses.
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any


@dataclass
class StudentProfile:
    """All facts the counsellor has gathered about the student so far."""
    name: Optional[str] = None
    parent_name: Optional[str] = None
    caller_type: Optional[str] = None          # "student" | "parent"
    intermediate_stream: Optional[str] = None  # MPC / BiPC / CEC / MEC / other
    interests: Optional[str] = None            # "software" | "core" | "research" | "management"
    preferred_course: Optional[str] = None     # CSE / ECE / CIVIL etc.
    hostel_required: Optional[bool] = None
    scholarship_needed: Optional[bool] = None
    transport_needed: Optional[bool] = None
    city_of_origin: Optional[str] = None


class ConversationMemory:
    """Full session memory: profile facts + conversation turn history."""

    def __init__(self) -> None:
        self.profile = StudentProfile()
        self.turns: List[Dict[str, str]] = []          # {"role": "user"|"assistant", "text": ...}
        self.last_intent: Optional[str] = None
        self.last_topic: Optional[str] = None
        self.pending_question: Optional[str] = None    # follow-up the assistant asked
        self.greeted: bool = False
        self.collected_name: bool = False
        self.collected_stream: bool = False
        self.collected_interest: bool = False
        self.language_style: str = "english"           # "english" | "telugu"
        self.user_name: Optional[str] = None           # explicit alias for conversational metadata
        self.session_language: Optional[str] = None     # locked language selected at session start
        self.language_locked: bool = False
        self.conversation_state: str = "GREETING"
        self.extra: Dict[str, Any] = {}               # arbitrary extra facts

    # ------------------------------------------------------------------
    # Turn management
    # ------------------------------------------------------------------

    def add_user_turn(self, text: str) -> None:
        self.turns.append({"role": "user", "text": text})

    def add_assistant_turn(self, text: str) -> None:
        self.turns.append({"role": "assistant", "text": text})
        if len(self.turns) > 8:           # keep last 4 exchanges only
            self.turns = self.turns[-8:]

    # ------------------------------------------------------------------
    # Profile helpers
    # ------------------------------------------------------------------

    def update_from_intent(self, intent: str) -> None:
        self.last_intent = intent

    def set_stream(self, stream: str) -> None:
        self.profile.intermediate_stream = stream
        self.collected_stream = True

    def set_interest(self, interest: str) -> None:
        self.profile.interests = interest
        self.collected_interest = True

    def set_name(self, name: str) -> None:
        self.profile.name = name
        self.user_name = name
        self.collected_name = True

    def set_caller(self, caller: str) -> None:
        self.profile.caller_type = caller

    def set_hostel(self, required: bool) -> None:
        self.profile.hostel_required = required

    # ------------------------------------------------------------------
    # Summaries for response generator
    # ------------------------------------------------------------------

    def profile_summary(self) -> str:
        parts = []
        if self.profile.name:
            parts.append(f"student name: {self.profile.name}")
        if self.profile.intermediate_stream:
            parts.append(f"stream: {self.profile.intermediate_stream}")
        if self.profile.interests:
            parts.append(f"interest: {self.profile.interests}")
        if self.profile.preferred_course:
            parts.append(f"preferred course: {self.profile.preferred_course}")
        return ", ".join(parts) if parts else "no profile info yet"

    def recent_context(self, n: int = 6) -> List[Dict[str, str]]:
        """Return last n turns for context."""
        return self.turns[-n:]

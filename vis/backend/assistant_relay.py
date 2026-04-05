from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import threading
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.conversation_events import append_aux_event, append_message, append_status, reset_events


COUNSELLOR_RE = re.compile(r"^Counsellor(?: \[[^\]]+\])?:\s*(.*)$")
INPUT_RE = re.compile(r"^\[INPUT\]\s*(.+)$")
TRANSLATE_RE = re.compile(r"^\[\s*translate\s*\]\s*(.*?)\s*→\s*(.+)$")
MIC_HEARD_RE = re.compile(r"^\[\s*mic\s*\]\s*(?:Azure heard|Heard):\s*(.+)$")
MIC_LISTENING_RE = re.compile(r"^\[\s*mic\s*\].*speak now", re.IGNORECASE)
STATUS_MAP = {
    "[VOICE] Retrieval + response generation started": "🧠 Processing",
    "[VOICE] Speech synthesis started": "🔊 Speaking",
    "[VOICE] Speech synthesis completed": "🎤 Listening",
}
FACILITY_QUERY_RE = re.compile(
    r"\b(class\s*rooms?|classrooms?|labs?|laborator(?:y|ies)|campus\s+labs?|classroom\s+facilit(?:y|ies)|lab\s+facilit(?:y|ies)|computer\s+labs?|science\s+labs?|engineering\s+labs?|practical\s+labs?|lab\s+equipment|laboratory\s+equipment|workshops?)\b",
    re.IGNORECASE,
)
FACILITY_QUERY_TERMS = (
    "తరగతి గది",
    "తరగతి గదులు",
    "క్లాస్ రూమ్",
    "క్లాస్ రూమ్స్",
    "క్లాస్‌రూమ్",
    "క్లాస్‌రూమ్స్",
    "ల్యాబ్",
    "ల్యాబ్స్",
    "ల్యాబొరేటరీ",
    "ల్యాబొరేటరీస్",
    "ప్రయోగశాల",
    "ప్రయోగశాలలు",
    "వర్క్ షాప్",
    "వర్క్‌షాప్",
    "వర్క్ షాప్స్",
    "కक्षा",
    "कक्षाएं",
    "क्लासरूम",
    "क्लासरूम्स",
    "लैब",
    "लैब्स",
    "प्रयोगशाला",
    "प्रयोगशालाएं",
    "प्रैक्टिकल लैब",
    "वर्कशॉप",
)


def _is_facility_query(*texts: str) -> bool:
    for text in texts:
        candidate = (text or "").strip()
        if not candidate:
            continue
        lowered = candidate.lower()
        if FACILITY_QUERY_RE.search(lowered):
            return True
        if any(term in lowered for term in FACILITY_QUERY_TERMS):
            return True
    return False


class ConversationParser:
    def __init__(self) -> None:
        self._assistant_lines: list[str] = []
        self._skip_next_input = False
        self._last_user_text = ""
        self._last_facility_trigger = ""

    def _emit_facility_trigger(self, *texts: str) -> None:
        if not _is_facility_query(*texts):
            return

        query = " | ".join(part.strip() for part in texts if part and part.strip())
        normalized_query = re.sub(r"\s+", " ", query).strip().lower()
        if not normalized_query or normalized_query == self._last_facility_trigger:
            return

        append_aux_event({
            "type": "ui_trigger",
            "name": "facility_video",
            "query": query,
        })
        self._last_facility_trigger = normalized_query

    def process_line(self, raw_line: str) -> None:
        line = raw_line.rstrip("\r\n")
        stripped = line.strip()

        if self._assistant_lines and self._should_flush_assistant(stripped):
            self._flush_assistant()

        match = COUNSELLOR_RE.match(stripped)
        if match:
            self._assistant_lines = [match.group(1).strip()] if match.group(1).strip() else []
            return

        if self._assistant_lines:
            if stripped:
                self._assistant_lines.append(stripped)
            else:
                self._flush_assistant()
            return

        if not stripped:
            return

        mic_heard = MIC_HEARD_RE.match(stripped)
        if mic_heard:
            heard_text = mic_heard.group(1).strip()
            if heard_text and heard_text != self._last_user_text:
                append_message("user", heard_text)
                self._last_user_text = heard_text
                self._emit_facility_trigger(heard_text)
            append_status("🧠 Processing")
            self._skip_next_input = True
            return

        if MIC_LISTENING_RE.match(stripped):
            append_status("🎤 Listening")
            return

        translated = TRANSLATE_RE.match(stripped)
        if translated:
            original_text = translated.group(1).strip()
            translated_text = translated.group(2).strip()
            if original_text and original_text != self._last_user_text:
                append_message("user", original_text)
                self._last_user_text = original_text
                self._emit_facility_trigger(original_text, translated_text)
                append_status("🧠 Processing")
                self._skip_next_input = True
            return

        user_input = INPUT_RE.match(stripped)
        if user_input:
            if self._skip_next_input:
                self._skip_next_input = False
                return
            input_text = user_input.group(1).strip()
            if input_text and input_text != self._last_user_text:
                append_message("user", input_text)
                self._last_user_text = input_text
                self._emit_facility_trigger(input_text)
            append_status("🧠 Processing")
            return

        for marker, status in STATUS_MAP.items():
            if stripped == marker or stripped.startswith(marker):
                append_status(status)
                break

    def finalize(self) -> None:
        self._flush_assistant()

    def _flush_assistant(self) -> None:
        if self._assistant_lines:
            assistant_text = "\n".join(self._assistant_lines)
            append_message("assistant", assistant_text)
            self._emit_facility_trigger(assistant_text)
        self._assistant_lines = []

    @staticmethod
    def _should_flush_assistant(stripped: str) -> bool:
        return not stripped or stripped.startswith("[") or stripped.startswith("═") or stripped.startswith("─") or stripped.startswith("=")


def _build_parser() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Relay counselling_main output to backend transcript stream")
    parser.add_argument("--voice", action="store_true", default=False)
    parser.add_argument("--language", default="telugu")
    return parser.parse_args()


def _resolve_assistant_python(assistant_dir: Path) -> str:
    """Prefer agent-local Python so voice deps (PyAudio) are always available."""
    if os.name == "nt":
        candidate = assistant_dir / ".venv" / "Scripts" / "python.exe"
    else:
        candidate = assistant_dir / ".venv" / "bin" / "python"
    if candidate.exists():
        return str(candidate)
    return sys.executable


def _stream_reader(stream, parser: ConversationParser | None, printer) -> None:
    try:
        for line in iter(stream.readline, ""):
            if not line:
                break
            printer.write(line)
            printer.flush()
            if parser is not None:
                parser.process_line(line)
    finally:
        try:
            stream.close()
        except Exception:
            pass


def main() -> int:
    args = _build_parser()
    assistant_dir = PROJECT_ROOT / "agent"
    assistant_script = assistant_dir / "counselling_main.py"
    assistant_python = _resolve_assistant_python(assistant_dir)

    env = os.environ.copy()
    env.setdefault("PYTHONUNBUFFERED", "1")
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("MIC_DEBUG", "1")

    reset_events()
    append_status("🎤 Listening")

    command = [assistant_python, str(assistant_script.name)]
    if args.voice:
        command.append("--voice")
    command.extend(["--language", args.language])

    process = subprocess.Popen(
        command,
        cwd=str(assistant_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=None,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        env=env,
    )

    parser = ConversationParser()
    stdout_thread = threading.Thread(target=_stream_reader, args=(process.stdout, parser, sys.stdout), daemon=True)
    stderr_thread = threading.Thread(target=_stream_reader, args=(process.stderr, None, sys.stderr), daemon=True)
    stdout_thread.start()
    stderr_thread.start()

    exit_code = process.wait()
    stdout_thread.join(timeout=1)
    stderr_thread.join(timeout=1)
    parser.finalize()
    append_status("🎤 Listening")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
from __future__ import annotations

import re
from typing import Iterable, List


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|(?<=।)\s+")


def split_sentences(text: str) -> List[str]:
    normalized = re.sub(r"\s+", " ", (text or "").strip())
    if not normalized:
        return []

    sentences = [part.strip() for part in _SENTENCE_SPLIT_RE.split(normalized) if part.strip()]
    if len(sentences) == 1:
        fallback = [part.strip() for part in re.split(r"\s*[;:]\s+", normalized) if part.strip()]
        if len(fallback) > 1:
            sentences = fallback
    return sentences or [normalized]


def chunk_paragraph(
    paragraph: str,
    *,
    min_words: int = 200,
    max_words: int = 400,
    min_sentences: int = 2,
    max_sentences: int = 10,
) -> List[str]:
    text = re.sub(r"\s+", " ", (paragraph or "").strip())
    if not text:
        return []

    sentences = split_sentences(text)
    total_words = len(text.split())
    if total_words <= max_words:
        return [text]

    chunks: List[str] = []
    index = 0
    while index < len(sentences):
        window: List[str] = []
        window_words = 0
        window_sentences = 0

        while index < len(sentences):
            sentence = sentences[index].strip()
            if not sentence:
                index += 1
                continue

            sentence_words = len(sentence.split())
            can_close = window_words >= min_words and window_sentences >= min_sentences
            would_exceed_words = (window_words + sentence_words) > max_words
            would_exceed_sentences = window_sentences >= max_sentences

            if window and can_close and (would_exceed_words or would_exceed_sentences):
                break

            window.append(sentence)
            window_words += sentence_words
            window_sentences += 1
            index += 1

            if window_words >= max_words and window_sentences >= min_sentences:
                break

        if not window:
            window = [sentences[index]]
            index += 1

        chunks.append(" ".join(window).strip())

    deduped: List[str] = []
    for chunk in chunks:
        if not deduped or chunk != deduped[-1]:
            deduped.append(chunk)
    return deduped


def build_chunks(
    paragraphs: Iterable[str],
    *,
    min_words: int = 200,
    max_words: int = 400,
    min_sentences: int = 2,
    max_sentences: int = 10,
) -> List[str]:
    chunks: List[str] = []
    buffer: List[str] = []
    buffer_words = 0

    def _flush_buffer() -> None:
        nonlocal buffer, buffer_words
        if not buffer:
            return
        combined = " ".join(part.strip() for part in buffer if part.strip()).strip()
        if combined:
            pieces = chunk_paragraph(
                combined,
                min_words=min_words,
                max_words=max_words,
                min_sentences=min_sentences,
                max_sentences=max_sentences,
            )
            chunks.extend(pieces)
        buffer = []
        buffer_words = 0

    for paragraph in paragraphs:
        text = re.sub(r"\s+", " ", (paragraph or "").strip())
        if not text:
            continue

        word_count = len(text.split())

        if word_count >= min_words:
            _flush_buffer()
            pieces = chunk_paragraph(
                text,
                min_words=min_words,
                max_words=max_words,
                min_sentences=min_sentences,
                max_sentences=max_sentences,
            )
            chunks.extend(pieces)
            continue

        if buffer_words and (buffer_words + word_count) > max_words:
            _flush_buffer()

        buffer.append(text)
        buffer_words += word_count

        if buffer_words >= min_words:
            _flush_buffer()

    _flush_buffer()
    return chunks
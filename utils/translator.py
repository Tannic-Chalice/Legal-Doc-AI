"""
utils/translator.py
-------------------
Translate non-English text to English using deep-translator (Google Translate backend).

Falls back gracefully: if translation fails, returns the original text so
classification can still proceed (the model will handle it or it'll be
classified with lower confidence).
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Max chars to send in a single batch (Google Translate limit ≈ 5000)
_CHUNK_SIZE = 4500


def translate_to_english(text: str, source_lang: str = "auto") -> str:
    """
    Translate `text` to English.

    Parameters
    ----------
    text        : Source text (any language)
    source_lang : ISO 639-1 code of source language, or "auto" for auto-detection

    Returns
    -------
    Translated English text, or original text on failure.
    """
    if not text or not text.strip():
        return text

    if source_lang == "en":
        return text

    try:
        from deep_translator import GoogleTranslator

        # deep-translator uses "auto" for auto-detection
        src = source_lang if source_lang != "auto" else "auto"

        # Split long text into chunks
        chunks     = _split_text(text, _CHUNK_SIZE)
        translated = []

        for chunk in chunks:
            result = GoogleTranslator(source=src, target="en").translate(chunk)
            translated.append(result or chunk)

        return " ".join(translated)

    except Exception as e:
        logger.warning(f"Translation failed ({e}), using original text")
        return text


def _split_text(text: str, max_size: int) -> list:
    """Split text at sentence boundaries to avoid mid-sentence truncation."""
    if len(text) <= max_size:
        return [text]

    # Try splitting at sentence-ending punctuation
    sentences = text.replace("\n", " ").split(". ")
    chunks    = []
    current   = ""

    for sentence in sentences:
        candidate = current + sentence + ". "
        if len(candidate) <= max_size:
            current = candidate
        else:
            if current:
                chunks.append(current.strip())
            current = sentence + ". "

    if current.strip():
        chunks.append(current.strip())

    return chunks if chunks else [text[:max_size]]

def translate_text(text: str, target_lang: str, source_lang: str = "auto") -> str:
    """
    Translate text to any target language.
    """

    if not text or not text.strip():
        return text

    try:
        from deep_translator import GoogleTranslator

        chunks = _split_text(text, _CHUNK_SIZE)
        translated = []

        for chunk in chunks:
            result = GoogleTranslator(
                source=source_lang,
                target=target_lang
            ).translate(chunk)

            translated.append(result or chunk)

        return " ".join(translated)

    except Exception as e:
        logger.warning(f"Translation failed ({e})")
        return text
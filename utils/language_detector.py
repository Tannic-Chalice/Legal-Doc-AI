"""
utils/language_detector.py
---------------------------
Language detection with support for English and major Indian languages.

Uses `langdetect` (Google's language detection library).
Returns ISO 639-1 code, human-readable name, and confidence float.

Supported language codes → names
---------------------------------
en  → English
hi  → Hindi
kn  → Kannada
ta  → Tamil
te  → Telugu
ml  → Malayalam
mr  → Marathi
bn  → Bengali
gu  → Gujarati
pa  → Punjabi
or  → Odia
"""

import logging
from typing import Tuple

logger = logging.getLogger(__name__)

SUPPORTED_LANG_NAMES = {
    "en": "English",
    "hi": "Hindi",
    "kn": "Kannada",
    "ta": "Tamil",
    "te": "Telugu",
    "ml": "Malayalam",
    "mr": "Marathi",
    "bn": "Bengali",
    "gu": "Gujarati",
    "pa": "Punjabi",
    "or": "Odia",
    "ur": "Urdu",
}


def detect_language(text: str) -> Tuple[str, str, float]:
    """
    Detect the language of `text`.

    Returns
    -------
    (lang_code, lang_name, confidence)
        lang_code   : ISO 639-1 code, e.g. "hi"
        lang_name   : Human-readable name, e.g. "Hindi"
        confidence  : float in [0, 1]
    """
    if not text or not text.strip():
        return "en", "English", 1.0

    # Use first 500 chars for speed
    sample = text[:500]

    try:
        from langdetect import detect_langs, DetectorFactory
        DetectorFactory.seed = 0    # reproducibility

        results = detect_langs(sample)
        if results:
            best = results[0]
            code = best.lang
            conf = float(best.prob)
        else:
            code, conf = "en", 1.0

    except Exception as e:
        logger.warning(f"langdetect error: {e}, defaulting to English")
        code, conf = "en", 1.0

    # Map to human-readable name; unknown langs treated as English
    name = SUPPORTED_LANG_NAMES.get(code, f"Unknown ({code})")
    if code not in SUPPORTED_LANG_NAMES:
        logger.info(f"Unsupported lang '{code}' — treating as English")
        code = "en"
        name = "English"
        conf = 0.5

    logger.debug(f"Detected: {name} ({code}) conf={conf:.3f}")
    return code, name, conf

"""
utils/preprocess.py
-------------------
Text extraction from PDFs and text cleaning for legal documents.

Functions
---------
extract_text_from_pdf(path)  -> str
clean_text(text)             -> str
"""

import re
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# ─── Noise patterns common in legal PDFs ─────────────────────────────────────
_NOISE_PATTERNS = [
    r"\bpage\s+\d+\s+of\s+\d+\b",        # "Page 3 of 12"
    r"\bconfidential\b",
    r"[-─═]{4,}",                          # Horizontal rules
    r"\s{3,}",                             # Excess whitespace (handled separately)
    r"\x00",                               # Null bytes
    r"\ufffd",                             # Unicode replacement char
]

_COMPILED_NOISE = [re.compile(p, re.IGNORECASE) for p in _NOISE_PATTERNS]


def extract_text_from_pdf(path: str) -> str:
    """
    Extract plain text from a PDF file.
    Uses PyPDF2 first; falls back to pdfminer.six if PyPDF2 yields nothing.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    text = _pypdf2_extract(path)
    if len(text.strip()) < 100:
        logger.info("PyPDF2 gave sparse text, trying pdfminer…")
        text = _pdfminer_extract(path)

    logger.info(f"Extracted {len(text)} chars from {path.name}")
    return text


def _pypdf2_extract(path: Path) -> str:
    try:
        import PyPDF2
        pages = []
        with open(path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            for page in reader.pages:
                pages.append(page.extract_text() or "")
        return "\n".join(pages)
    except Exception as e:
        logger.warning(f"PyPDF2 failed: {e}")
        return ""


def _pdfminer_extract(path: Path) -> str:
    try:
        from pdfminer.high_level import extract_text as pm_extract
        return pm_extract(str(path))
    except Exception as e:
        logger.warning(f"pdfminer failed: {e}")
        return ""


def clean_text(text: str) -> str:
    """
    Clean legal document text:
    1. Lowercase
    2. Remove noise patterns
    3. Collapse whitespace
    4. Strip leading/trailing whitespace
    """
    if not text:
        return ""

    # Apply noise patterns
    for pattern in _COMPILED_NOISE:
        text = pattern.sub(" ", text)

    # Normalise unicode quotes and dashes
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2013", "-").replace("\u2014", "-")

    # Collapse multiple spaces / newlines
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)

    return text.strip()

"""
model/explain.py
----------------
Explainability layer using LIME (Local Interpretable Model-agnostic Explanations).
Falls back to TF-IDF importance when LIME is unavailable.

Public API
----------
build_explanation(text, classifier, predicted_label) -> dict
    Returns:
        {
          "top_words":        [(word, weight), ...],   # sorted by |weight| desc
          "highlighted_html": str,                     # HTML with <mark> spans
        }
"""

import re
import logging
import html as html_lib
from typing import List, Tuple, Dict, Any

import numpy as np

logger = logging.getLogger(__name__)

# ─── Label ordering ───────────────────────────────────────────────────────────
LABEL_LIST = ["Criminal", "Civil", "Corporate", "Constitutional", "Family Law"]


# ─── LIME explainer ───────────────────────────────────────────────────────────
def _lime_explain(text: str, classifier, predicted_label: str) -> List[Tuple[str, float]]:
    """Run LIME on `text` and return (word, weight) pairs for the predicted class."""
    from lime.lime_text import LimeTextExplainer

    class_names = LABEL_LIST
    explainer   = LimeTextExplainer(class_names=class_names, random_state=42)

    label_idx = class_names.index(predicted_label) if predicted_label in class_names else 0

    # Limit text length to keep LIME fast
    short_text = " ".join(text.split()[:300])

    explanation = explainer.explain_instance(
        short_text,
        classifier.predict_proba,
        num_features=20,
        num_samples=200,     # Reduced for speed; increase to 500 for accuracy
        labels=[label_idx],
    )

    word_weights = explanation.as_list(label=label_idx)
    return word_weights   # [(word, weight), ...]


# ─── TF-IDF fallback ──────────────────────────────────────────────────────────
def _tfidf_explain(text: str, predicted_label: str) -> List[Tuple[str, float]]:
    """
    Simple fallback: score words by co-occurrence with label-specific keywords.
    Returns (word, weight) pairs.
    """
    from model.predict import KEYWORD_RULES

    text_lower = text.lower()
    words      = re.findall(r"\b[a-z]{3,}\b", text_lower)
    unique     = list(dict.fromkeys(words))          # preserve order, deduplicate

    label_keywords = set(kw.lower() for kw in KEYWORD_RULES.get(predicted_label, []))
    all_keywords   = set(
        kw.lower()
        for kws in KEYWORD_RULES.values()
        for kw in kws
    )

    pairs = []
    for w in unique:
        if w in label_keywords:
            pairs.append((w, 0.9 + np.random.uniform(0, 0.1)))
        elif w in all_keywords:
            pairs.append((w, -0.3 - np.random.uniform(0, 0.2)))
        else:
            continue

    pairs.sort(key=lambda x: abs(x[1]), reverse=True)
    return pairs[:20]


# ─── HTML highlighter ─────────────────────────────────────────────────────────
def _build_highlighted_html(text: str, top_words: List[Tuple[str, float]]) -> str:
    """
    Wrap important words in the text with <mark> spans coloured by weight.
    Positive weight → green tint (supports classification).
    Negative weight → red tint (opposes classification).
    """
    pos_words = {w.lower(): w for w, score in top_words if score > 0}
    neg_words = {w.lower(): w for w, score in top_words if score < 0}

    # Escape HTML then mark words
    escaped = html_lib.escape(text[:2000])  # Limit display length

    # Build regex pattern from all highlight words
    all_highlight = {**pos_words, **neg_words}
    if not all_highlight:
        return f"<p class='doc-text'>{escaped}</p>"

    # Sort by length desc to avoid partial matches
    pattern_words = sorted(all_highlight.keys(), key=len, reverse=True)
    pattern       = r"\b(" + "|".join(re.escape(w) for w in pattern_words) + r")\b"

    def replacer(match: re.Match) -> str:
        word      = match.group(0)
        word_key  = word.lower()
        if word_key in pos_words:
            return f'<mark class="highlight-pos" title="Supports classification">{html_lib.escape(word)}</mark>'
        elif word_key in neg_words:
            return f'<mark class="highlight-neg" title="Against classification">{html_lib.escape(word)}</mark>'
        return html_lib.escape(word)

    highlighted = re.sub(pattern, replacer, escaped, flags=re.IGNORECASE)

    # Wrap paragraphs
    paragraphs = [
        f"<p class='doc-text'>{p.strip()}</p>"
        for p in highlighted.split("\n")
        if p.strip()
    ]
    return "\n".join(paragraphs) if paragraphs else f"<p class='doc-text'>{highlighted}</p>"


# ─── Public entry point ───────────────────────────────────────────────────────
def build_explanation(text: str, classifier, predicted_label: str) -> Dict[str, Any]:
    """
    Build an explanation for the prediction.

    Returns
    -------
    {
      "top_words":        [(word, weight), ...],
      "highlighted_html": str,
    }
    """
    top_words: List[Tuple[str, float]] = []

    # ── Try LIME first ────────────────────────────────────────────────────────
    try:
        top_words = _lime_explain(text, classifier, predicted_label)
        logger.info(f"LIME explanation generated ({len(top_words)} features)")
    except Exception as lime_err:
        logger.warning(f"LIME failed ({lime_err}), using TF-IDF fallback")
        top_words = _tfidf_explain(text, predicted_label)

    # Normalise: ensure weights are plain Python floats for JSON serialisation
    top_words = [(w, float(s)) for w, s in top_words]

    highlighted = _build_highlighted_html(text, top_words)

    return {
        "top_words":        top_words,
        "highlighted_html": highlighted,
    }

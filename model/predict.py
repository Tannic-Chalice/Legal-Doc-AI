"""
model/predict.py
----------------
LegalClassifier — loads a fine-tuned BERT model (or falls back to a
keyword-heuristic classifier when no checkpoint is found) and exposes
a single `.predict(text) -> dict` interface.

Classes
-------
LegalClassifier
    .predict(text: str) -> {"label": str, "confidence": float, "all_scores": dict}
"""

import os
import re
import logging
import json
from pathlib import Path
from typing import Dict, Any

import numpy as np
import torch
import torch.nn.functional as F

logger = logging.getLogger(__name__)

# ─── Label set ────────────────────────────────────────────────────────────────
LABEL2ID = {
    "Criminal":      0,
    "Civil":         1,
    "Corporate":     2,
    "Constitutional":3,
    "Family Law":    4,
}
ID2LABEL = {v: k for k, v in LABEL2ID.items()}

def build_classification_summary(label, confidence):
    confidence_pct = round(confidence * 100, 1)

    descriptions = {
        "Criminal":
            "This document primarily concerns criminal law issues such as offences, arrests, prosecution, bail, or criminal proceedings.",

        "Civil":
            "This document primarily concerns civil law matters involving contracts, property disputes, damages, injunctions, or civil remedies.",

        "Corporate":
            "This document primarily concerns corporate or commercial law matters involving companies, shareholders, insolvency, governance, or business transactions.",

        "Constitutional":
            "This document primarily concerns constitutional issues involving fundamental rights, judicial review, constitutional validity, or government actions.",

        "Family Law":
            "This document primarily concerns family law issues such as marriage, divorce, custody, maintenance, succession, or guardianship."
    }

    reliability = (
        "The classification is highly reliable."
        if confidence_pct >= 85
        else "The classification is reasonably reliable but should be reviewed."
    )

    return (
        f"This document has been classified as {label} with "
        f"{confidence_pct}% confidence. "
        f"{descriptions.get(label, '')} "
        f"{reliability}"
    )

# ─── Path to saved model ──────────────────────────────────────────────────────
MODEL_DIR = Path("model/saved_model")

# ─── Keyword fallback (used when no trained checkpoint exists) ─────────────────
KEYWORD_RULES: Dict[str, list] = {
    "Criminal": [
        "accused", "fir", "chargesheet", "bail", "conviction", "acquittal",
        "murder", "theft", "robbery", "ipc", "crpc", "offence", "arrest",
        "prosecution", "imprisonment", "sentence", "culpable homicide",
        "criminal conspiracy", "abetment", "dowry death", "kidnapping",
        "bailable", "non-bailable", "sessions court", "magistrate",
    ],
    "Civil": [
        "plaintiff", "defendant", "specific performance", "injunction",
        "tort", "damages", "decree", "suit", "specific relief", "contract",
        "breach", "property", "possession", "easement", "limitation act",
        "civil court", "civil procedure", "cpc", "plaint", "written statement",
        "execution", "mesne profits", "declaration",
    ],
    "Corporate": [
        "company", "shareholder", "director", "board", "sebi", "ipo",
        "securities", "merger", "acquisition", "dividend", "debenture",
        "memorandum", "articles of association", "companies act",
        "corporate", "insolvency", "ibc", "nclt", "nclat", "llp",
        "partnership", "arbitration", "icc", "anti-dilution", "buyback",
    ],
    "Constitutional": [
        "article", "constitution", "fundamental rights", "writ", "petition",
        "mandamus", "certiorari", "habeas corpus", "quo warranto",
        "parliament", "legislature", "amendment", "directive principles",
        "judicial review", "ultra vires", "vires", "preamble", "schedule",
        "supreme court", "high court", "constitutional validity",
        "violation", "right to life", "freedom", "equality",
    ],
    "Family Law": [
        "divorce", "matrimonial", "alimony", "custody", "guardianship",
        "maintenance", "marriage", "hindu marriage act", "muslim personal law",
        "child", "adoption", "cruelty", "desertion", "bigamy",
        "succession", "inheritance", "hindu succession", "dowry",
        "domestic violence", "protection order", "family court",
    ],
}


class KeywordClassifier:
    """
    Simple TF-weighted keyword voting classifier.
    Used as a drop-in when the BERT model is unavailable.
    """

    def predict(self, text: str) -> Dict[str, Any]:
        text_lower = text.lower()
        words = re.findall(r"\b\w+\b", text_lower)
        total_words = max(len(words), 1)

        raw_scores: Dict[str, float] = {}
        for label, keywords in KEYWORD_RULES.items():
            count = sum(text_lower.count(kw.lower()) for kw in keywords)
            raw_scores[label] = count / total_words

        total = sum(raw_scores.values()) or 1.0
        scores = {k: v / total for k, v in raw_scores.items()}

        best_label = max(scores, key=scores.get)
        return {
            "label":      best_label,
            "confidence": scores[best_label],
            "all_scores": scores,
            "plain_summary": build_classification_summary(
            best_label,
            scores[best_label] )
        }


class BERTClassifier:
    """
    Loads a fine-tuned bert-base-uncased (or any HF checkpoint) from
    MODEL_DIR and performs classification.
    """

    def __init__(self, model_dir: Path):
        from transformers import AutoTokenizer, AutoModelForSequenceClassification

        logger.info(f"Loading BERT model from {model_dir}")
        self.tokenizer = AutoTokenizer.from_pretrained(str(model_dir))
        self.model     = AutoModelForSequenceClassification.from_pretrained(str(model_dir))
        self.model.eval()
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model.to(self.device)
        logger.info(f"Model loaded on {self.device}")

        # Load label mapping from config if present
        config_path = model_dir / "config.json"
        if config_path.exists():
            cfg = json.loads(config_path.read_text())
            id2label = cfg.get("id2label", {})
            if id2label:
                self._id2label = {int(k): v for k, v in id2label.items()}
            else:
                self._id2label = ID2LABEL
        else:
            self._id2label = ID2LABEL

    def predict(self, text: str) -> Dict[str, Any]:
        # Truncate to 512 tokens (BERT limit)
        inputs = self.tokenizer(
            text,
            return_tensors="pt",
            truncation=True,
            max_length=512,
            padding=True,
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        with torch.no_grad():
            logits = self.model(**inputs).logits

        probs = F.softmax(logits, dim=-1).squeeze().cpu().numpy()
        pred_idx = int(np.argmax(probs))

        all_scores = {
            self._id2label.get(i, f"Class_{i}"): float(probs[i])
            for i in range(len(probs))
        }

        pred_label = self._id2label.get(
            pred_idx,
            f"Class_{pred_idx}"
        )

        return {
            "label": pred_label,
            "confidence": float(probs[pred_idx]),
            "all_scores": all_scores,
            "plain_summary": build_classification_summary(
                pred_label,
                float(probs[pred_idx])
            )
        }

    def get_embeddings(self, text: str):
        """Return last hidden-state for LIME/SHAP."""
        inputs = self.tokenizer(
            text, return_tensors="pt", truncation=True,
            max_length=512, padding=True,
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with torch.no_grad():
            output = self.model(**inputs, output_hidden_states=True)
        return output.hidden_states[-1].squeeze(0).cpu().numpy()

    def predict_proba(self, texts):
        """
        Batch prediction returning probability array.
        Expected by LIME: input is list[str], output is np.ndarray (N, C).
        """
        results = []
        for text in texts:
            r = self.predict(text)
            scores = [r["all_scores"].get(ID2LABEL[i], 0.0) for i in range(len(ID2LABEL))]
            results.append(scores)
        return np.array(results)


class LegalClassifier:
    """
    Public interface. Automatically selects BERTClassifier if a saved
    checkpoint exists, otherwise falls back to KeywordClassifier.
    """

    def __init__(self):
        if MODEL_DIR.exists() and any(MODEL_DIR.iterdir()):
            try:
                self._clf = BERTClassifier(MODEL_DIR)
                self._mode = "bert"
                logger.info("Using BERT classifier")
            except Exception as e:
                logger.warning(f"BERT load failed ({e}), falling back to keyword classifier")
                self._clf = KeywordClassifier()
                self._mode = "keyword"
        else:
            logger.info("No saved model found — using keyword heuristic classifier")
            self._clf = KeywordClassifier()
            self._mode = "keyword"

    # ------------------------------------------------------------------
    def predict(self, text: str) -> Dict[str, Any]:
        return self._clf.predict(text)

    # ------------------------------------------------------------------
    def predict_proba(self, texts):
        """Batch predict_proba for LIME."""
        if self._mode == "bert":
            return self._clf.predict_proba(texts)
        # Keyword fallback: predict each independently
        results = []
        for t in texts:
            r = self._clf.predict(t)
            row = [r["all_scores"].get(ID2LABEL[i], 0.0) for i in range(len(ID2LABEL))]
            results.append(row)
        return np.array(results)

    # ------------------------------------------------------------------
    @property
    def mode(self) -> str:
        return self._mode

    @property
    def id2label(self) -> Dict[int, str]:
        return ID2LABEL

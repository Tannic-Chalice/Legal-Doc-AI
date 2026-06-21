"""
modules/conformal.py
Conformal Legal Classification - distribution-free prediction sets + abstention.

NO external API. Pure NumPy over your existing LegalClassifier's softmax scores.

Method (split conformal, LAC score):
  nonconformity(x, y) = 1 - P(y | x)
  Calibrate threshold q_hat as the ceil((n+1)(1-alpha))/n quantile of the
  nonconformity scores on a labeled calibration set.
  At test time, the prediction set = { y : P(y|x) >= 1 - q_hat }.
  Guarantee: P(true label in set) >= 1 - alpha   (marginal coverage).

A singleton set => confident. A set of size >=2 => genuinely ambiguous, abstain.
Empty set => out-of-distribution input.
"""

from __future__ import annotations

import csv
import math
import logging
from typing import List, Tuple, Optional, Dict, Callable

import numpy as np

logger = logging.getLogger(__name__)


def _match_key(label: str, scores: Dict[str, float]) -> Optional[str]:
    """Match a calibration label to a score key, tolerant of case/whitespace."""
    if label in scores:
        return label
    low = label.strip().lower()
    for k in scores:
        if k.strip().lower() == low:
            return k
    return None


class ConformalLegalClassifier:
    def __init__(self, classifier, clean_fn: Callable[[str], str] = lambda x: x):
        self.clf = classifier
        self.clean = clean_fn
        self.qhat: Optional[float] = None
        self.alpha: float = 0.1
        self.n_calib: int = 0

    def calibrate(self, records: List[Tuple[str, str]], alpha: float = 0.1):
        """records = [(text, true_label), ...] from a held-out labeled set."""
        scores = []
        for text, label in records:
            try:
                pred = self.clf.predict(self.clean(text))
            except Exception:
                continue
            all_scores = pred.get("all_scores", {})
            key = _match_key(label, all_scores)
            if key is None:
                continue
            scores.append(1.0 - float(all_scores[key]))   # nonconformity

        n = len(scores)
        if n == 0:
            raise ValueError(
                "No usable calibration examples - calibration labels don't match "
                "the classifier's class names. Provide a CSV whose 'label' column "
                "uses the same category names the classifier outputs."
            )
        qlevel = min(1.0, math.ceil((n + 1) * (1 - alpha)) / n)
        self.qhat = float(np.quantile(scores, qlevel, method="higher"))
        self.alpha = alpha
        self.n_calib = n
        logger.info("Conformal calibrated: n=%d alpha=%.2f qhat=%.4f", n, alpha, self.qhat)
        return self

    def predict_set(self, text: str) -> dict:
        if self.qhat is None:
            raise RuntimeError("Call calibrate() before predict_set().")
        pred = self.clf.predict(self.clean(text))
        all_scores = {k: float(v) for k, v in pred.get("all_scores", {}).items()}
        cutoff = 1.0 - self.qhat
        pset = sorted([y for y, p in all_scores.items() if p >= cutoff],
                      key=lambda y: -all_scores[y])
        top = pred.get("label") or (max(all_scores, key=all_scores.get) if all_scores else None)
        size = len(pset)
        return {
            "label":              top,
            "confidence":         round(all_scores.get(top, 0.0) * 100, 1),
            "prediction_set":     pset,
            "set_size":           size,
            "abstain":            size != 1,        # not a confident singleton -> defer to human
            "status":             ("CONFIDENT" if size == 1
                                   else "AMBIGUOUS" if size > 1
                                   else "OUT-OF-DISTRIBUTION"),
            "coverage_guarantee": round((1 - self.alpha) * 100, 1),
            "alpha":              self.alpha,
            "n_calib":            self.n_calib,
            "all_scores":         {k: round(v * 100, 1) for k, v in
                                   sorted(all_scores.items(), key=lambda kv: -kv[1])},
        }


def load_calibration_csv(path: str) -> List[Tuple[str, str]]:
    """CSV with headers: text,label"""
    records = []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            t, l = row.get("text"), row.get("label")
            if t and l:
                records.append((t.strip(), l.strip()))
    return records
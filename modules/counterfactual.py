"""
modules/counterfactual.py
Counterfactual Clause Surgery — generate minimal, faithful redlines that lower
the risk score of high-risk contract clauses.

Generate-then-verify:
  1. Segment the contract into clauses (section-aware, handles inline numbering).
  2. Score each clause with the risk oracle (your score_contract).
  3. For risky clauses, ask Gemini for rewrites that neutralise THE EXACT phrases
     the scorer flagged (passed in via trigger_fn).
  4. Re-score each candidate; keep the minimal edit that drops below LOW_THRESHOLD.
  5. Return redlines + faithfulness metrics.

A rewrite only counts if the scorer's OWN risk score falls — that's the point.
"""

from __future__ import annotations

import os
import re
import json
import difflib
import logging
from dataclasses import dataclass, asdict
from typing import Callable, List, Optional

logger = logging.getLogger(__name__)

# --- Tunable thresholds ------------------------------------------------------
HIGH_THRESHOLD = 0.55      # CRITICAL + HIGH_RISK clauses get flagged
LOW_THRESHOLD  = 0.40      # a redline is "valid" only if it drops to/below this
N_CANDIDATES   = 4
GEMINI_MODEL   = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")


@dataclass
class Redline:
    clause_id:     int
    original:      str
    rewritten:     str
    original_risk: float
    new_risk:      float
    delta:         float
    valid:         bool
    proximity:     float
    sparsity:      float
    rationale:     str

    def as_dict(self):
        return asdict(self)


# --- Clause segmentation (section-aware) -------------------------------------
# Split BEFORE a numbered section marker even when it sits inline (because
# clean_text flattens newlines). Prefer ALL-CAPS headings; fall back gradually.
_SECTION_CAPS = re.compile(r"(?=(?<![\w.])\d{1,2}\.\s+[A-Z]{2,})")
_SECTION_ANY  = re.compile(r"(?=(?<![\w.])\d{1,2}\.\s+[A-Z])")

def segment_clauses(text: str) -> List[str]:
    text = text.strip()
    if not text:
        return []

    for rx in (_SECTION_CAPS, _SECTION_ANY):
        chunks = [c.strip() for c in rx.split(text) if len(c.strip()) > 30]
        if len(chunks) >= 2:
            return chunks

    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if len(p.strip()) > 30]
    if len(paras) >= 2:
        return paras

    sents = re.split(r"(?<=[.;])\s+", text)
    chunks, buf = [], []
    for s in sents:
        buf.append(s)
        if len(buf) == 3:
            chunks.append(" ".join(buf)); buf = []
    if buf:
        chunks.append(" ".join(buf))
    return [c for c in chunks if len(c) > 30]


# --- Metrics -----------------------------------------------------------------
def _proximity(a: str, b: str) -> float:
    return round(difflib.SequenceMatcher(None, a, b).ratio(), 4)

def _sparsity(a: str, b: str) -> float:
    ta, tb = a.split(), b.split()
    sm = difflib.SequenceMatcher(None, ta, tb)
    changed = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            changed += max(i2 - i1, j2 - j1)
    return round(changed / max(len(ta), 1), 4)


# --- Candidate generator (Gemini) --------------------------------------------
_PROMPT = """You are a contracts lawyer redlining a predatory clause to make it fairer \
and lower-risk for the party reviewing it, WITHOUT changing its legitimate commercial purpose.

An automated risk scorer flagged this clause because of these exact predatory phrases:
{triggers}

HARD RULES:
- None of the flagged phrases above may appear verbatim in your rewrite. Rephrase or remove each one.
- Replace unlimited/absolute language with explicit limits: liability and indemnity must be CAPPED \
(e.g. "up to the total fees paid under this Agreement") and limited to DIRECT losses, excluding \
indirect or consequential damages. Restrictive covenants must be reasonable in time and geography.
- Make the smallest change that removes the flagged risk; preserve the clause's legitimate purpose.
- Do not invent facts, parties, numbers, or governing law not implied by the clause.

Original clause:
\"\"\"{clause}\"\"\"

Return ONLY a JSON array of {n} alternatives, no prose, no markdown fences:
[{{"rewrite": "<edited clause>", "rationale": "<one line on why the flagged risk is gone>"}}]
"""

def _gemini_candidates(clause: str, n: int, triggers: List[str]) -> List[dict]:
    import google.generativeai as genai
    genai.configure(api_key=os.environ["GEMINI_API_KEY"])
    model = genai.GenerativeModel(GEMINI_MODEL)
    trig = ", ".join('"%s"' % t for t in triggers) if triggers else "(none specified - reduce overall risk)"
    resp = model.generate_content(_PROMPT.format(clause=clause, n=n, triggers=trig))
    raw = (resp.text or "").strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()
    try:
        data = json.loads(raw)
        return [d for d in data if isinstance(d, dict) and d.get("rewrite")]
    except Exception:
        logger.warning("Gemini returned unparseable candidates; skipping clause")
        return []


# --- Core: generate-then-verify ----------------------------------------------
def generate_counterfactual(
    clause: str,
    clause_id: int,
    score_fn: Callable[[str], float],
    trigger_fn: Optional[Callable[[str], List[str]]] = None,
) -> Optional[Redline]:
    orig_risk = score_fn(clause)
    if orig_risk < HIGH_THRESHOLD:
        return None

    triggers = trigger_fn(clause) if trigger_fn else []
    best: Optional[Redline] = None
    for c in _gemini_candidates(clause, N_CANDIDATES, triggers):
        rewrite  = c["rewrite"].strip()
        new_risk = score_fn(rewrite)
        rl = Redline(
            clause_id     = clause_id,
            original      = clause,
            rewritten     = rewrite,
            original_risk = round(orig_risk, 4),
            new_risk      = round(new_risk, 4),
            delta         = round(orig_risk - new_risk, 4),
            valid         = new_risk <= LOW_THRESHOLD,
            proximity     = _proximity(clause, rewrite),
            sparsity      = _sparsity(clause, rewrite),
            rationale     = c.get("rationale", ""),
        )
        key = (rl.valid, rl.delta, rl.proximity)
        if best is None or key > (best.valid, best.delta, best.proximity):
            best = rl
    return best


def suggest_redlines(
    text: str,
    score_fn: Callable[[str], float],
    trigger_fn: Optional[Callable[[str], List[str]]] = None,
) -> dict:
    clauses = segment_clauses(text)
    redlines: List[Redline] = []
    for i, clause in enumerate(clauses):
        rl = generate_counterfactual(clause, i, score_fn, trigger_fn)
        if rl is not None:
            redlines.append(rl)

    risky = len(redlines)
    valid = sum(r.valid for r in redlines)
    return {
        "n_clauses":       len(clauses),
        "n_risky_clauses": risky,
        "redlines":        [r.as_dict() for r in redlines],
        "metrics": {
            "validity_rate": round(valid / risky, 3) if risky else 0.0,
            "avg_delta":     round(sum(r.delta for r in redlines) / risky, 3) if risky else 0.0,
            "avg_proximity": round(sum(r.proximity for r in redlines) / risky, 3) if risky else 0.0,
            "avg_sparsity":  round(sum(r.sparsity for r in redlines) / risky, 3) if risky else 0.0,
        },
    }
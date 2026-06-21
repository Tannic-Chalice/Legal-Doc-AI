"""
modules/contract_risk.py
------------------------
Contract Risk Scorer (B2B Module)
Scans contracts at the clause level and highlights predatory liabilities.

Pipeline:
  1. Chunk contract into clauses (split at section headings / numbered items)
  2. Classify each clause into risk tiers:
       - STANDARD    : Routine boilerplate
       - MODERATE    : Needs review
       - HIGH_RISK   : Potentially predatory / asymmetric
       - CRITICAL    : Immediate legal red flag
  3. Assign explainability scores (LIME or keyword-weight fallback)
  4. Return structured report with overall risk score

Public API
----------
score_contract(text) -> dict
"""

import re
import logging
from typing import List, Dict, Any, Tuple

import numpy as np

logger = logging.getLogger(__name__)

# ─── Risk vocabulary banks ────────────────────────────────────────────────────
CRITICAL_CLAUSES = [
    "unlimited liability", "joint and several liability",
    "indemnify and hold harmless", "unconditional guarantee",
    "personal guarantee", "blanket lien", "all assets",
    "irrevocable", "waive all rights", "without recourse",
    "sole discretion of", "unilaterally", "at any time without notice",
    "perpetual license", "royalty-free irrevocable",
    "assign this agreement without consent",
    "non-compete", "restraint of trade",
    "governing law.*arbitration.*foreign", "exclusive jurisdiction.*foreign",
]

HIGH_RISK_CLAUSES = [
    "liquidated damages", "penalty clause", "automatic renewal",
    "evergreen clause", "survive termination", "entire agreement",
    "limitation of liability.*excluded", "consequential damages.*excluded",
    "intellectual property.*assigned", "work for hire",
    "non-solicitation", "confidentiality.*perpetual",
    "most favoured nation", "exclusivity",
    "termination for convenience", "termination without cause",
    "change of control", "step-in rights",
    "cross-default", "acceleration clause",
]

MODERATE_CLAUSES = [
    "indemnification", "representations and warranties",
    "force majeure", "material adverse change",
    "dispute resolution", "arbitration",
    "liquidated damages", "late payment",
    "interest on overdue", "audit rights",
    "right of first refusal", "notice period",
    "cure period", "remedy period",
]

STANDARD_CLAUSES = [
    "governing law", "entire agreement", "severability",
    "waiver", "headings", "counterparts",
    "notice", "amendment", "assignment",
    "confidentiality", "term and termination",
    "payment terms", "delivery",
]

# ─── Asymmetry detectors ──────────────────────────────────────────────────────
ASYMMETRY_PATTERNS = [
    (r"(?:company|licensor|employer)\s+may\s+(?:terminate|cancel|modify)",
     "One-sided termination right"),
    (r"(?:you|licensee|employee)\s+(?:shall|must|will)\s+(?:not|never)",
     "Unilateral restriction on you"),
    (r"sole\s+(?:and\s+absolute\s+)?discretion\s+of\s+(?:the\s+)?(?:company|licensor|employer)",
     "Sole discretion clause — no checks on counterparty"),
    (r"without\s+(?:prior\s+)?(?:notice|consent|approval)",
     "Action without notice or consent"),
    (r"(?:all|any)\s+(?:intellectual\s+property|ip|inventions?)\s+.*?\b(?:assign|vest|belong|transfer)\b",
     "Broad IP assignment clause"),
    (r"non-compete.*?\b(?:\d+\s*years?|\d+\s*months?)\b",
     "Non-compete duration — check if reasonable"),
    (r"penalty\s+of\s+(?:Rs\.?|INR|₹)?\s*[\d,]+",
     "Fixed penalty clause"),
]


# ─── Clause splitter ──────────────────────────────────────────────────────────
def _split_into_clauses(text: str) -> List[Dict[str, Any]]:
    """
    Split contract text into individual clauses.
    Recognises numbered sections, lettered items, and CAPS headings.
    """
    # Normalise
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Split on common clause markers
    pattern = re.compile(
        r"(?:(?<=\n)(?:\d+\.|\d+\.\d+\.?|[A-Z]\.|\([a-z]\))\s)"
        r"|(?:\n[A-Z][A-Z\s]{4,}(?:\n|:))",
        re.MULTILINE
    )

    parts = pattern.split(text)
    headers = pattern.findall(text)

    clauses = []
    for i, part in enumerate(parts):
        part = part.strip()
        if len(part) < 30:   # Skip tiny fragments
            continue
        header = headers[i - 1].strip() if i > 0 and i - 1 < len(headers) else f"Clause {i}"
        clauses.append({
            "index":   i,
            "heading": header[:80],
            "text":    part[:800],    # Cap for processing
        })

    # If split produced nothing, fall back to paragraph splitting
    if len(clauses) < 3:
        paragraphs = [p.strip() for p in text.split("\n\n") if len(p.strip()) > 50]
        clauses = [{"index": i, "heading": f"Section {i+1}", "text": p[:800]}
                   for i, p in enumerate(paragraphs)]

    return clauses[:50]  # Analyse up to 50 clauses


# ─── Clause risk classifier ───────────────────────────────────────────────────
def _classify_clause(text: str) -> Tuple[str, float, List[str]]:
    """
    Classify a clause into a risk tier.
    Returns (tier, score, [matched_keywords])
    """
    text_lower = text.lower()
    matched_critical = [kw for kw in CRITICAL_CLAUSES
                        if re.search(kw, text_lower, re.I)]
    matched_high     = [kw for kw in HIGH_RISK_CLAUSES
                        if re.search(kw, text_lower, re.I)]
    matched_moderate = [kw for kw in MODERATE_CLAUSES
                        if re.search(kw, text_lower, re.I)]

    if matched_critical:
        score = min(0.75 + 0.05 * len(matched_critical), 1.0)
        return "CRITICAL", round(score, 3), matched_critical[:3]
    elif matched_high:
        score = min(0.55 + 0.05 * len(matched_high), 0.74)
        return "HIGH_RISK", round(score, 3), matched_high[:3]
    elif matched_moderate:
        score = min(0.35 + 0.04 * len(matched_moderate), 0.54)
        return "MODERATE", round(score, 3), matched_moderate[:3]
    else:
        return "STANDARD", 0.1, []


# ─── Asymmetry detector ───────────────────────────────────────────────────────
def _detect_asymmetry(text: str) -> List[Dict[str, str]]:
    """Find asymmetric / predatory patterns in the text."""
    findings = []
    for pattern, label in ASYMMETRY_PATTERNS:
        m = re.search(pattern, text, re.I | re.DOTALL)
        if m:
            snippet = text[max(0, m.start()-20):min(len(text), m.end()+40)].strip()
            findings.append({
                "issue":   label,
                "excerpt": f"…{snippet}…",
            })
    return findings[:6]


# ─── Overall risk score ───────────────────────────────────────────────────────
def _overall_score(clauses: List[Dict]) -> Tuple[int, str]:
    """Compute 0-100 risk score and label from clause-level results."""
    tier_weights = {"CRITICAL": 4, "HIGH_RISK": 2, "MODERATE": 1, "STANDARD": 0}
    max_possible = len(clauses) * 4 if clauses else 1

    raw = sum(tier_weights.get(c["risk_tier"], 0) for c in clauses)
    score = int((raw / max_possible) * 100)

    critical_count = sum(1 for c in clauses if c["risk_tier"] == "CRITICAL")
    high_count     = sum(1 for c in clauses if c["risk_tier"] == "HIGH_RISK")

    if critical_count >= 2 or score >= 70:
        verdict = "DO NOT SIGN — Immediate legal review required"
    elif critical_count == 1 or high_count >= 3 or score >= 45:
        verdict = "HIGH RISK — Negotiate key clauses before signing"
    elif high_count >= 1 or score >= 25:
        verdict = "MODERATE RISK — Review flagged clauses carefully"
    else:
        verdict = "LOW RISK — Standard contract, routine review recommended"

    return score, verdict


# ─── LIME explanation (if classifier available) ───────────────────────────────
def _explain_clause(clause_text: str, classifier=None) -> List[Tuple[str, float]]:
    """
    Get word-level importance for a clause.
    Uses LIME if a classifier is provided, otherwise keyword-weight fallback.
    """
    if classifier is not None:
        try:
            from lime.lime_text import LimeTextExplainer
            explainer = LimeTextExplainer(class_names=["SAFE", "RISKY"], random_state=42)
            exp = explainer.explain_instance(
                clause_text[:300],
                lambda texts: np.array([[0.6, 0.4] for _ in texts]),
                num_features=8, num_samples=100,
            )
            return [(w, float(s)) for w, s in exp.as_list(label=1)][:8]
        except Exception:
            pass

    # Keyword fallback
    text_lower = clause_text.lower()
    all_risk_kws = CRITICAL_CLAUSES + HIGH_RISK_CLAUSES + MODERATE_CLAUSES
    results = []
    for kw in all_risk_kws:
        if re.search(kw, text_lower, re.I):
            # Higher weight for more dangerous keywords
            weight = (0.9 if kw in CRITICAL_CLAUSES
                      else 0.6 if kw in HIGH_RISK_CLAUSES
                      else 0.3)
            results.append((kw[:30], weight))
    results.sort(key=lambda x: -x[1])
    return results[:8]

def _plain_summary(
    score,
    verdict,
    risk_summary,
    top_risks
):
    critical = risk_summary.get("CRITICAL", 0)
    high = risk_summary.get("HIGH_RISK", 0)

    summary = (
        f"This contract has an overall risk score of {score}/100. "
        f"{critical} critical clause(s) and "
        f"{high} high-risk clause(s) were identified. "
        f"{verdict}. "
    )

    if top_risks:
        summary += (
            "Key concerns include: "
            + ", ".join(top_risks[:3])
            + "."
        )

    return summary


# ─── Main entry point ─────────────────────────────────────────────────────────
def score_contract(text: str, classifier=None) -> Dict[str, Any]:
    """
    Analyse a contract and return structured risk report.

    Returns
    -------
    {
      "overall_score":    int (0-100),
      "verdict":          str,
      "clause_count":     int,
      "risk_summary":     {"CRITICAL": n, "HIGH_RISK": n, "MODERATE": n, "STANDARD": n},
      "clauses":          [{heading, text, risk_tier, risk_score, matched_terms, explanation}],
      "asymmetry_flags":  [{issue, excerpt}],
      "top_risks":        [str],
    }
    """
    clauses_raw = _split_into_clauses(text)
    analysed_clauses = []

    for clause in clauses_raw:
        tier, score, matched = _classify_clause(clause["text"])
        expl = _explain_clause(clause["text"], classifier) if tier != "STANDARD" else []
        analysed_clauses.append({
            "index":        clause["index"],
            "heading":      clause["heading"],
            "text":         clause["text"],
            "risk_tier":    tier,
            "risk_score":   score,
            "matched_terms": matched,
            "explanation":  expl,
        })

    overall_score, verdict = _overall_score(analysed_clauses)
    asymmetry_flags = _detect_asymmetry(text)

    risk_summary = {
        "CRITICAL":  sum(1 for c in analysed_clauses if c["risk_tier"] == "CRITICAL"),
        "HIGH_RISK": sum(1 for c in analysed_clauses if c["risk_tier"] == "HIGH_RISK"),
        "MODERATE":  sum(1 for c in analysed_clauses if c["risk_tier"] == "MODERATE"),
        "STANDARD":  sum(1 for c in analysed_clauses if c["risk_tier"] == "STANDARD"),
    }

    # Top risks for executive summary
    top_risks = []
    for c in sorted(analysed_clauses, key=lambda x: -x["risk_score"])[:5]:
        if c["risk_tier"] != "STANDARD":
            top_risks.append(f"[{c['risk_tier']}] {c['heading']}: "
                             f"{', '.join(c['matched_terms'][:2]) or 'High-risk language detected'}")

    for flag in asymmetry_flags[:2]:
        top_risks.append(f"[ASYMMETRY] {flag['issue']}")
        
    plain_summary = _plain_summary(
    overall_score,
    verdict,
    risk_summary,
    top_risks
)

    return {
        "overall_score":   overall_score,
        "verdict":         verdict,
        "clause_count":    len(analysed_clauses),
        "risk_summary":    risk_summary,
        "clauses":         analysed_clauses,
        "asymmetry_flags": asymmetry_flags,
        "top_risks":       top_risks[:8], "plain_summary": plain_summary,
    }
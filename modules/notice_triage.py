"""
modules/notice_triage.py
------------------------
Notice Triage (B2C Module)
Translates dense legal summons → actionable intelligence.

Extracts:
  - THE DEMAND  : What is being asked/claimed
  - THE DEADLINE: Response date / hearing date
  - SEVERITY    : 1–10 score with colour tier
  - PLAIN ENGLISH SUMMARY
  - ACTION ITEMS: Step-by-step what to do next

Uses spaCy NER + regex heuristics + keyword scoring.
Falls back to pattern-matching when spaCy model unavailable.
"""

import re
import logging
from datetime import datetime, date
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ─── Severity keyword banks ───────────────────────────────────────────────────
CRITICAL_KEYWORDS = [
    "arrest", "warrant", "imprisonment", "contempt of court",
    "non-bailable", "cognizable", "seize", "attachment", "freezing",
    "eviction", "dispossession", "criminal complaint", "chargesheet",
    "suo motu", "show cause", "prima facie",
]

HIGH_KEYWORDS = [
    "injunction", "restraining order", "default judgment", "writ",
    "recovery", "damages", "penalty", "forfeiture", "suspension",
    "termination", "arbitration", "notice of demand", "statutory notice",
    "section 138", "dishonour of cheque",
]

MEDIUM_KEYWORDS = [
    "summons", "notice", "reply required", "objection",
    "dispute", "breach", "non-compliance", "failure to pay",
    "outstanding dues", "overdue", "legal action",
]

LOW_KEYWORDS = [
    "reminder", "request", "clarification", "information sought",
    "advisory", "update required",
]

# ─── Date patterns (Indian legal format) ─────────────────────────────────────
DATE_PATTERNS = [
    # DD/MM/YYYY or DD-MM-YYYY
    r"\b(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})\b",
    # "15th March 2024" / "15 March, 2024"
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(January|February|March|April|May|June|"
    r"July|August|September|October|November|December),?\s+(\d{4})\b",
    # "March 15, 2024"
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b",
    # "within X days"
    r"\bwithin\s+(\d+)\s+(?:working\s+)?days?\b",
    # "on or before DD/MM/YYYY"
    r"\bon\s+or\s+before\s+(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})\b",
]

MONTH_MAP = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
}

# ─── Demand patterns ──────────────────────────────────────────────────────────
DEMAND_PATTERNS = [
    r"(?:demands?|claims?|seeks?|pray(?:s|ing)?(?:\s+for)?)\s+(.{10,150}?)(?:\.|,|\n)",
    r"(?:payment of|pay|recover)\s+(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d+)?)",
    r"(?:directed|ordered|commanded)\s+(?:to\s+)?(.{10,120}?)(?:\.|,|\n)",
    r"(?:required|requested)\s+to\s+(.{10,120}?)(?:\.|,|\n)",
    r"(?:comply with|take action on)\s+(.{10,120}?)(?:\.|,|\n)",
]

# ─── Action item templates by severity ───────────────────────────────────────
ACTION_TEMPLATES = {
    "CRITICAL": [
        "🔴 Contact a lawyer IMMEDIATELY — within 24 hours",
        "🔴 Do NOT ignore this notice; failure to respond may result in arrest/seizure",
        "🔴 Gather all relevant documents (contracts, receipts, correspondence)",
        "🔴 Do not dispose of any assets mentioned in this notice",
        "🔴 Inform your family/trusted person about this notice",
    ],
    "HIGH": [
        "🟠 Consult a lawyer within 3 days",
        "🟠 Draft a written reply before the deadline stated",
        "🟠 Collect evidence to counter the claims made",
        "🟠 Do not make any payments without legal advice",
        "🟠 Keep a copy of all communications",
    ],
    "MEDIUM": [
        "🟡 Consult a lawyer within one week",
        "🟡 Send a written acknowledgement of receipt",
        "🟡 Review the specific demands and assess validity",
        "🟡 Negotiate or respond formally before the deadline",
    ],
    "LOW": [
        "🟢 Read the notice carefully and note any deadlines",
        "🟢 Respond in writing within the given time",
        "🟢 Keep a paper trail of all communications",
    ],
}


# ─── Main analysis function ───────────────────────────────────────────────────
def analyse_notice(text: str) -> Dict[str, Any]:
    """
    Analyse a legal notice/summons and return actionable intelligence.

    Returns
    -------
    {
      "severity_score": int (1–10),
      "severity_tier":  str ("LOW" | "MEDIUM" | "HIGH" | "CRITICAL"),
      "severity_color": str (hex),
      "demand":         str,
      "deadline":       str | None,
      "days_remaining": int | None,
      "plain_summary":  str,
      "action_items":   [str, ...],
      "entities":       {"persons": [...], "orgs": [...], "amounts": [...]},
      "red_flags":      [str, ...],
    }
    """
    text_lower = text.lower()

    severity_score, severity_tier = _compute_severity(text_lower)
    severity_color = _tier_to_color(severity_tier)
    demand = _extract_demand(text, text_lower)
    deadline, days_remaining = _extract_deadline(text, text_lower)
    plain_summary = _plain_summary(text, severity_tier, demand, deadline)
    action_items = _build_action_items(severity_tier, deadline, days_remaining)
    entities = _extract_entities(text)
    red_flags = _find_red_flags(text_lower)

    return {
        "severity_score":  severity_score,
        "severity_tier":   severity_tier,
        "severity_color":  severity_color,
        "demand":          demand,
        "deadline":        deadline,
        "days_remaining":  days_remaining,
        "plain_summary":   plain_summary,
        "action_items":    action_items,
        "entities":        entities,
        "red_flags":       red_flags,
    }


# ─── Severity computation ─────────────────────────────────────────────────────
def _compute_severity(text_lower: str) -> Tuple[int, str]:
    score = 1
    for kw in CRITICAL_KEYWORDS:
        if kw in text_lower:
            score += 3
    for kw in HIGH_KEYWORDS:
        if kw in text_lower:
            score += 2
    for kw in MEDIUM_KEYWORDS:
        if kw in text_lower:
            score += 1
    score = min(score, 10)

    if score >= 8:
        tier = "CRITICAL"
    elif score >= 6:
        tier = "HIGH"
    elif score >= 3:
        tier = "MEDIUM"
    else:
        tier = "LOW"

    return score, tier


def _tier_to_color(tier: str) -> str:
    return {
        "CRITICAL": "#ff3b3b",
        "HIGH":     "#ff8c00",
        "MEDIUM":   "#f0c040",
        "LOW":      "#44d4a0",
    }.get(tier, "#6699ff")


# ─── Demand extraction ────────────────────────────────────────────────────────
def _extract_demand(text: str, text_lower: str) -> str:
    # Check for monetary demand first
    money_match = re.search(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d+)?(?:\s*(?:lakhs?|crores?|thousands?))?)", text, re.I)
    if money_match:
        amount = money_match.group(0)
        ctx_start = max(0, money_match.start() - 40)
        ctx_end   = min(len(text), money_match.end() + 60)
        context   = text[ctx_start:ctx_end].strip()
        return f"Payment demanded: {amount} — Context: \"{context}\""

    # Try demand patterns
    for pattern in DEMAND_PATTERNS:
        m = re.search(pattern, text, re.I)
        if m:
            return m.group(1).strip()[:200]

    # Fallback: first sentence containing legal verbs
    sentences = re.split(r"[.!?]", text)
    for sent in sentences:
        if any(v in sent.lower() for v in ["demand", "claim", "require", "order", "direct", "command"]):
            return sent.strip()[:200]

    return "Unable to extract specific demand — please consult a lawyer for full context."


# ─── Deadline extraction ──────────────────────────────────────────────────────
def _extract_deadline(text: str, text_lower: str) -> Tuple[Optional[str], Optional[int]]:
    # "within X days"
    m = re.search(r"\bwithin\s+(\d+)\s+(?:working\s+)?days?\b", text_lower)
    if m:
        days = int(m.group(1))
        return f"Within {days} days of receipt", days

    # "on or before DATE"
    m = re.search(r"\bon\s+or\s+before\s+(.{5,30}?)(?:\.|,|\n|$)", text, re.I)
    if m:
        date_str = m.group(1).strip()
        return f"On or before {date_str}", None

    # Look for "hearing on DATE", "appearance on DATE", etc.
    m = re.search(
        r"\b(?:hearing|appearance|return|compliance|reply)\s+(?:is\s+fixed\s+)?(?:on|for)\s+"
        r"(.{5,40}?)(?:\.|,|\n|$)",
        text, re.I,
    )
    if m:
        return m.group(1).strip(), None

    # Scan for any date-like string after deadline keywords
    for keyword in ["deadline", "by", "before", "latest by", "not later than"]:
        pos = text_lower.find(keyword)
        if pos != -1:
            snippet = text[pos:pos+60]
            for pat in DATE_PATTERNS[:2]:
                dm = re.search(pat, snippet)
                if dm:
                    return dm.group(0), None

    return None, None


# ─── Plain summary builder ────────────────────────────────────────────────────
def _plain_summary(text: str, tier: str, demand: str, deadline: Optional[str]) -> str:
    lines = []

    tier_plain = {
        "CRITICAL": "This is a CRITICAL legal notice that requires immediate action.",
        "HIGH":     "This is a serious legal notice. You must respond promptly.",
        "MEDIUM":   "This is a formal legal notice. You are required to respond.",
        "LOW":      "This is a routine legal communication requiring your attention.",
    }
    lines.append(tier_plain.get(tier, "This is a legal notice."))

    if demand:
        lines.append(f"\n📋 What they want: {demand[:250]}")

    if deadline:
        lines.append(f"\n⏰ You must respond by: {deadline}")
    else:
        lines.append("\n⏰ No explicit deadline found — respond within 15 days to be safe.")

    # Detect document type
    if any(w in text.lower() for w in ["cheque", "dishonour", "138"]):
        lines.append("\n💡 This appears to be a Cheque Bounce Notice under Section 138 NI Act.")
    elif any(w in text.lower() for w in ["eviction", "vacate", "possession"]):
        lines.append("\n💡 This appears to be an Eviction Notice.")
    elif any(w in text.lower() for w in ["income tax", "gst", "tax demand"]):
        lines.append("\n💡 This appears to be a Tax Demand Notice.")
    elif any(w in text.lower() for w in ["employment", "termination", "dismissal"]):
        lines.append("\n💡 This appears to be related to an Employment Dispute.")

    return " ".join(lines)


# ─── Action items ─────────────────────────────────────────────────────────────
def _build_action_items(tier: str, deadline: Optional[str], days_remaining: Optional[int]) -> List[str]:
    items = list(ACTION_TEMPLATES.get(tier, ACTION_TEMPLATES["MEDIUM"]))
    if days_remaining and days_remaining <= 7:
        items.insert(0, f"⚡ URGENT: Only {days_remaining} days remaining to respond!")
    return items


# ─── Entity extraction ────────────────────────────────────────────────────────
def _extract_entities(text: str) -> Dict[str, List[str]]:
    entities: Dict[str, List[str]] = {"persons": [], "orgs": [], "amounts": [], "sections": []}

    # Monetary amounts
    for m in re.finditer(r"(?:Rs\.?|INR|₹)\s*[\d,]+(?:\.\d+)?(?:\s*(?:lakhs?|crores?|thousands?))?", text, re.I):
        entities["amounts"].append(m.group(0))

    # Legal sections
    for m in re.finditer(r"\bSection\s+\d+(?:\(\w+\))*(?:\s+of\s+the\s+[\w\s]+Act)?", text, re.I):
        entities["sections"].append(m.group(0))

    # Try spaCy if available
    try:
        import spacy
        nlp = spacy.load("en_core_web_sm")
        doc = nlp(text[:1000])
        for ent in doc.ents:
            if ent.label_ == "PERSON":
                entities["persons"].append(ent.text)
            elif ent.label_ in ("ORG", "GPE"):
                entities["orgs"].append(ent.text)
    except Exception:
        # Fallback: look for "Mr/Ms/Shri/Smt" prefixed names
        for m in re.finditer(r"\b(?:Mr\.?|Ms\.?|Mrs\.?|Shri|Smt\.?|Dr\.?)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)", text):
            entities["persons"].append(m.group(0))

    # Deduplicate
    for k in entities:
        entities[k] = list(dict.fromkeys(entities[k]))[:5]

    return entities


# ─── Red flag finder ──────────────────────────────────────────────────────────
def _find_red_flags(text_lower: str) -> List[str]:
    flags = []
    flag_map = {
        "arrest": "⚠️ Arrest may be ordered if ignored",
        "attachment": "⚠️ Property attachment is threatened",
        "contempt": "⚠️ Contempt of court proceedings possible",
        "section 138": "⚠️ Criminal liability under Cheque Bounce law",
        "non-bailable": "⚠️ Non-bailable warrant risk",
        "forfeiture": "⚠️ Asset forfeiture threatened",
        "ex parte": "⚠️ Case may proceed without your participation",
        "default": "⚠️ Default judgment possible if no response",
        "winding up": "⚠️ Company winding-up proceedings threatened",
        "injunction": "⚠️ Court injunction may restrict your activities",
    }
    for kw, flag in flag_map.items():
        if kw in text_lower:
            flags.append(flag)
    return flags[:5]
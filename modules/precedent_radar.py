"""
modules/precedent_radar.py
--------------------------
Precedent Radar (Litigation Module)
Embeds legal arguments and cross-references them via FAISS vector search
against a curated precedent database to flag weak/overruled arguments.

Pipeline:
  1. Extract key arguments from the submitted document
  2. Encode them with sentence-transformers (or TF-IDF fallback)
  3. Search FAISS index for nearest precedents
  4. Return matches with relevance score + overruled/upheld status

Public API
----------
search_precedents(text, top_k=5) -> dict
build_index(precedents)          -> None   # call once to build FAISS index
"""

import os
import re
import json
import logging
import hashlib
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional

import numpy as np

logger = logging.getLogger(__name__)

# ─── Curated precedent database ──────────────────────────────────────────────
# A compact seed DB. In production this would be thousands of cases.
PRECEDENT_DB: List[Dict[str, Any]] = [
    # Constitutional
    {
        "id": "P001", "citation": "Kesavananda Bharati v. State of Kerala (1973) 4 SCC 225",
        "court": "Supreme Court of India", "year": 1973,
        "status": "UPHELD",
        "ratio": "Parliament cannot amend the Constitution so as to destroy its basic structure. "
                 "Fundamental rights form part of the basic structure.",
        "tags": ["constitutional amendment", "basic structure doctrine", "parliament power",
                 "fundamental rights", "judicial review"],
    },
    {
        "id": "P002", "citation": "Maneka Gandhi v. Union of India (1978) 1 SCC 248",
        "court": "Supreme Court of India", "year": 1978,
        "status": "UPHELD",
        "ratio": "The right to life under Article 21 includes the right to live with human dignity. "
                 "Procedure must be fair, just and reasonable.",
        "tags": ["article 21", "right to life", "due process", "natural justice",
                 "personal liberty", "passport"],
    },
    {
        "id": "P003", "citation": "A.K. Gopalan v. State of Madras AIR 1950 SC 27",
        "court": "Supreme Court of India", "year": 1950,
        "status": "OVERRULED",
        "overruled_by": "Maneka Gandhi v. Union of India (1978)",
        "ratio": "[OVERRULED] Held that Articles 19, 21, 22 operate independently. "
                 "Subsequently overruled — fundamental rights are interrelated.",
        "tags": ["article 21", "article 19", "preventive detention", "personal liberty"],
    },
    {
        "id": "P004", "citation": "K.S. Puttaswamy v. Union of India (2017) 10 SCC 1",
        "court": "Supreme Court of India", "year": 2017,
        "status": "UPHELD",
        "ratio": "Right to privacy is a fundamental right under Article 21. "
                 "Any invasion must satisfy the triple test: legality, necessity, proportionality.",
        "tags": ["privacy", "aadhaar", "article 21", "data protection",
                 "surveillance", "proportionality test"],
    },
    # Criminal
    {
        "id": "P005", "citation": "Arnesh Kumar v. State of Bihar (2014) 8 SCC 273",
        "court": "Supreme Court of India", "year": 2014,
        "status": "UPHELD",
        "ratio": "Police should not arrest accused routinely in Section 498A cases. "
                 "Magistrates must apply mind before authorising detention.",
        "tags": ["arrest", "section 498a", "cruelty", "anticipatory bail",
                 "domestic violence", "ipc 498a"],
    },
    {
        "id": "P006", "citation": "Satendra Kumar Antil v. CBI (2022) 10 SCC 51",
        "court": "Supreme Court of India", "year": 2022,
        "status": "UPHELD",
        "ratio": "Bail is the rule, jail is the exception. Courts must consider "
                 "personal liberty seriously when deciding bail.",
        "tags": ["bail", "personal liberty", "custody", "undertrials",
                 "default bail", "article 21"],
    },
    {
        "id": "P007", "citation": "Lalita Kumari v. Government of Uttar Pradesh (2014) 2 SCC 1",
        "court": "Supreme Court of India", "year": 2014,
        "status": "UPHELD",
        "ratio": "Registration of FIR is mandatory if the information discloses a "
                 "cognizable offence. Police cannot conduct preliminary inquiry before FIR.",
        "tags": ["fir", "cognizable offence", "police", "crpc section 154",
                 "mandatory registration"],
    },
    # Civil / Contract
    {
        "id": "P008", "citation": "Satyabrata Ghose v. Mugneeram Bangur & Co AIR 1954 SC 44",
        "court": "Supreme Court of India", "year": 1954,
        "status": "UPHELD",
        "ratio": "The doctrine of frustration applies where performance becomes radically "
                 "different from what was undertaken. Section 56 ICA is exhaustive.",
        "tags": ["frustration of contract", "force majeure", "section 56",
                 "impossibility", "discharge of contract"],
    },
    {
        "id": "P009", "citation": "Fateh Chand v. Balkishan Das AIR 1963 SC 1405",
        "court": "Supreme Court of India", "year": 1963,
        "status": "UPHELD",
        "ratio": "Section 74 of the Indian Contract Act provides for reasonable "
                 "compensation, not a penalty. Courts will assess actual damage.",
        "tags": ["liquidated damages", "penalty", "section 74", "breach of contract",
                 "compensation", "earnest money"],
    },
    {
        "id": "P010", "citation": "Shayara Bano v. Union of India (2017) 9 SCC 1",
        "court": "Supreme Court of India", "year": 2017,
        "status": "UPHELD",
        "ratio": "Triple talaq (talaq-e-biddat) is unconstitutional being manifestly arbitrary "
                 "and violative of Article 14.",
        "tags": ["triple talaq", "muslim personal law", "article 14", "marriage",
                 "divorce", "gender equality"],
    },
    # Corporate
    {
        "id": "P011", "citation": "Tata Consultancy Services v. Cyrus Mistry (2021) 9 SCC 1",
        "court": "Supreme Court of India", "year": 2021,
        "status": "UPHELD",
        "ratio": "Board has power to remove Managing Director. Oppression requires a course of "
                 "conduct which departs from standards of fair dealing.",
        "tags": ["board of directors", "oppression", "mismanagement", "companies act",
                 "nclt", "corporate governance", "removal of director"],
    },
    {
        "id": "P012", "citation": "Swiss Ribbons Pvt. Ltd. v. Union of India (2019) 4 SCC 17",
        "court": "Supreme Court of India", "year": 2019,
        "status": "UPHELD",
        "ratio": "The IBC is a beneficial legislation. The object is resolution, not "
                 "recovery. Financial creditors and operational creditors can be classified differently.",
        "tags": ["ibc", "insolvency", "nclt", "resolution", "financial creditor",
                 "operational creditor", "corporate insolvency"],
    },
]

# ─── Index paths ──────────────────────────────────────────────────────────────
INDEX_DIR   = Path("model/precedent_index")
INDEX_PATH  = INDEX_DIR / "faiss.index"
META_PATH   = INDEX_DIR / "meta.json"
EMBED_DIM   = 384   # sentence-transformers all-MiniLM-L6-v2

# ─── Singleton encoder ────────────────────────────────────────────────────────
_encoder = None

def _get_encoder():
    global _encoder
    if _encoder is not None:
        return _encoder
    try:
        from sentence_transformers import SentenceTransformer
        _encoder = SentenceTransformer("all-MiniLM-L6-v2")
        logger.info("Loaded sentence-transformers encoder")
    except Exception as e:
        logger.warning(f"sentence-transformers unavailable ({e}), using TF-IDF fallback")
        _encoder = None
    return _encoder


# ─── Encoding functions ───────────────────────────────────────────────────────
def _encode_texts(texts: List[str]) -> np.ndarray:
    """Encode texts to dense vectors (sentence-transformers or TF-IDF)."""
    enc = _get_encoder()
    if enc is not None:
        return enc.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    # TF-IDF fallback → fixed dim via SVD
    return _tfidf_encode(texts)


def _tfidf_encode(texts: List[str]) -> np.ndarray:
    """TF-IDF + TruncatedSVD to get dense vectors."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.decomposition import TruncatedSVD
    from sklearn.preprocessing import normalize

    all_texts = [p["ratio"] + " " + " ".join(p["tags"]) for p in PRECEDENT_DB] + texts
    vectorizer = TfidfVectorizer(max_features=5000, ngram_range=(1, 2), stop_words="english")
    tfidf = vectorizer.fit_transform(all_texts)

    n_components = min(EMBED_DIM, tfidf.shape[1] - 1, tfidf.shape[0] - 1)
    svd = TruncatedSVD(n_components=n_components, random_state=42)
    dense = svd.fit_transform(tfidf)

    # Pad to EMBED_DIM if needed
    if dense.shape[1] < EMBED_DIM:
        pad = np.zeros((dense.shape[0], EMBED_DIM - dense.shape[1]))
        dense = np.hstack([dense, pad])

    dense = normalize(dense, norm="l2")
    return dense[-len(texts):]   # return only query embeddings


# ─── Index builder ────────────────────────────────────────────────────────────
def build_index(precedents: Optional[List[Dict]] = None) -> None:
    """
    Build (or rebuild) the FAISS index from `precedents`.
    Defaults to the built-in PRECEDENT_DB.
    """
    import faiss

    if precedents is None:
        precedents = PRECEDENT_DB

    texts = [p["ratio"] + " " + " ".join(p["tags"]) for p in precedents]
    embeddings = _encode_texts(texts).astype("float32")

    dim   = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)    # Inner-product (cosine on normalised vectors)
    index.add(embeddings)

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(INDEX_PATH))
    META_PATH.write_text(json.dumps(
        [{"id": p["id"], "citation": p["citation"], "ratio": p["ratio"],
          "status": p["status"], "overruled_by": p.get("overruled_by", ""),
          "court": p["court"], "year": p["year"], "tags": p["tags"]}
         for p in precedents],
        indent=2,
    ))
    logger.info(f"FAISS index built: {len(precedents)} precedents, dim={dim}")


# ─── Index loader ─────────────────────────────────────────────────────────────
_index_cache = None
_meta_cache  = None

def _load_index():
    global _index_cache, _meta_cache
    if _index_cache is not None:
        return _index_cache, _meta_cache

    if not INDEX_PATH.exists():
        logger.info("Building FAISS index on first run…")
        build_index()

    import faiss
    _index_cache = faiss.read_index(str(INDEX_PATH))
    _meta_cache  = json.loads(META_PATH.read_text())
    return _index_cache, _meta_cache


# ─── Argument extractor ───────────────────────────────────────────────────────
def _extract_arguments(text: str) -> List[str]:
    """
    Break document into logical argument segments.
    Returns list of text chunks, each representing one argument / contention.
    """
    # Try to find enumerated arguments ("1.", "(a)", "First,", etc.)
    segments = re.split(
        r"(?:(?<=\n)(?:\d+\.|[a-z]\)|\([a-z]\)|First,|Second,|Third,|Fourthly,|Fifthly,))",
        text,
        flags=re.IGNORECASE,
    )

    args = [s.strip() for s in segments if len(s.strip()) > 60]
    if len(args) < 2:
        # Fall back to sentence groups
        sentences = [s.strip() for s in re.split(r"[.!?]", text) if len(s.strip()) > 40]
        # Group into chunks of 2-3 sentences
        args = [" ".join(sentences[i:i+3]) for i in range(0, len(sentences), 3)]

    return args[:20]   # Limit to 20 arguments


# ─── Similarity search ────────────────────────────────────────────────────────
def _search(query_vectors: np.ndarray, top_k: int) -> Tuple[np.ndarray, np.ndarray]:
    idx, meta = _load_index()
    k = min(top_k, idx.ntotal)
    scores, indices = idx.search(query_vectors.astype("float32"), k)
    return scores, indices

def _plain_summary(
    strength,
    precedents,
    overruled_flags
):
    upheld = sum(
        1 for p in precedents
        if p["status"] == "UPHELD"
    )

    overruled = len(overruled_flags)

    return (
        f"{len(precedents)} relevant precedents were identified. "
        f"{upheld} remain valid and "
        f"{overruled} have been overruled. "
        f"The document received a precedent strength score of "
        f"{strength}%. "
        f"{'Review overruled authorities before relying on them.'
           if overruled
           else 'The cited authorities generally support the arguments presented.'}"
    )
    
    
# ─── Main entry point ─────────────────────────────────────────────────────────
def search_precedents(text: str, top_k: int = 5) -> Dict[str, Any]:
    """
    Search for precedents relevant to the arguments in `text`.

    Returns
    -------
    {
      "argument_count": int,
      "precedents":     [{citation, ratio, relevance, status, warning, tags}],
      "overruled_flags": [{argument_snippet, overruled_case, replaced_by}],
      "strength_score": int (0–100, higher = stronger argument support),
      "summary":        str,
    }
    """
    arguments = _extract_arguments(text)
    if not arguments:
        return {
            "argument_count": 0, "precedents": [],
            "overruled_flags": [], "strength_score": 0,
            "summary": "No arguments could be extracted from the document.",
        }

    # Encode all arguments together
    query_vecs = _encode_texts(arguments)
    all_scores, all_indices = _search(query_vecs, top_k=top_k)

    idx, meta = _load_index()

    # Aggregate — for each precedent, keep the best match score
    seen: Dict[int, Dict] = {}
    for arg_i, (scores_row, idxs_row) in enumerate(zip(all_scores, all_indices)):
        for score, prec_idx in zip(scores_row, idxs_row):
            if prec_idx < 0:
                continue
            prec = meta[prec_idx]
            pid  = prec_idx
            relevance = float(np.clip(score, 0, 1))
            if pid not in seen or seen[pid]["relevance"] < relevance:
                seen[pid] = {
                    "citation":       prec["citation"],
                    "court":          prec["court"],
                    "year":           prec["year"],
                    "ratio":          prec["ratio"],
                    "status":         prec["status"],
                    "overruled_by":   prec.get("overruled_by", ""),
                    "tags":           prec["tags"],
                    "relevance":      round(relevance * 100, 1),
                    "matched_arg":    arguments[arg_i][:120],
                    "warning":        _precedent_warning(prec),
                }

    precedents = sorted(seen.values(), key=lambda x: -x["relevance"])[:top_k]

    # Overruled flags
    overruled_flags = [
        {
            "argument_snippet": p["matched_arg"],
            "overruled_case":   p["citation"],
            "replaced_by":      p["overruled_by"],
        }
        for p in precedents if p["status"] == "OVERRULED"
    ]

    # Strength score — proportion of supporting (non-overruled) precedents
    supported = [p for p in precedents if p["status"] == "UPHELD"]
    strength  = int((len(supported) / max(len(precedents), 1)) * 100) if precedents else 0

    # Summary
    if overruled_flags:
        summary = (f"⚠️ {len(overruled_flags)} argument(s) rely on overruled precedents. "
                   f"Immediate review required.")
    elif strength >= 80:
        summary = "✅ Arguments are backed by strong, upheld Supreme Court precedents."
    elif strength >= 50:
        summary = "🟡 Moderate precedent support. Some arguments need reinforcement."
    else:
        summary = "🔴 Weak precedent base. Consider finding stronger case law."

    plain_summary = _plain_summary(
    strength,
    precedents,
    overruled_flags
)
    
    return {
        "argument_count":  len(arguments),
        "precedents":      precedents,
        "overruled_flags": overruled_flags,
        "strength_score":  strength,
        "summary":         summary, "plain_summary": plain_summary,
    }


def _precedent_warning(prec: Dict) -> str:
    if prec["status"] == "OVERRULED":
        return f"⚠️ OVERRULED by {prec.get('overruled_by', 'subsequent judgment')} — do not cite"
    if prec["year"] < 1990:
        return "📅 Older precedent — verify it has not been modified by later rulings"
    return "✅ Valid precedent"
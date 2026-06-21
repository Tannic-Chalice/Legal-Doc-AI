"""
model/train.py
--------------
Fine-tune BERT for legal document classification.

Usage
-----
    python model/train.py --epochs 3 --batch_size 16 --lr 2e-5

Dataset
-------
Attempts to load ILDC (Indian Legal Documents Corpus) from HuggingFace.
Falls back to constructing a synthetic labelled dataset from KEYWORD_RULES
if the dataset is unavailable (offline / rate-limited).

The trained model is saved to  model/saved_model/
"""

import argparse
import json
import logging
import random
import re
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import torch
from sklearn.metrics import classification_report, f1_score, accuracy_score
from sklearn.model_selection import train_test_split

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

LABEL2ID = {
    "Criminal":       0,
    "Civil":          1,
    "Corporate":      2,
    "Constitutional": 3,
    "Family Law":     4,
}
ID2LABEL = {v: k for k, v in LABEL2ID.items()}
NUM_LABELS = len(LABEL2ID)

SAVE_DIR = Path("model/saved_model")


# ─── Data loaders ─────────────────────────────────────────────────────────────
def load_ildc_dataset() -> Tuple[List[str], List[int]]:
    """
    Try to load ILDC from HuggingFace datasets.
    Maps binary judgement labels → multi-class via keyword heuristics.
    """
    from datasets import load_dataset
    from model.predict import KEYWORD_RULES

    logger.info("Loading ILDC dataset from HuggingFace…")
    # ILDC multi-class split (community upload)
    ds = load_dataset("rceborg/ildc", split="train", trust_remote_code=True)

    texts, labels = [], []
    for row in ds:
        text  = row.get("text") or row.get("document") or ""
        label = _keyword_label(text)
        if text.strip() and label is not None:
            texts.append(text[:2048])
            labels.append(label)

    logger.info(f"ILDC loaded: {len(texts)} samples")
    return texts, labels


def _keyword_label(text: str) -> int:
    """Assign label via keyword voting — used for ILDC re-labelling."""
    from model.predict import KEYWORD_RULES

    text_lower = text.lower()
    scores     = {lbl: sum(text_lower.count(kw.lower()) for kw in kws)
                  for lbl, kws in KEYWORD_RULES.items()}
    best = max(scores, key=scores.get)
    return LABEL2ID[best] if scores[best] > 0 else None


def _build_synthetic_dataset(n_per_class: int = 300) -> Tuple[List[str], List[int]]:
    """
    Construct labelled examples from keyword templates.
    Used when ILDC is unavailable.
    """
    from model.predict import KEYWORD_RULES

    templates = {
        "Criminal": (
            "The accused was arrested under {kw1} and charged with {kw2}. "
            "The sessions court considered the {kw3} and granted bail. "
            "Evidence of {kw4} was presented by the prosecution."
        ),
        "Civil": (
            "The plaintiff filed a suit for {kw1} against the defendant seeking {kw2}. "
            "The civil court issued an {kw3} restraining the respondent from {kw4}."
        ),
        "Corporate": (
            "The board of directors resolved to approve the {kw1} of the company. "
            "The shareholders' {kw2} was amended to include provisions on {kw3} and {kw4}."
        ),
        "Constitutional": (
            "A writ petition under {kw1} was filed challenging the {kw2}. "
            "The petitioner argued that {kw3} violates the {kw4} of the Constitution."
        ),
        "Family Law": (
            "The petitioner seeks {kw1} under the {kw2}. "
            "The respondent has been guilty of {kw3}. "
            "The court awarded {kw4} in favour of the minor child."
        ),
    }

    texts, labels = [], []
    for label_name, tmpl in templates.items():
        kws = KEYWORD_RULES[label_name]
        for _ in range(n_per_class):
            sample_kws = random.choices(kws, k=4)
            text = tmpl.format(
                kw1=sample_kws[0], kw2=sample_kws[1],
                kw3=sample_kws[2], kw4=sample_kws[3],
            )
            texts.append(text)
            labels.append(LABEL2ID[label_name])

    return texts, labels


def load_data() -> Tuple[List[str], List[int]]:
    """Load dataset — ILDC preferred, synthetic fallback."""
    try:
        return load_ildc_dataset()
    except Exception as e:
        logger.warning(f"ILDC unavailable ({e}). Using synthetic dataset.")
        return _build_synthetic_dataset(n_per_class=400)


# ─── PyTorch Dataset ──────────────────────────────────────────────────────────
class LegalDataset(torch.utils.data.Dataset):
    def __init__(self, encodings, labels):
        self.encodings = encodings
        self.labels    = labels

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, idx):
        item = {k: torch.tensor(v[idx]) for k, v in self.encodings.items()}
        item["labels"] = torch.tensor(self.labels[idx], dtype=torch.long)
        return item


# ─── Training loop ────────────────────────────────────────────────────────────
def train(args):
    from transformers import (
        AutoTokenizer, AutoModelForSequenceClassification,
        TrainingArguments, Trainer, EarlyStoppingCallback,
    )
    import evaluate

    # ── 1. Data ───────────────────────────────────────────────────────────────
    texts, labels = load_data()
    logger.info(f"Total samples: {len(texts)}")

    X_train, X_val, y_train, y_val = train_test_split(
        texts, labels, test_size=0.15, random_state=42, stratify=labels
    )
    logger.info(f"Train: {len(X_train)}  Val: {len(X_val)}")

    # ── 2. Tokenise ───────────────────────────────────────────────────────────
    MODEL_NAME = args.model_name
    logger.info(f"Tokenising with {MODEL_NAME}…")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)

    train_enc = tokenizer(X_train, truncation=True, max_length=512, padding=True)
    val_enc   = tokenizer(X_val,   truncation=True, max_length=512, padding=True)

    train_ds = LegalDataset(train_enc, y_train)
    val_ds   = LegalDataset(val_enc,   y_val)

    # ── 3. Model ──────────────────────────────────────────────────────────────
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_NAME,
        num_labels=NUM_LABELS,
        id2label=ID2LABEL,
        label2id=LABEL2ID,
        ignore_mismatched_sizes=True,
    )

    # ── 4. Metrics ────────────────────────────────────────────────────────────
    accuracy_metric = evaluate.load("accuracy")
    f1_metric       = evaluate.load("f1")

    def compute_metrics(eval_pred):
        logits, labels_ = eval_pred
        predictions     = np.argmax(logits, axis=-1)
        acc = accuracy_metric.compute(predictions=predictions, references=labels_)["accuracy"]
        f1  = f1_metric.compute(predictions=predictions, references=labels_,
                                average="macro")["f1"]
        return {"accuracy": acc, "f1_macro": f1}

    # ── 5. Training args ──────────────────────────────────────────────────────
    SAVE_DIR.mkdir(parents=True, exist_ok=True)

    training_args = TrainingArguments(
        output_dir                  = str(SAVE_DIR),
        num_train_epochs            = args.epochs,
        per_device_train_batch_size = args.batch_size,
        per_device_eval_batch_size  = args.batch_size * 2,
        learning_rate               = args.lr,
        weight_decay                = 0.01,
        warmup_ratio                = 0.1,
        evaluation_strategy         = "epoch",
        save_strategy               = "epoch",
        load_best_model_at_end      = True,
        metric_for_best_model       = "f1_macro",
        greater_is_better           = True,
        logging_dir                 = "logs/train",
        logging_steps               = 20,
        report_to                   = "none",
        fp16                        = torch.cuda.is_available(),
        dataloader_num_workers      = 0,
    )

    trainer = Trainer(
        model           = model,
        args            = training_args,
        train_dataset   = train_ds,
        eval_dataset    = val_ds,
        compute_metrics = compute_metrics,
        callbacks       = [EarlyStoppingCallback(early_stopping_patience=2)],
    )

    # ── 6. Train ──────────────────────────────────────────────────────────────
    logger.info("Starting training…")
    trainer.train()

    # ── 7. Final evaluation ───────────────────────────────────────────────────
    logger.info("Evaluating on validation set…")
    preds_output = trainer.predict(val_ds)
    y_pred = np.argmax(preds_output.predictions, axis=-1)

    report = classification_report(
        y_val, y_pred,
        target_names=list(LABEL2ID.keys()),
        digits=4,
    )
    logger.info(f"\n{report}")

    acc = accuracy_score(y_val, y_pred)
    f1  = f1_score(y_val, y_pred, average="macro")
    logger.info(f"Accuracy: {acc:.4f} | Macro-F1: {f1:.4f}")

    # ── 8. Save ───────────────────────────────────────────────────────────────
    trainer.save_model(str(SAVE_DIR))
    tokenizer.save_pretrained(str(SAVE_DIR))
    logger.info(f"Model saved to {SAVE_DIR}")

    metrics = {"accuracy": round(acc, 4), "f1_macro": round(f1, 4)}
    (SAVE_DIR / "eval_metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


# ─── CLI entry ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train LexAI legal classifier")
    parser.add_argument("--model_name",  default="bert-base-uncased")
    parser.add_argument("--epochs",      type=int,   default=3)
    parser.add_argument("--batch_size",  type=int,   default=16)
    parser.add_argument("--lr",          type=float, default=2e-5)
    args = parser.parse_args()
    metrics = train(args)
    print(f"\n✅  Training complete — {metrics}")

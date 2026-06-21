# ⚖ LexAI — Legal Document Classification System

**Multilingual · BERT-powered · Explainable AI**

LexAI is a production-grade web platform that classifies legal documents into five categories—Criminal, Civil, Corporate, Constitutional, and Family Law—with multilingual support for English and major Indian languages.

---

## 📁 Project Structure

```
legal_doc_classifier/
├── app.py                        # Flask application & API routes
├── requirements.txt
├── README.md
│
├── model/
│   ├── __init__.py
│   ├── predict.py                # LegalClassifier (BERT + keyword fallback)
│   ├── train.py                  # Fine-tuning pipeline (HuggingFace Trainer)
│   ├── explain.py                # LIME explainability + HTML highlighter
│   └── saved_model/              # (created after training)
│
├── utils/
│   ├── __init__.py
│   ├── preprocess.py             # PDF extraction & text cleaning
│   ├── language_detector.py      # langdetect wrapper
│   ├── translator.py             # deep-translator (Google Translate) wrapper
│   └── report_generator.py       # ReportLab PDF report generator
│
├── static/
│   ├── style.css                 # Dark glassmorphism UI
│   └── script.js                 # Interactive frontend logic
│
├── templates/
│   └── index.html                # Single-page Jinja2 template
│
├── dataset/                      # Place ILDC or custom datasets here
├── uploads/                      # Temp file uploads (auto-created)
├── reports/                      # Generated PDF reports (auto-created)
└── logs/                         # App + training logs (auto-created)
```

---

## ⚙️ Setup Instructions

### 1. Clone / Extract the project

```bash
cd legal_doc_classifier
```

### 2. Create a virtual environment

```bash
python -m venv venv
source venv/bin/activate          # Linux / macOS
venv\Scripts\activate             # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

> **Note:** PyTorch installation may differ by CUDA version. Check https://pytorch.org/get-started/locally/  
> For CPU-only: `pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu`

---

## 🚀 Run the App (No Training Needed)

The app ships with a **keyword heuristic classifier** that works out-of-the-box with zero setup:

```bash
python app.py
```

Open `http://localhost:5000` in your browser.

---

## 🧠 Train the BERT Model (Optional — Improves Accuracy)

Training fine-tunes `bert-base-uncased` on the ILDC dataset (auto-downloaded from HuggingFace).  
Falls back to a synthetic keyword-templated dataset if ILDC is unavailable.

```bash
# Default: 3 epochs, batch 16, lr 2e-5
python model/train.py

# Custom settings
python model/train.py --epochs 5 --batch_size 8 --lr 3e-5

# IndicBERT for better Indian language support
python model/train.py --model_name ai4bharat/indic-bert
```

After training, the model is saved to `model/saved_model/`.  
Restart `app.py`—it will automatically pick up the trained model.

### Training Metrics (Expected)
| Metric       | Keyword Fallback | Fine-tuned BERT |
|-------------|-----------------|-----------------|
| Accuracy     | ~0.65            | ~0.88–0.94      |
| Macro F1     | ~0.60            | ~0.86–0.92      |

---

## 🌐 Features

| Feature                         | Status |
|--------------------------------|--------|
| PDF + TXT upload                | ✅     |
| Drag & drop                     | ✅     |
| Auto language detection (9 languages) | ✅ |
| Translation to English          | ✅     |
| Keyword heuristic classifier    | ✅     |
| BERT fine-tuned classifier      | ✅ (after training) |
| LIME explainability             | ✅     |
| Highlighted important words     | ✅     |
| Confidence scores + bar charts  | ✅     |
| Session-based prediction history| ✅     |
| Sample documents (5 categories) | ✅     |
| PDF report download             | ✅     |
| Dark / light theme toggle       | ✅     |
| REST API endpoint               | ✅     |
| Logging system                  | ✅     |

---

## 🔌 REST API

```bash
curl -X POST http://localhost:5000/api/v1/predict \
  -H "Content-Type: application/json" \
  -d '{"text": "The accused is charged under Section 302 IPC for murder..."}'
```

**Response:**
```json
{
  "label": "Criminal",
  "confidence": 96.4,
  "all_scores": {
    "Criminal": 96.4,
    "Civil": 1.2,
    "Corporate": 0.5,
    "Constitutional": 1.1,
    "Family Law": 0.8
  },
  "language": {"code": "en", "name": "English", "confidence": 99.1},
  "was_translated": false,
  "top_words": [["accused", 0.72], ["ipc", 0.65], ...]
}
```

---

## 🗂 Dataset

- **ILDC** (Indian Legal Documents Corpus): Auto-loaded from HuggingFace (`rceborg/ildc`)
- **Kaggle Legal Text Classification**: Place CSVs in `dataset/`
- **Synthetic**: Auto-generated from keyword templates (fallback)

---

## 📝 Environment Variables

| Variable      | Default                  | Description              |
|--------------|--------------------------|--------------------------|
| `SECRET_KEY`  | `lexai-secret-2024-...`  | Flask session secret     |
| `PORT`        | `5000`                   | Port to serve on         |
| `FLASK_ENV`   | `production`             | Set to `development` for debug |

---

## 🔬 Tech Stack

- **Backend:** Flask 2.3, PyTorch 2.1, HuggingFace Transformers 4.35
- **ML:** `bert-base-uncased` / `ai4bharat/indic-bert`
- **Explainability:** LIME
- **Language Detection:** langdetect
- **Translation:** deep-translator (Google Translate)
- **PDF Generation:** ReportLab
- **Frontend:** Vanilla HTML/CSS/JS, Cinzel + DM Sans fonts

---

## 🏆 Built by

Alroy Deon Saldanha | Roll No. 23f3001360  
IIT Madras BS Data Science — BSDA2001P: Introduction to Deep Learning & GenAI

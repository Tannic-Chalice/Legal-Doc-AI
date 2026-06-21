import os
import json
import uuid
import logging
from datetime import datetime
from pathlib import Path

from flask import (
    Flask, request, render_template, jsonify,
    session, send_file, redirect, url_for
)
from werkzeug.utils import secure_filename

# ─── Local modules ────────────────────────────────────────────────────────────
from model.predict import LegalClassifier
from utils.language_detector import detect_language
from utils.translator import (
    translate_to_english,
    translate_text
)
from utils.preprocess import clean_text, extract_text_from_pdf
from model.explain import build_explanation
from utils.report_generator import generate_pdf_report
from modules.notice_triage import analyse_notice
from modules.contract_risk import score_contract
from modules.precedent_radar import search_precedents

# ─── Logging setup ────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[
        logging.FileHandler("logs/app.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ─── Flask config ─────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "lexai-secret-2024-change-in-prod")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024   # 16 MB
app.config["UPLOAD_FOLDER"]      = "uploads"
app.config["REPORT_FOLDER"]      = "reports"

ALLOWED_EXTENSIONS = {"pdf", "txt"}

# ─── Ensure directories exist ─────────────────────────────────────────────────
for folder in [app.config["UPLOAD_FOLDER"], app.config["REPORT_FOLDER"], "logs"]:
    Path(folder).mkdir(parents=True, exist_ok=True)

# ─── Load classifier once at startup ──────────────────────────────────────────
logger.info("Loading LegalClassifier…")
classifier = LegalClassifier()
logger.info("Classifier ready.")

# ─── Sample documents ─────────────────────────────────────────────────────────
SAMPLE_DOCUMENTS = {
    "criminal": (
        "The accused is charged under Section 302 of the Indian Penal Code for the "
        "offence of murder. The prosecution contends that on the night of 15th March "
        "2023, the accused wilfully and with premeditation caused the death of the "
        "deceased by inflicting grievous bodily harm. The FIR was lodged at PS Koramangala "
        "and the chargesheet was filed within sixty days of arrest as mandated by the Code "
        "of Criminal Procedure. Bail application was rejected by the Sessions Court owing "
        "to the gravity of the offence and apprehension of tampering with evidence."
    ),
    "civil": (
        "The plaintiff seeks specific performance of a contract dated 12th January 2022 "
        "for the sale of immovable property situated at Survey No. 42, Whitefield, "
        "Bengaluru. The defendant has failed to execute the sale deed despite receiving "
        "full consideration of Rs. 85,00,000. The plaintiff prays for a decree of specific "
        "performance under Section 10 of the Specific Relief Act, 1963, and in the "
        "alternative, for recovery of the earnest money along with interest and costs."
    ),
    "corporate": (
        "This shareholders' agreement governs the rights and obligations of the promoters "
        "and institutional investors of XYZ Technologies Pvt. Ltd., a company incorporated "
        "under the Companies Act, 2013. The agreement includes provisions relating to "
        "anti-dilution rights, drag-along and tag-along clauses, right of first refusal, "
        "board composition, reserved matters requiring investor consent, and exit mechanisms "
        "including IPO timelines and buyback obligations. Any dispute shall be resolved by "
        "arbitration under the SEBI (ICDR) Regulations."
    ),
    "constitutional": (
        "The petitioner invokes the writ jurisdiction of this Hon'ble Court under Article 226 "
        "of the Constitution of India, challenging the constitutional validity of Section 66A "
        "of the Information Technology Act, 2000 as being violative of Articles 14, 19(1)(a) "
        "and 21 of the Constitution. The impugned provision suffers from the vice of "
        "unconstitutional vagueness and overbreadth, imposing unreasonable restrictions on "
        "the fundamental right to free speech and expression without satisfying the test of "
        "proportionality as laid down in K.S. Puttaswamy v. Union of India."
    ),
    "family": (
        "The petitioner files this divorce petition under Section 13(1)(ia) of the Hindu "
        "Marriage Act, 1955 on grounds of cruelty and desertion. The parties were married "
        "on 20th February 2018 at Bengaluru. The respondent has been residing separately "
        "since June 2021 and has subjected the petitioner to physical and mental cruelty. "
        "The petitioner also seeks permanent alimony under Section 25 and custody of the "
        "minor child under the Guardianship and Wards Act, 1890, submitting that it is in "
        "the best interest and welfare of the child."
    )
}


# ─── Helpers ──────────────────────────────────────────────────────────────────
def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def init_session_history():
    if "history" not in session:
        session["history"] = []


# ─── Routes ───────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    """Landing page with upload interface."""
    init_session_history()
    return render_template("index.html", history=session.get("history", []))


@app.route("/classify", methods=["POST"])
def classify():
    """
    POST /classify
    Accepts multipart form data with 'document' file OR 'text' field.
    Returns JSON with classification result.
    """
    init_session_history()
    raw_text  = ""
    file_name = "inline_text"

    try:
        # ── 1. Extract raw text ──────────────────────────────────────────────
        if "document" in request.files and request.files["document"].filename:
            file = request.files["document"]
            if not allowed_file(file.filename):
                return jsonify({"error": "Only PDF and TXT files are allowed."}), 400

            filename  = secure_filename(file.filename)
            file_name = filename
            save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(save_path)
            logger.info(f"Saved upload: {save_path}")

            ext = filename.rsplit(".", 1)[1].lower()
            raw_text = extract_text_from_pdf(save_path) if ext == "pdf" else open(save_path, encoding="utf-8", errors="ignore").read()

        elif request.form.get("text"):
            raw_text = request.form["text"]
        else:
            return jsonify({"error": "No document or text provided."}), 400

        if not raw_text.strip():
            return jsonify({"error": "Document appears to be empty."}), 400

        # ── 2. Language detection ────────────────────────────────────────────
        lang_code, lang_name, lang_confidence = detect_language(raw_text)
        logger.info(f"Detected language: {lang_name} ({lang_code}) conf={lang_confidence:.2f}")

        # ── 3. Translation (if not English) ──────────────────────────────────
        translated_text = raw_text
        was_translated  = False
        if lang_code != "en":
            translated_text = translate_to_english(raw_text, source_lang=lang_code)
            was_translated  = True
            logger.info(f"Translated from {lang_name} to English")

        # ── 4. Clean & classify ───────────────────────────────────────────────
        clean = clean_text(translated_text)
        prediction = classifier.predict(clean)
        # prediction = {"label": str, "confidence": float, "all_scores": dict}

        # ── 5. Explainability ─────────────────────────────────────────────────
        explanation = build_explanation(clean, classifier, prediction["label"])
        # explanation = {"top_words": [(word, weight), ...], "highlighted_html": str}

        # ── 6. Build result ───────────────────────────────────────────────────
        result_id = str(uuid.uuid4())[:8]
        result = {
            "id":               result_id,
            "file_name":        file_name,
            "timestamp":        datetime.now().strftime("%d %b %Y, %I:%M %p"),
            "original_text":    raw_text[:1500],
            "clean_text":       clean[:1500],
            "lang_code":        lang_code,
            "lang_name":        lang_name,
            "lang_confidence":  round(lang_confidence * 100, 1),
            "was_translated":   was_translated,
            "label":            prediction["label"],
            "confidence":       round(prediction["confidence"] * 100, 1),
            "plain_summary":    prediction.get("plain_summary",""),
            "all_scores":       {k: round(v * 100, 1) for k, v in prediction["all_scores"].items()},
            "top_words":        explanation["top_words"][:15],
            "highlighted_html": explanation["highlighted_html"],
        }

        # ── 7. Store in session history ───────────────────────────────────────
        history_entry = {
            "id":        result_id,
            "file_name": file_name,
            "label":     prediction["label"],
            "confidence":result["confidence"],
            "timestamp": result["timestamp"],
        }
        session["history"] = ([history_entry] + session.get("history", []))[:20]
        session.modified = True

        logger.info(f"[{result_id}] → {prediction['label']} ({result['confidence']}%)")
        return jsonify({"success": True, "result": result})

    except Exception as e:
        logger.exception("Error during classification")
        return jsonify({"error": str(e)}), 500


@app.route("/sample/<doc_type>")
def sample(doc_type: str):
    """Return a sample document text for the given category."""
    text = SAMPLE_DOCUMENTS.get(doc_type)
    if not text:
        return jsonify({"error": "Unknown sample type"}), 404
    return jsonify({"text": text, "type": doc_type})


@app.route("/download_report/<result_id>", methods=["POST"])
def download_report(result_id: str):
    """Generate and return a PDF report for the given result."""
    try:
        result = request.json
        report_path = generate_pdf_report(result, app.config["REPORT_FOLDER"])
        return send_file(report_path, as_attachment=True,
                         download_name=f"LexAI_Report_{result_id}.pdf",
                         mimetype="application/pdf")
    except Exception as e:
        logger.exception("Report generation failed")
        return jsonify({"error": str(e)}), 500


@app.route("/history/clear", methods=["POST"])
def clear_history():
    """Clear session prediction history."""
    session["history"] = []
    session.modified = True
    return jsonify({"success": True})

@app.route("/translate-selection", methods=["POST"])
def translate_selection():
    """
    Translate selected text from frontend popup.
    """

    try:
        data = request.get_json()

        text = data.get("text", "").strip()
        target = data.get("target", "hi")

        if not text:
            return jsonify({
                "error": "No text provided"
            }), 400

        translated = translate_text(
            text=text,
            target_lang=target
        )

        return jsonify({
            "success": True,
            "translated": translated
        })

    except Exception as e:
        logger.exception("Selection translation failed")

        return jsonify({
            "error": str(e)
        }), 500

@app.route("/api/v1/predict", methods=["POST"])
def api_predict():
    """
    REST API endpoint for external integrations.
    POST JSON: {"text": "...", "lang": "auto"}
    Returns full prediction payload.
    """
    data = request.get_json(silent=True) or {}
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"error": "Field 'text' is required."}), 400

    try:
        lang_code, lang_name, lang_conf = detect_language(text)
        translated = text
        was_translated = False
        if lang_code != "en":
            translated     = translate_to_english(text, source_lang=lang_code)
            was_translated = True

        clean   = clean_text(translated)
        pred    = classifier.predict(clean)
        expl    = build_explanation(clean, classifier, pred["label"])

        return jsonify({
            "label":          pred["label"],
            "confidence":     round(pred["confidence"] * 100, 2),
            "all_scores":     {k: round(v * 100, 2) for k, v in pred["all_scores"].items()},
            "language":       {"code": lang_code, "name": lang_name, "confidence": round(lang_conf * 100, 2)},
            "was_translated": was_translated,
            "top_words":      expl["top_words"][:10],
        })
    except Exception as e:
        logger.exception("API prediction error")
        return jsonify({"error": str(e)}), 500
    
@app.route("/triage", methods=["POST"])
def triage():
    """
    POST /triage
    Accepts multipart form with 'document' file OR 'text' field.
    Returns actionable intelligence for a legal notice.
    """
    from modules.notice_triage import analyse_notice
 
    raw_text  = ""
    file_name = "inline_text"
    try:
        if "document" in request.files and request.files["document"].filename:
            file = request.files["document"]
            if not allowed_file(file.filename):
                return jsonify({"error": "Only PDF and TXT files are allowed."}), 400
            filename  = secure_filename(file.filename)
            file_name = filename
            save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(save_path)
            ext = filename.rsplit(".", 1)[1].lower()
            raw_text = (extract_text_from_pdf(save_path) if ext == "pdf"
                        else open(save_path, encoding="utf-8", errors="ignore").read())
        elif request.form.get("text"):
            raw_text = request.form["text"]
        else:
            return jsonify({"error": "No document or text provided."}), 400
 
        if not raw_text.strip():
            return jsonify({"error": "Document appears to be empty."}), 400
 
        # Detect + translate
        lang_code, lang_name, lang_conf = detect_language(raw_text)
        translated = raw_text
        was_translated = False
        if lang_code != "en":
            translated = translate_to_english(raw_text, source_lang=lang_code)
            was_translated = True
 
        clean = clean_text(translated)
        result = analyse_notice(clean)
        result["file_name"]       = file_name
        result["lang_name"]       = lang_name
        result["was_translated"]  = was_translated
        result["timestamp"]       = datetime.now().strftime("%d %b %Y, %I:%M %p")
 
        return jsonify({"success": True, "result": result})
 
    except Exception as e:
        logger.exception("Triage error")
        return jsonify({"error": str(e)}), 500
 
 
# ─── Contract Risk Scorer ─────────────────────────────────────────────────────
@app.route("/contract_risk", methods=["POST"])
def contract_risk_route():
    """
    POST /contract_risk
    Accepts multipart form with 'document' file OR 'text' field.
    Returns clause-level risk analysis.
    """
    from modules.contract_risk import score_contract
 
    raw_text  = ""
    file_name = "inline_text"
    try:
        if "document" in request.files and request.files["document"].filename:
            file = request.files["document"]
            if not allowed_file(file.filename):
                return jsonify({"error": "Only PDF and TXT files are allowed."}), 400
            filename  = secure_filename(file.filename)
            file_name = filename
            save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(save_path)
            ext = filename.rsplit(".", 1)[1].lower()
            raw_text = (extract_text_from_pdf(save_path) if ext == "pdf"
                        else open(save_path, encoding="utf-8", errors="ignore").read())
        elif request.form.get("text"):
            raw_text = request.form["text"]
        else:
            return jsonify({"error": "No document or text provided."}), 400
 
        if not raw_text.strip():
            return jsonify({"error": "Document appears to be empty."}), 400
 
        lang_code, lang_name, lang_conf = detect_language(raw_text)
        translated = raw_text
        if lang_code != "en":
            translated = translate_to_english(raw_text, source_lang=lang_code)
 
        clean = clean_text(translated)
        result = score_contract(clean)
        result["file_name"] = file_name
        result["timestamp"] = datetime.now().strftime("%d %b %Y, %I:%M %p")
 
        return jsonify({"success": True, "result": result})
 
    except Exception as e:
        logger.exception("Contract risk error")
        return jsonify({"error": str(e)}), 500
 
 
# ─── Precedent Radar ──────────────────────────────────────────────────────────
@app.route("/precedents", methods=["POST"])
def precedents_route():
    """
    POST /precedents
    Accepts multipart form with 'document' file OR 'text' field.
    Returns relevant case law with overruled warnings.
    """
    from modules.precedent_radar import search_precedents
 
    raw_text  = ""
    file_name = "inline_text"
    try:
        if "document" in request.files and request.files["document"].filename:
            file = request.files["document"]
            if not allowed_file(file.filename):
                return jsonify({"error": "Only PDF and TXT files are allowed."}), 400
            filename  = secure_filename(file.filename)
            file_name = filename
            save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(save_path)
            ext = filename.rsplit(".", 1)[1].lower()
            raw_text = (extract_text_from_pdf(save_path) if ext == "pdf"
                        else open(save_path, encoding="utf-8", errors="ignore").read())
        elif request.form.get("text"):
            raw_text = request.form["text"]
        else:
            return jsonify({"error": "No document or text provided."}), 400
 
        if not raw_text.strip():
            return jsonify({"error": "Document appears to be empty."}), 400
 
        lang_code, lang_name, _ = detect_language(raw_text)
        translated = raw_text
        if lang_code != "en":
            translated = translate_to_english(raw_text, source_lang=lang_code)
 
        clean = clean_text(translated)
        top_k = int(request.form.get("top_k", 5))
        result = search_precedents(clean, top_k=top_k)
        result["file_name"] = file_name
        result["timestamp"] = datetime.now().strftime("%d %b %Y, %I:%M %p")
 
        return jsonify({"success": True, "result": result})
 
    except Exception as e:
        logger.exception("Precedent radar error")
        return jsonify({"error": str(e)}), 500
 
 
# ─── Unified API endpoint ─────────────────────────────────────────────────────
@app.route("/api/v1/analyse", methods=["POST"])
def api_analyse():
    """
    Unified REST endpoint. 
    POST JSON: {"text": "...", "mode": "triage|contract|precedent"}
    """
    from modules.notice_triage import analyse_notice
    from modules.contract_risk import score_contract
    from modules.precedent_radar import search_precedents
 
    data = request.get_json(silent=True) or {}
    text = data.get("text", "").strip()
    mode = data.get("mode", "triage")
 
    if not text:
        return jsonify({"error": "Field 'text' is required."}), 400
 
    try:
        lang_code, lang_name, lang_conf = detect_language(text)
        if lang_code != "en":
            text = translate_to_english(text, source_lang=lang_code)
        text = clean_text(text)
 
        if mode == "triage":
            result = analyse_notice(text)
        elif mode == "contract":
            result = score_contract(text)
        elif mode == "precedent":
            result = search_precedents(text)
        else:
            return jsonify({"error": f"Unknown mode '{mode}'. Use: triage, contract, precedent"}), 400
 
        return jsonify({"success": True, "mode": mode, "result": result})
 
    except Exception as e:
        logger.exception("Unified API error")
        return jsonify({"error": str(e)}), 500


# ─── Error handlers ───────────────────────────────────────────────────────────
@app.errorhandler(413)
def too_large(e):
    return jsonify({"error": "File too large. Maximum size is 16 MB."}), 413


@app.errorhandler(404)
def not_found(e):
    return render_template("index.html"), 404


# ─── Entry point ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_ENV", "production") == "development"
    logger.info(f"Starting LexAI on port {port} (debug={debug})")
    app.run(host="0.0.0.0", port=port, debug=debug)

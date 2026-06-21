"""
utils/report_generator.py
--------------------------
Generate a styled PDF report for a classification result using ReportLab.
"""

import os
import logging
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)

# ─── Colour palette ───────────────────────────────────────────────────────────
DARK_BG    = (0.06, 0.06, 0.10)   # #0f0f1a
ACCENT     = (0.40, 0.62, 1.00)   # #6699ff
WHITE      = (1, 1, 1)
LIGHT_GRAY = (0.85, 0.85, 0.90)
MID_GRAY   = (0.55, 0.55, 0.60)

LABEL_COLORS = {
    "Criminal":       (0.93, 0.27, 0.27),
    "Civil":          (0.27, 0.73, 0.60),
    "Corporate":      (0.27, 0.60, 0.93),
    "Constitutional": (0.93, 0.73, 0.27),
    "Family Law":     (0.73, 0.40, 0.93),
}


def generate_pdf_report(result: dict, output_dir: str) -> str:
    """
    Build a PDF report for `result` and save it to `output_dir`.
    Returns the full file path.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
        HRFlowable, KeepTogether,
    )
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

    Path(output_dir).mkdir(parents=True, exist_ok=True)
    filename  = f"LexAI_Report_{result.get('id', 'unknown')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    file_path = os.path.join(output_dir, filename)

    doc   = SimpleDocTemplate(file_path, pagesize=A4,
                               leftMargin=2*cm, rightMargin=2*cm,
                               topMargin=2*cm, bottomMargin=2*cm)
    story = []
    W, H  = A4

    # ── Styles ────────────────────────────────────────────────────────────────
    styles = getSampleStyleSheet()

    def style(name, **kw) -> ParagraphStyle:
        base = styles.get(name) or styles["Normal"]
        return ParagraphStyle(f"custom_{name}_{id(kw)}", parent=base, **kw)

    title_style = style("Title", fontSize=24, textColor=colors.HexColor("#6699ff"),
                        spaceAfter=4, alignment=TA_CENTER)
    sub_style   = style("Normal", fontSize=10, textColor=colors.HexColor("#aaaacc"),
                        alignment=TA_CENTER, spaceAfter=16)
    h2_style    = style("Heading2", fontSize=13, textColor=colors.HexColor("#6699ff"),
                        spaceBefore=12, spaceAfter=6)
    body_style  = style("Normal", fontSize=9.5, textColor=colors.HexColor("#ccccdd"),
                        leading=14, spaceAfter=6)
    label_color = colors.Color(*LABEL_COLORS.get(result.get("label", ""), (0.5, 0.5, 0.5)))

    # ── Header ────────────────────────────────────────────────────────────────
    story.append(Paragraph("⚖ LexAI Classification Report", title_style))
    story.append(Paragraph(
        f"Generated on {result.get('timestamp', datetime.now().strftime('%d %b %Y, %I:%M %p'))}",
        sub_style,
    ))
    story.append(HRFlowable(width="100%", thickness=1,
                             color=colors.HexColor("#6699ff"), spaceAfter=12))

    # ── Result summary table ──────────────────────────────────────────────────
    story.append(Paragraph("Classification Result", h2_style))
    conf = result.get("confidence", 0)
    summary_data = [
        ["Document",       result.get("file_name", "—")],
        ["Category",       result.get("label",     "—")],
        ["Confidence",     f"{conf:.1f}%"],
        ["Language",       result.get("lang_name", "English")],
        ["Translated",     "Yes" if result.get("was_translated") else "No"],
    ]
    tbl = Table(summary_data, colWidths=[4.5*cm, 12*cm])
    tbl.setStyle(TableStyle([
        ("BACKGROUND",  (0, 0), (0, -1), colors.HexColor("#1a1a2e")),
        ("BACKGROUND",  (1, 0), (1, -1), colors.HexColor("#12122a")),
        ("TEXTCOLOR",   (0, 0), (0, -1), colors.HexColor("#6699ff")),
        ("TEXTCOLOR",   (1, 0), (1, -1), colors.HexColor("#ddddee")),
        ("FONTSIZE",    (0, 0), (-1, -1), 10),
        ("ROWBACKGROUNDS", (0, 1), (-1, 1), [colors.HexColor("#0a0a18"), colors.HexColor("#12122a")]),
        ("GRID",        (0, 0), (-1, -1), 0.5, colors.HexColor("#333355")),
        ("TOPPADDING",  (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 12))

    # ── Confidence scores ─────────────────────────────────────────────────────
    story.append(Paragraph("All Category Scores", h2_style))
    all_scores = result.get("all_scores", {})
    if all_scores:
        sorted_scores = sorted(all_scores.items(), key=lambda x: x[1], reverse=True)
        score_data = [["Category", "Score"]] + [[k, f"{v:.1f}%"] for k, v in sorted_scores]
        stbl = Table(score_data, colWidths=[8*cm, 8*cm])
        stbl.setStyle(TableStyle([
            ("BACKGROUND",  (0, 0), (-1, 0), colors.HexColor("#6699ff")),
            ("TEXTCOLOR",   (0, 0), (-1, 0), colors.white),
            ("BACKGROUND",  (0, 1), (-1, -1), colors.HexColor("#12122a")),
            ("TEXTCOLOR",   (0, 1), (-1, -1), colors.HexColor("#ccccdd")),
            ("FONTSIZE",    (0, 0), (-1, -1), 10),
            ("GRID",        (0, 0), (-1, -1), 0.5, colors.HexColor("#333355")),
            ("TOPPADDING",  (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("ALIGN",       (1, 0), (1, -1), "RIGHT"),
        ]))
        story.append(stbl)
        story.append(Spacer(1, 12))

    # ── Top contributing words ────────────────────────────────────────────────
    top_words = result.get("top_words", [])
    if top_words:
        story.append(Paragraph("Key Contributing Words (LIME Explanation)", h2_style))
        pos_words = [(w, s) for w, s in top_words if s > 0][:8]
        neg_words = [(w, s) for w, s in top_words if s < 0][:4]

        if pos_words:
            story.append(Paragraph(
                "Supports classification: " + "  •  ".join(
                    f'<font color="#6699ff"><b>{w}</b></font> ({abs(s):.2f})' for w, s in pos_words
                ),
                style("Normal", fontSize=9, textColor=colors.HexColor("#ccccdd"), spaceAfter=6, leading=14),
            ))
        if neg_words:
            story.append(Paragraph(
                "Against classification: " + "  •  ".join(
                    f'<font color="#ff6666"><b>{w}</b></font> ({abs(s):.2f})' for w, s in neg_words
                ),
                style("Normal", fontSize=9, textColor=colors.HexColor("#ccccdd"), spaceAfter=6, leading=14),
            ))
        story.append(Spacer(1, 8))

    # ── Document excerpt ──────────────────────────────────────────────────────
    raw = result.get("original_text", "")
    if raw:
        story.append(Paragraph("Document Excerpt (first 600 chars)", h2_style))
        excerpt = raw[:600] + ("…" if len(raw) > 600 else "")
        story.append(Paragraph(excerpt, body_style))

    # ── Footer ────────────────────────────────────────────────────────────────
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width="100%", thickness=0.5,
                             color=colors.HexColor("#333355"), spaceAfter=6))
    story.append(Paragraph(
        "LexAI — Legal Document Classification System | IIT Madras BS Data Science",
        style("Normal", fontSize=8, textColor=colors.HexColor("#555577"),
              alignment=TA_CENTER),
    ))

    doc.build(story)
    logger.info(f"PDF report saved: {file_path}")
    return file_path

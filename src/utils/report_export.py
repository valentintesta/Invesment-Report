from html import escape
from io import BytesIO

from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def render_pdf(markdown: str) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.7 * inch,
        leftMargin=0.7 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title="Informe de investigación financiera",
    )
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            parent=styles["Title"],
            alignment=TA_CENTER,
            spaceAfter=14,
        )
    )
    story = []
    for line in markdown.splitlines():
        text = line.strip()
        if not text:
            story.append(Spacer(1, 6))
            continue
        if text.startswith("# "):
            style = styles["ReportTitle"]
            text = text[2:]
        elif text.startswith("## "):
            style = styles["Heading2"]
            text = text[3:]
        elif text.startswith("### "):
            style = styles["Heading3"]
            text = text[4:]
        elif text.startswith(("- ", "* ")):
            style = styles["BodyText"]
            text = f"• {text[2:]}"
        else:
            style = styles["BodyText"]
        story.append(Paragraph(escape(text), style))
        story.append(Spacer(1, 4))

    document.build(story)
    return buffer.getvalue()

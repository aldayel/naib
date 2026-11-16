"""DOCX export of an approved memo. The disclaimer is in the footer of every page."""

from __future__ import annotations

import io
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

DISCLAIMER = "مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي"


def all_sections_approved(memo: dict[str, Any]) -> bool:
    sections = memo.get("sections", [])
    return bool(sections) and all(section["status"] == "approved" for section in sections)


def citation_label(source: dict[str, Any]) -> str:
    if source["source_type"] == "law":
        return f"{source['law_name']}، المادة {source['article_number']}"
    return f"القضية رقم {source['case_number']} لعام {source['year_ah']}هـ"


def _rtl(paragraph: Any) -> Any:
    """Mark a paragraph right-to-left and right-aligned."""
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    properties = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    bidi.set(qn("w:val"), "1")
    properties.append(bidi)
    for run in paragraph.runs:
        run_properties = run._r.get_or_add_rPr()
        run_properties.append(OxmlElement("w:rtl"))
    return paragraph


def build_docx(memo: dict[str, Any]) -> bytes:
    """Render the memo. Call only after ``all_sections_approved``."""
    if not all_sections_approved(memo):
        raise ValueError("every section must be approved before export")
    document = Document()
    footer = document.sections[0].footer
    footer.is_linked_to_previous = False
    footer.paragraphs[0].text = DISCLAIMER
    _rtl(footer.paragraphs[0])
    _rtl(document.add_heading("مذكرة", level=0))
    _rtl(document.add_paragraph(DISCLAIMER))
    for section in memo["sections"]:
        _rtl(document.add_heading(section["title"], level=1))
        if section.get("edited_text"):
            _rtl(document.add_paragraph(section["edited_text"]))
            _rtl(document.add_paragraph("(نص معدَّل من المحامي)"))
            continue
        for claim in (section.get("answer") or {}).get("claims", []):
            _rtl(document.add_paragraph(claim["text_ar"]))
            for citation in claim.get("citations", []):
                _rtl(
                    document.add_paragraph(
                        f"[{citation_label(citation['source'])}] «{citation['quote']}»"
                    )
                )
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()

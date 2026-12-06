import re
from pathlib import Path
from typing import Dict, List, Tuple
import fitz  # PyMuPDF
from .classifier import detect_topics


def clean_pdf_page_text(raw_text: str) -> str:
    """Clean extracted PDF page text: repair line-break hyphens and unwrap broken lines."""
    if not raw_text:
        return ""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    # Repair cross-line hyphenation (e.g., "pub-\nlishing" -> "publishing")
    text = re.sub(r"([A-Za-z])-\n([A-Za-z])", r"\1\2", text)
    # Collapse excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Unwrap single newlines inside paragraphs while preserving double newlines
    paragraphs = text.split("\n\n")
    cleaned_paragraphs = []
    for p in paragraphs:
        lines = [line.strip() for line in p.split("\n") if line.strip()]
        if not lines:
            continue
        joined = " ".join(lines)
        joined = re.sub(r"\s{2,}", " ", joined)
        cleaned_paragraphs.append(joined)
    return "\n\n".join(cleaned_paragraphs).strip()


def extract_pdf_pages(pdf_path: Path) -> Tuple[int, List[Dict[str, str]]]:
    """Extract all pages with physical page numbers and detected strategic topics."""
    doc = fitz.open(str(pdf_path))
    pages_data: List[Dict[str, str]] = []
    try:
        total_pages = len(doc)
        for idx in range(total_pages):
            page = doc[idx]
            raw = page.get_text("text") or ""
            cleaned = clean_pdf_page_text(raw)
            topics = detect_topics(cleaned)
            # Also detect segment reporting headers
            low = cleaned.lower()
            if any(k in low for k in ["segment", "business review", "operating segment", "divisional", "业务板块", "分部"]):
                if "SEGMENT_REVIEW" not in topics:
                    topics.insert(0, "SEGMENT_REVIEW")
            pages_data.append(
                {
                    "page_number": idx + 1,
                    "cleaned_text": cleaned,
                    "detected_topics": ",".join(topics),
                }
            )
    finally:
        doc.close()
    return total_pages, pages_data

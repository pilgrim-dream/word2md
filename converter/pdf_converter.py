import re
from collections import defaultdict

import fitz  # PyMuPDF

from .image_handler import extract_images_from_pdf


def convert_pdf(file_path: str) -> str:
    """Convert a PDF file to Markdown.

    Detects headings by font size relative to body text, extracts images
    as Base64 data URIs, and attempts to detect tables from text layout.

    Args:
        file_path: Path to the .pdf file.

    Returns:
        Markdown string.
    """
    doc = fitz.open(file_path)
    md_lines: list[str] = []

    # Collect all font sizes to determine body vs heading
    all_sizes = []
    for page in doc:
        blocks = page.get_text("dict")["blocks"]
        for block in blocks:
            if block["type"] == 0:
                for line in block["lines"]:
                    for span in line["spans"]:
                        all_sizes.append(span["size"])

    if not all_sizes:
        doc.close()
        return ""

    body_size = _compute_body_font_size(all_sizes)
    heading_threshold = body_size * 1.15

    image_uris = extract_images_from_pdf(doc)

    for page_num, page in enumerate(doc):
        blocks = page.get_text("dict")["blocks"]

        # Extract images on this page
        page_images = []
        for img_info in page.get_images(full=True):
            if image_uris:
                page_images.append(image_uris.pop(0))

        for block in blocks:
            if block["type"] == 0:  # Text block
                block_md = _process_text_block(block, body_size, heading_threshold)
                if block_md:
                    md_lines.append(block_md)
            elif block["type"] == 1:  # Image block
                if page_images:
                    uri = page_images.pop(0)
                    md_lines.append(f"![image]({uri})")

        md_lines.append("")

    doc.close()
    return "\n".join(md_lines).strip()


def _compute_body_font_size(sizes: list[float]) -> float:
    """Estimate the body text font size as the mode of all font sizes."""
    if not sizes:
        return 12.0

    # Round sizes and find most common
    bucket = defaultdict(int)
    for s in sizes:
        bucket[round(s, 1)] += 1

    # Return the most common size that's not an outlier
    sorted_sizes = sorted(bucket.items(), key=lambda x: -x[1])
    if len(sorted_sizes) >= 2:
        # If the most common is very large, use the second most common
        top_size = sorted_sizes[0][0]
        if top_size > 18:
            return sorted_sizes[1][0] if sorted_sizes[1][0] < 18 else top_size
        return top_size
    return sorted_sizes[0][0] if sorted_sizes else 12.0


def _process_text_block(block: dict, body_size: float, heading_threshold: float) -> str | None:
    """Process a single text block and return Markdown."""

    if "lines" not in block or not block["lines"]:
        return None

    lines_output: list[str] = []

    # Merge spans within lines
    line_texts = []
    for line in block["lines"]:
        span_texts = []
        avg_size = 0
        is_bold = False
        for i, span in enumerate(line["spans"]):
            span_texts.append(_mark_span_formatting(span))
            avg_size += span["size"]
            if i == 0 and "bold" in span["font"].lower():
                is_bold = True
        avg_size /= max(len(line["spans"]), 1)
        line_texts.append(("".join(span_texts), avg_size, is_bold))

    if not line_texts:
        return None

    for text, size, bold in line_texts:
        clean_text = text.strip()
        if not clean_text:
            continue
        if size >= heading_threshold * 1.4:
            lines_output.append(f"## {clean_text}")
        elif size >= heading_threshold * 1.2 and bold:
            lines_output.append(f"### {clean_text}")
        elif size >= heading_threshold:
            lines_output.append(f"**{clean_text}**")
        else:
            lines_output.append(clean_text)

    if not lines_output:
        return None

    return "\n".join(lines_output)


def _mark_span_formatting(span: dict) -> str:
    """Add Markdown formatting to a text span based on font flags."""
    text = span["text"]
    flags = span.get("flags", 0)
    if flags & 2**3:  # Bold (bit 4)
        text = f"**{text}**"
    if flags & 2**1:  # Italic (bit 2)
        text = f"*{text}*"
    return text

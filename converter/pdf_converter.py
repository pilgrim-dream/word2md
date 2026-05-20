import re
from collections import defaultdict

import fitz  # PyMuPDF

from .image_handler import extract_images_from_pdf


def convert_pdf(file_path: str) -> str:
    """Convert a PDF file to Markdown.

    Detects tables via PyMuPDF's built-in table detection, headings by
    font size relative to body text, and extracts images as Base64 data URIs.
    """
    doc = fitz.open(file_path)
    md_lines: list[str] = []

    all_sizes = _collect_font_sizes(doc)
    if not all_sizes:
        doc.close()
        return ""

    body_size = _compute_body_font_size(all_sizes)
    heading_threshold = body_size * 1.15

    image_uris = extract_images_from_pdf(doc)

    for page in doc:
        # Detect tables on this page
        tables = page.find_tables()
        table_rects = []  # regions that are covered by tables

        md_lines.append("")

        # Convert detected tables
        for table in tables:
            tbl_md = _table_to_markdown(table)
            if tbl_md:
                md_lines.append(tbl_md)
                md_lines.append("")
            table_rects.append(table.bbox)

        # Process image & text blocks, skipping regions inside tables
        blocks = page.get_text("dict")["blocks"]
        page_images = []
        for img_info in page.get_images(full=True):
            if image_uris:
                page_images.append(image_uris.pop(0))

        for block in blocks:
            if block["type"] == 1:  # Image block
                if page_images:
                    uri = page_images.pop(0)
                    md_lines.append(f"![image]({uri})\n")
                continue

            if block["type"] != 0:  # Non-text
                continue

            # Skip blocks that fall inside a detected table region
            block_bbox = block["bbox"]
            if any(_rects_overlap(block_bbox, tb) for tb in table_rects):
                continue

            block_md = _process_text_block(block, body_size, heading_threshold)
            if block_md:
                md_lines.append(block_md)

    doc.close()
    return "\n".join(md_lines).strip()


def _collect_font_sizes(doc: fitz.Document) -> list[float]:
    sizes = []
    for page in doc:
        for block in page.get_text("dict")["blocks"]:
            if block["type"] == 0:
                for line in block["lines"]:
                    for span in line["spans"]:
                        sizes.append(span["size"])
    return sizes


def _rects_overlap(bbox_a, bbox_b) -> bool:
    """Check if two bounding boxes overlap significantly."""
    ax0, ay0, ax1, ay1 = bbox_a
    bx0, by0, bx1, by1 = bbox_b
    overlap_x = max(0, min(ax1, bx1) - max(ax0, bx0))
    overlap_y = max(0, min(ay1, by1) - max(ay0, by0))
    overlap_area = overlap_x * overlap_y
    area_a = (ax1 - ax0) * (ay1 - ay0)
    if area_a <= 0:
        return False
    return overlap_area / area_a > 0.3


def _table_to_markdown(table) -> str | None:
    """Convert a PyMuPDF table object to GitHub-flavored Markdown table."""
    cells = table.extract()
    if not cells:
        return None

    # Clean whitespace / newlines from each cell
    cleaned = []
    for row in cells:
        cleaned_row = [_clean_cell(cell) for cell in row]
        # Skip fully empty rows
        if any(c for c in cleaned_row):
            cleaned.append(cleaned_row)

    if not cleaned:
        return None

    lines = []
    for ri, row in enumerate(cleaned):
        lines.append("| " + " | ".join(row) + " |")
        if ri == 0:
            lines.append("| " + " | ".join("---" for _ in row) + " |")

    return "\n".join(lines)


def _clean_cell(cell) -> str:
    if cell is None:
        return ""
    # Collapse newlines to spaces, replace pipe chars
    text = str(cell).replace("\n", " ").replace("\r", " ").replace("|", "\\|")
    # Collapse multiple spaces
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _compute_body_font_size(sizes: list[float]) -> float:
    if not sizes:
        return 12.0

    bucket = defaultdict(int)
    for s in sizes:
        bucket[round(s, 1)] += 1

    sorted_sizes = sorted(bucket.items(), key=lambda x: -x[1])
    if len(sorted_sizes) >= 2:
        top_size = sorted_sizes[0][0]
        if top_size > 18:
            return sorted_sizes[1][0] if sorted_sizes[1][0] < 18 else top_size
        return top_size
    return sorted_sizes[0][0] if sorted_sizes else 12.0


def _process_text_block(block: dict, body_size: float, heading_threshold: float) -> str | None:
    if "lines" not in block or not block["lines"]:
        return None

    lines_output: list[str] = []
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
    text = span["text"]
    flags = span.get("flags", 0)
    if flags & 2**3:
        text = f"**{text}**"
    if flags & 2**1:
        text = f"*{text}*"
    return text

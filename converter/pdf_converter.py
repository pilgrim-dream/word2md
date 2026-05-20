import re
from collections import defaultdict

import fitz  # PyMuPDF

from .image_handler import extract_images_from_pdf

# Font-size multiplier over body text to consider something a heading
HEADING_SIZE_RATIO = 1.18
# Max words in a line before it can't be a heading
HEADING_MAX_WORDS = 18


def convert_pdf(file_path: str) -> str:
    """Convert a PDF file to Markdown."""
    doc = fitz.open(file_path)
    image_uris = extract_images_from_pdf(doc)
    md_lines: list[str] = []

    for page in doc:
        # ---- 1. Detect tables (conservative validation) ----
        raw_tables = page.find_tables()
        valid_tables = []
        table_rects = []

        for tbl in raw_tables:
            tbl_md, bbox = _validate_and_convert_table(tbl)
            if tbl_md:
                valid_tables.append(tbl_md)
                table_rects.append(bbox)

        # ---- 2. Collect text blocks outside tables ----
        blocks = page.get_text("dict")["blocks"]
        text_blocks = []
        page_images = []
        for img_info in page.get_images(full=True):
            if image_uris:
                page_images.append(image_uris.pop(0))

        for block in blocks:
            if block["type"] == 1:  # Image
                if page_images:
                    text_blocks.append(("img", page_images.pop(0), block["bbox"]))
                continue
            if block["type"] != 0:
                continue
            block_bbox = block["bbox"]
            if any(_rects_overlap(block_bbox, tb) for tb in table_rects):
                continue
            text_blocks.append(("text", block, block_bbox))

        # ---- 3. Compute body font size from non-table text only ----
        all_text_sizes = _collect_block_sizes(text_blocks)
        body_size = _compute_body_font_size(all_text_sizes) if all_text_sizes else 12.0

        # ---- 4. Output page content ----
        md_lines.append("")

        # Identify which blocks to render as headings
        heading_indices = _find_headings(text_blocks, body_size)

        # Render text blocks
        for i, item in enumerate(text_blocks):
            if item[0] == "img":
                md_lines.append(f"![image]({item[1]})\n")
                continue

            _, block, _ = item
            is_heading = i in heading_indices
            block_md = _process_text_block(block, body_size, is_heading)
            if block_md:
                md_lines.append(block_md)

        # Render validated tables
        for tbl_md in valid_tables:
            md_lines.append("")
            md_lines.append(tbl_md)
            md_lines.append("")

    doc.close()
    return "\n".join(md_lines).strip()


# ---------------------------------------------------------------------------
# Table detection & validation
# ---------------------------------------------------------------------------

def _validate_and_convert_table(table) -> tuple[str | None, tuple | None]:
    """Convert a PyMuPDF table to Markdown if it passes validation.

    Returns (markdown_string, bbox) or (None, None) if not a valid table.
    """
    cells = table.extract()
    if not cells:
        return None, None

    # Must have at least 2 rows (header + data) and 2 columns
    if len(cells) < 2 or len(cells[0]) < 2:
        return None, None

    # All rows must have the same column count
    col_count = len(cells[0])
    for row in cells:
        if len(row) != col_count:
            return None, None

    # Clean cells
    cleaned = []
    for row in cells:
        cleaned_row = [_clean_cell(cell) for cell in row]
        if any(c for c in cleaned_row):
            cleaned.append(cleaned_row)

    if len(cleaned) < 2:
        return None, None

    # Reject if most cells are very long (suggests prose, not a table)
    long_cell_count = 0
    total_cell_count = 0
    for row in cleaned:
        for c in row:
            if len(c) > 80:
                long_cell_count += 1
            total_cell_count += 1
    if total_cell_count > 0 and long_cell_count / total_cell_count > 0.4:
        return None, None

    # Build Markdown table
    lines = []
    for ri, row in enumerate(cleaned):
        lines.append("| " + " | ".join(row) + " |")
        if ri == 0:
            lines.append("| " + " | ".join("---" for _ in row) + " |")

    return "\n".join(lines), table.bbox


# ---------------------------------------------------------------------------
# Heading detection
# ---------------------------------------------------------------------------

def _collect_block_sizes(text_blocks: list) -> list[float]:
    """Collect font sizes from non-image blocks."""
    sizes = []
    for kind, block, _ in text_blocks:
        if kind != "text":
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                sizes.append(span["size"])
    return sizes


def _find_headings(text_blocks: list, body_size: float) -> set[int]:
    """Identify which text block indices are headings.

    Uses: font size relative to body text, bold weight, line length, and
    whether the text looks like a heading (short, no trailing punctuation).
    """
    headings = set()
    heading_min_size = body_size * HEADING_SIZE_RATIO

    for i, item in enumerate(text_blocks):
        if item[0] != "text":
            continue
        _, block, _ = item
        lines = block.get("lines", [])
        if not lines:
            continue

        # Merge all spans in the block
        spans = []
        for line in lines:
            spans.extend(line.get("spans", []))

        if not spans:
            continue

        full_text = "".join(s["text"] for s in spans).strip()
        if not full_text:
            continue

        word_count = len(full_text.split())
        avg_size = sum(s["size"] for s in spans) / len(spans)
        max_size = max(s["size"] for s in spans)
        has_bold = any("bold" in s.get("font", "").lower() for s in spans)
        ends_with_punct = full_text.rstrip().endswith((".", "。", ",", "，", ";", "；", ":", "："))

        # Scoring system for heading likelihood
        score = 0

        # Size bonus: significantly larger than body
        if avg_size >= heading_min_size:
            score += 2
        if max_size >= body_size * 1.35:
            score += 2

        # Bold is a strong heading signal
        if has_bold:
            score += 2

        # Headings are usually short
        if word_count <= HEADING_MAX_WORDS:
            score += 1
        if word_count <= 8:
            score += 2

        # Headings rarely end with punctuation
        if not ends_with_punct:
            score += 1

        # Very short text with large font = almost certainly a heading
        if word_count <= 5 and avg_size >= heading_min_size:
            score += 2

        if score >= 5:
            headings.add(i)

    return headings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _rects_overlap(bbox_a, bbox_b) -> bool:
    ax0, ay0, ax1, ay1 = bbox_a
    bx0, by0, bx1, by1 = bbox_b
    overlap_x = max(0, min(ax1, bx1) - max(ax0, bx0))
    overlap_y = max(0, min(ay1, by1) - max(ay0, by0))
    overlap_area = overlap_x * overlap_y
    area_a = (ax1 - ax0) * (ay1 - ay0)
    if area_a <= 0:
        return False
    return overlap_area / area_a > 0.3


def _clean_cell(cell) -> str:
    if cell is None:
        return ""
    text = str(cell).replace("\n", " ").replace("\r", " ").replace("|", "\\|")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _compute_body_font_size(sizes: list[float]) -> float:
    if not sizes:
        return 12.0
    bucket = defaultdict(int)
    for s in sizes:
        bucket[round(s, 1)] += 1
    sorted_sizes = sorted(bucket.items(), key=lambda x: -x[1])
    if len(sorted_sizes) >= 2 and sorted_sizes[0][0] > 18:
        return sorted_sizes[1][0] if sorted_sizes[1][0] < 18 else sorted_sizes[0][0]
    return sorted_sizes[0][0]


def _process_text_block(block: dict, body_size: float, is_heading: bool) -> str | None:
    if "lines" not in block or not block["lines"]:
        return None

    lines_output = []
    line_texts = []
    for line in block["lines"]:
        span_texts = []
        avg_size = 0
        is_bold = False
        for i, span in enumerate(line.get("spans", [])):
            span_texts.append(_mark_span_formatting(span))
            avg_size += span["size"]
            if i == 0 and "bold" in span.get("font", "").lower():
                is_bold = True
        avg_size /= max(len(line.get("spans", [])), 1)
        line_texts.append(("".join(span_texts), avg_size, is_bold))

    if not line_texts:
        return None

    for text, size, bold in line_texts:
        clean_text = text.strip()
        if not clean_text:
            continue
        if is_heading:
            if size >= body_size * 1.4:
                lines_output.append(f"## {clean_text}")
            else:
                lines_output.append(f"### {clean_text}")
        else:
            lines_output.append(clean_text)

    return "\n".join(lines_output) if lines_output else None


def _mark_span_formatting(span: dict) -> str:
    text = span["text"]
    flags = span.get("flags", 0)
    if flags & 2**3:
        text = f"**{text}**"
    if flags & 2**1:
        text = f"*{text}*"
    return text

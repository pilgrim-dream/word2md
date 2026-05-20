import re
from pathlib import Path
from xml.etree import ElementTree

from docx import Document
from docx.oxml.ns import qn
from docx.enum.style import WD_STYLE_TYPE

from .image_handler import extract_images_from_docx


def _extract_hyperlinks(paragraph) -> dict[str, str]:
    """Map run IDs to hyperlink URLs found in a paragraph's XML."""
    links = {}
    nsmap = {
        "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    }
    for hl in paragraph._element.findall(".//w:hyperlink", nsmap):
        url = hl.get(qn("r:id"))
        if url:
            for run_el in hl.findall(".//w:r", nsmap):
                run_id = run_el.get(qn("r:id")) or str(id(run_el))
                links[run_id] = url
    return links


def _run_to_md(run, rels) -> str:
    text = run.text or ""
    if not text.strip():
        return text

    escaped = _escape_md(text)
    result = escaped

    if run.bold:
        result = f"**{result}**"
    if run.italic:
        result = f"*{result}*"
    if run.underline:
        result = f"<u>{result}</u>"

    return result


def _escape_md(text: str) -> str:
    """Escape characters that have special meaning in Markdown."""
    text = text.replace("\\", "\\\\")
    for ch in "`*_{}[]()#+-.!|":
        text = text.replace(ch, f"\\{ch}")
    return re.sub(r"(\d+)\.", r"\1\\.", text)


def _is_code_block(paragraph) -> bool:
    """Detect if a paragraph is a code block based on font name."""
    for run in paragraph.runs:
        font_name = (run.font.name or "").lower()
        if "consolas" in font_name or "courier" in font_name or "monaco" in font_name:
            return True
    return False


def _build_table_md(table) -> str:
    lines = []
    for ri, row in enumerate(table.rows):
        cells = [_cell_text(cell) for cell in row.cells]
        lines.append("| " + " | ".join(cells) + " |")
        if ri == 0:
            lines.append("| " + " | ".join("---" for _ in cells) + " |")
    return "\n".join(lines)


def _cell_text(cell) -> str:
    """Extract plain text from a table cell, collapsing line breaks."""
    return " ".join(p.text.strip() for p in cell.paragraphs if p.text.strip())


def convert_docx(file_path: str, rels_base: str = "") -> str:
    """Convert a .docx file to Markdown.

    Args:
        file_path: Path to the .docx file.
        rels_base: Base path for resolving relative hyperlinks (not used for data URIs).

    Returns:
        Markdown string.
    """
    doc = Document(file_path)
    image_uris = extract_images_from_docx(file_path)
    image_index = 0

    md_lines: list[str] = []
    elements: list = []
    # Flatten body elements (paragraphs, tables) in document order
    body = doc.element.body
    para_idx = 0
    table_idx = 0

    for child in body:
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag == "p":
            if para_idx < len(doc.paragraphs):
                elements.append(("p", doc.paragraphs[para_idx]))
                para_idx += 1
        elif tag == "tbl":
            if table_idx < len(doc.tables):
                elements.append(("tbl", doc.tables[table_idx]))
                table_idx += 1

    for el_type, el in elements:
        if el_type == "tbl":
            md_lines.append("")
            md_lines.append(_build_table_md(el))
            md_lines.append("")
            continue

        para = el
        style_name = para.style.name.lower() if para.style else ""

        # Detect headings
        heading_level = None
        if style_name.startswith("heading") or style_name.startswith("heading "):
            try:
                heading_level = int(style_name.split()[-1])
            except (ValueError, IndexError):
                heading_level = 2
            heading_level = max(1, min(heading_level, 6))
        elif style_name.startswith("title"):
            heading_level = 1

        # Detect list items
        is_list = "list" in style_name or "list" in (para.style.style_id.lower() if para.style and para.style.style_id else "")

        # Detect code block
        code_block = _is_code_block(para)

        # Build inline markdown
        inline_parts = []
        for run in para.runs:
            inline_parts.append(_run_to_md(run, doc.part.rels))

        text = "".join(inline_parts).strip()

        if not text:
            md_lines.append("")
            continue

        if code_block:
            md_lines.append(f"\n```\n{_escape_code_text(para.text)}\n```\n")
        elif heading_level:
            md_lines.append(f"\n{'#' * heading_level} {text}\n")
        elif is_list:
            md_lines.append(f"- {text}")
        else:
            md_lines.append(f"\n{text}\n")

        # Handle inline images in the paragraph
        for run in para.runs:
            drawings = run._element.findall(qn("w:drawing"))
            for _ in drawings:
                # Try to extract image from inline shape
                blip = run._element.findall(".//" + qn("a:blip"))
                for b in blip:
                    r_embed = b.get(qn("r:embed"))
                    if r_embed and image_index < len(image_uris):
                        _, uri = image_uris[image_index]
                        md_lines.append(f"![image]({uri})")
                        image_index += 1
                        break

    return "\n".join(md_lines).strip()


def _escape_code_text(text: str) -> str:
    """Keep code text mostly unescaped but handle edge cases."""
    return text

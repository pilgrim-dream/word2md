import base64
import io
from zipfile import ZipFile
from pathlib import Path

from PIL import Image
import fitz  # PyMuPDF


def pil_to_base64_data_uri(image: Image.Image, fmt: str = "PNG") -> str:
    buf = io.BytesIO()
    image.save(buf, format=fmt)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/{fmt.lower()};base64,{b64}"


def extract_images_from_docx(docx_path: str) -> list[tuple[str, str]]:
    """Extract images from a .docx file (which is a zip).

    Returns list of (content_type, base64_data_uri).
    """
    images = []
    ext_to_fmt = {
        "png": "PNG", "jpeg": "JPEG", "jpg": "JPEG",
        "gif": "GIF", "bmp": "BMP", "tiff": "TIFF", "wmf": "PNG",
    }

    with ZipFile(docx_path) as zf:
        for name in zf.namelist():
            if not name.startswith("word/media/"):
                continue
            ext = Path(name).suffix.lstrip(".").lower()
            if ext not in ext_to_fmt:
                continue
            data = zf.read(name)
            try:
                img = Image.open(io.BytesIO(data))
                if img.mode in ("RGBA", "P", "LA"):
                    img = img.convert("RGBA")
                else:
                    img = img.convert("RGB")
                uri = pil_to_base64_data_uri(img, "PNG")
                images.append((ext, uri))
            except Exception:
                continue

    return images


def extract_images_from_pdf(doc: fitz.Document) -> list[str]:
    """Extract images from a PDF document.

    Returns list of base64 data URIs.
    """
    uris = []
    for page in doc:
        for img_info in page.get_images(full=True):
            xref = img_info[0]
            try:
                base_image = doc.extract_image(xref)
                img_bytes = base_image["image"]
                img = Image.open(io.BytesIO(img_bytes))
                if img.mode in ("RGBA", "P", "LA"):
                    img = img.convert("RGBA")
                else:
                    img = img.convert("RGB")
                uris.append(pil_to_base64_data_uri(img, "PNG"))
            except Exception:
                continue
    return uris

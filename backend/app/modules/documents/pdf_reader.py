from io import BytesIO
from typing import List
from pypdf import PdfReader


def read_pdf(filename: str, content: bytes) -> List[str]:
    """Read embedded PDF text without OCR or AI models, grouped by page."""
    reader = PdfReader(BytesIO(content))
    return [(page.extract_text() or "").strip() for page in reader.pages]
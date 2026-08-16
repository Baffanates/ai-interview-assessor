from pathlib import Path
from pypdf import PdfReader
import docx

def extract_text_from_pdf(file_path: str) -> str:
    
    reader = PdfReader(file_path)
    parts = []
    for page in reader.pages:
        parts.append(page.extract_text() or "")
    return "\n".join(parts).strip()

def extract_text_from_docx(file_path: str) -> str:
   
    document = docx.Document(file_path)
    return "\n".join([p.text for p in document.paragraphs]).strip()

def extract_text(file_path: str) -> str:
    """
    Chooses the correct extractor based on file extension.
    """
    ext = Path(file_path).suffix.lower()
    if ext == ".pdf":
        return extract_text_from_pdf(file_path)
    if ext == ".docx":
        return extract_text_from_docx(file_path)
    raise ValueError("Unsupported file type. Upload a .pdf or .docx")

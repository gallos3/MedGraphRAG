import json
from pathlib import Path
from pypdf import PdfReader

GUIDELINES_DIR = Path(r"C:\MedGraphRAG\backend\cardio_guidelines")
OUTPUT_PATH = Path(r"C:\MedGraphRAG\backend\medical_corpus.jsonl")

def extract_text_from_pdf(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    texts = []
    for page in reader.pages:
        try:
            t = page.extract_text() or ""
        except Exception:
            t = ""
        texts.append(t)
    return "\n".join(texts)

import re

def chunk_text(text: str, max_len: int = 1200, overlap: int = 150) -> list[str]:
    # Split into sentences
    sentences = re.split(r'(?<=[\.;;!])\s+', text)
    chunks = []
    current = ""

    for sent in sentences:
        s = sent.strip()
        if not s:
            continue

        if len(current) + len(s) + 1 <= max_len:
            current += (" " if current else "") + s
        else:
            if current:
                chunks.append(current)
                tail = current[-overlap:]
                current = tail + " " + s
            else:
                current = s

    if current:
        chunks.append(current)
    return chunks

def build_corpus():
    if not GUIDELINES_DIR.exists():
        print(f"Directory {GUIDELINES_DIR} not found. Create it and add PDFs.")
        return

    with OUTPUT_PATH.open("w", encoding="utf-8") as out:
        pdf_files = list(GUIDELINES_DIR.glob("*.pdf"))
        if not pdf_files:
            print(f"No PDFs found in {GUIDELINES_DIR}.")
            return

        for pdf_path in pdf_files:
            print(f"-> Processing {pdf_path.name}...")
            text = extract_text_from_pdf(pdf_path)
            chunks = chunk_text(text, max_len=1000)

            source = pdf_path.stem
            for i, chunk in enumerate(chunks):
                obj = {
                    "id": f"{source}_{i}",
                    "source": source,
                    "text": chunk,
                }
                out.write(json.dumps(obj, ensure_ascii=False) + "\n")

    print(f"✅ Medical corpus ready at {OUTPUT_PATH}.")

if __name__ == "__main__":
    build_corpus()

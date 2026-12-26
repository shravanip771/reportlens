"""Step 1: read the PDFs and cut them into small chunks."""
import json
from pathlib import Path
from pypdf import PdfReader

CHUNK_SIZE = 900   # characters in one chunk
OVERLAP = 150      # repeated characters, so a sentence is not lost at a cut


def split_text(text, size=CHUNK_SIZE, overlap=OVERLAP):
    text = " ".join(text.split())   # remove extra spaces and new lines
    chunks, start = [], 0
    while start < len(text):
        chunks.append(text[start:start + size])
        if start + size >= len(text):
            break
        start += size - overlap
    return chunks


def main():
    pdfs = sorted(Path("data").rglob("*.pdf"))
    if not pdfs:
        raise SystemExit("No PDF found. Put your annual reports in the data folder.")

    all_chunks = []
    for pdf in pdfs:
        reader = PdfReader(pdf)
        for page_number, page in enumerate(reader.pages, start=1):
            for piece in split_text(page.extract_text() or ""):
                all_chunks.append({"text": piece, "report": pdf.stem, "page": page_number})
        print(f"{pdf.name}: {len(reader.pages)} pages read")

    Path("data/chunks.json").write_text(json.dumps(all_chunks), encoding="utf-8")
    print(f"Saved {len(all_chunks)} chunks to data/chunks.json")


if __name__ == "__main__":
    main()

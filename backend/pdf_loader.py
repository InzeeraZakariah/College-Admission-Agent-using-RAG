"""
pdf_loader.py – Load and chunk PDF files from the data directory.
Each chunk carries metadata: source filename, page number, chunk index.
Chunks break on line boundaries so words and table rows are never cut.
"""
import logging
from pathlib import Path
from typing import Any, Dict, List

import pdfplumber

logger = logging.getLogger(__name__)

CHUNK_SIZE = 600      # approx. characters per chunk
CHUNK_OVERLAP = 100   # trailing characters (whole lines) carried into next chunk


def _chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> List[str]:
    """Split text into overlapping chunks, breaking only at line boundaries."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    chunks: List[str] = []
    cur: List[str] = []
    size = 0

    for line in lines:
        if size + len(line) > chunk_size and cur:
            chunks.append("\n".join(cur))
            keep: List[str] = []
            kept = 0
            for l in reversed(cur):          # carry trailing lines as overlap
                if kept + len(l) > overlap:
                    break
                keep.insert(0, l)
                kept += len(l)
            cur, size = keep, kept
        cur.append(line)
        size += len(line)

    if cur:
        chunks.append("\n".join(cur))
    return [c for c in chunks if len(c) > 20]


def load_pdfs(pdf_dir: str) -> List[Dict[str, Any]]:
    """
    Read every PDF in *pdf_dir* and return a flat list of chunk dicts:
        {"text", "source" (filename w/o extension), "page", "chunk_index"}
    """
    pdf_dir_path = Path(pdf_dir)
    if not pdf_dir_path.exists():
        raise FileNotFoundError(f"PDF directory not found: {pdf_dir_path.resolve()}")

    all_chunks: List[Dict[str, Any]] = []
    pdf_files = sorted(pdf_dir_path.glob("*.pdf"))
    if not pdf_files:
        logger.warning("No PDF files found in %s", pdf_dir_path)
        return all_chunks

    for pdf_path in pdf_files:
        source_name = pdf_path.stem
        logger.info("Processing PDF: %s", pdf_path.name)
        file_chunks = 0

        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page_num, page in enumerate(pdf.pages, start=1):
                    page_text = (page.extract_text() or "").strip()
                    if not page_text:
                        logger.warning("%s page %d: no extractable text (scanned?)", pdf_path.name, page_num)
                        continue

                    for chunk_idx, chunk in enumerate(_chunk_text(page_text)):
                        all_chunks.append({
                            "text": chunk,
                            "source": source_name,
                            "page": page_num,
                            "chunk_index": chunk_idx,
                        })
                        file_chunks += 1
        except Exception as exc:
            logger.error("Failed to process %s: %s", pdf_path.name, exc)
            continue

        if file_chunks == 0:
            logger.warning("%s produced 0 chunks – check if it is a scanned PDF.", pdf_path.name)

    logger.info("Total chunks extracted: %d", len(all_chunks))
    return all_chunks

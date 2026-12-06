"""
pdf_loader.py – Load and chunk PDF files from the data directory.
Each chunk carries metadata: source filename, page number, chunk index.
"""
import os
import logging
from pathlib import Path
from typing import List, Dict, Any

import pdfplumber

logger = logging.getLogger(__name__)

# Tune these for college-admission PDFs (medium-density text)
CHUNK_SIZE = 600        # characters per chunk
CHUNK_OVERLAP = 100     # overlap to preserve context across boundaries


def _chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> List[str]:
    """Split text into overlapping character-level chunks."""
    chunks: List[str] = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end].strip())
        start += chunk_size - overlap
    return [c for c in chunks if len(c) > 50]   # discard tiny trailing chunks


def load_pdfs(pdf_dir: str) -> List[Dict[str, Any]]:
    """
    Read every PDF in *pdf_dir* and return a flat list of chunk dicts:
        {
            "text": str,
            "source": str,      # filename without extension
            "page": int,
            "chunk_index": int
        }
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
        source_name = pdf_path.stem          # e.g. "admission", "fees"
        logger.info("Processing PDF: %s", pdf_path.name)

        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page_num, page in enumerate(pdf.pages, start=1):
                    page_text = page.extract_text() or ""
                    page_text = page_text.strip()
                    if not page_text:
                        continue

                    chunks = _chunk_text(page_text)
                    for chunk_idx, chunk in enumerate(chunks):
                        all_chunks.append({
                            "text": chunk,
                            "source": source_name,
                            "page": page_num,
                            "chunk_index": chunk_idx,
                        })

        except Exception as exc:
            logger.error("Failed to process %s: %s", pdf_path.name, exc)

    logger.info("Total chunks extracted: %d", len(all_chunks))
    return all_chunks

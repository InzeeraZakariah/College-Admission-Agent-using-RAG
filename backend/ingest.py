"""
ingest.py – One-shot script to load PDFs and populate ChromaDB.
Run once before starting the API server:
    python ingest.py
"""
import logging
import sys
from pathlib import Path

# Ensure backend package root is on sys.path
sys.path.insert(0, str(Path(__file__).parent))

from config import get_settings
from pdf_loader import load_pdfs
from vector_store import ingest_chunks, collection_is_populated

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)
logger = logging.getLogger(__name__)


def main():
    settings = get_settings()

    if collection_is_populated():
        logger.info(
            "ChromaDB collection '%s' already populated. "
            "Delete the '%s' directory to re-ingest.",
            settings.chroma_collection_name,
            settings.chroma_persist_dir,
        )
        return

    logger.info("Starting PDF ingestion from: %s", settings.pdf_data_dir)
    chunks = load_pdfs(settings.pdf_data_dir)

    if not chunks:
        logger.error("No chunks extracted. Check that PDFs exist in %s", settings.pdf_data_dir)
        sys.exit(1)

    logger.info("Ingesting %d chunks into ChromaDB…", len(chunks))
    ingest_chunks(chunks)
    logger.info("✓ Ingestion complete.")


if __name__ == "__main__":
    main()

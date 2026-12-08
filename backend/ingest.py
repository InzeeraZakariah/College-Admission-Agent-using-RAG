"""
ingest.py – One-shot script to load PDFs and populate ChromaDB.

    python ingest.py            # ingest only if the collection is empty
    python ingest.py --force    # wipe the collection and re-ingest

Stop the uvicorn server first when using --force (both open the same Chroma folder).
"""
import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config import get_settings
from pdf_loader import load_pdfs
from vector_store import collection_is_populated, ingest_chunks, reset_collection

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="wipe and re-ingest")
    args = parser.parse_args()

    settings = get_settings()

    if collection_is_populated() and not args.force:
        logger.info("Collection '%s' already populated. Use --force to rebuild.", settings.chroma_collection_name)
        return

    logger.info("Loading PDFs from: %s", settings.pdf_data_dir)
    chunks = load_pdfs(settings.pdf_data_dir)
    if not chunks:
        logger.error("No chunks extracted. Check that PDFs exist in %s", settings.pdf_data_dir)
        sys.exit(1)

    if args.force:
        reset_collection()

    logger.info("Ingesting %d chunks…", len(chunks))
    ingest_chunks(chunks)
    logger.info("✓ Ingestion complete.")


if __name__ == "__main__":
    main()

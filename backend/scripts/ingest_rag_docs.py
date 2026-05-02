"""
SecureVista v2.3 — RAG Document Ingestion Script
=================================================
Run this script to ingest NPCI/RBI/CERT-In advisory documents into ChromaDB.

Usage:
    cd backend
    python -m scripts.ingest_rag_docs --source_dir ./rag_docs --fraud_type upi

The script:
  1. Reads .txt / .md / .pdf files from source_dir
  2. Chunks them into ~800-char pieces with sliding overlap
  3. Embeds each chunk via NVIDIA NIM embed model
  4. Stores in ChromaDB at CHROMA_PERSIST_DIR
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Iterator

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("ingest_rag_docs")

CHUNK_SIZE    = 800
CHUNK_OVERLAP = 100


def _chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> Iterator[str]:
    """Sliding-window text chunker."""
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunk = text[start:end].strip()
        if len(chunk) >= 50:
            yield chunk
        if end == len(text):
            break
        start += chunk_size - overlap


def _read_file(path: Path) -> str:
    """Read text from .txt, .md, or .pdf (requires pypdf)."""
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="ignore")
    elif suffix == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError:
            logger.warning("pypdf not installed; skipping %s. Install: pip install pypdf", path)
            return ""
    else:
        logger.info("Skipping unsupported file type: %s", path)
        return ""


def ingest_directory(
    source_dir: str,
    fraud_type: str = "general",
    source_label: str = "custom",
    year: str = "2024",
) -> int:
    """
    Ingest all documents from source_dir into ChromaDB.
    Returns number of chunks ingested.
    """
    from pipeline.rag_store import ingest_document

    source_path = Path(source_dir)
    if not source_path.exists():
        logger.error("Source directory not found: %s", source_dir)
        return 0

    files = list(source_path.rglob("*.txt")) + \
            list(source_path.rglob("*.md"))  + \
            list(source_path.rglob("*.pdf"))

    if not files:
        logger.warning("No .txt/.md/.pdf files found in %s", source_dir)
        return 0

    total_chunks = 0
    for file_path in sorted(files):
        logger.info("Processing: %s", file_path)
        text = _read_file(file_path)
        if not text.strip():
            continue

        for i, chunk in enumerate(_chunk_text(text)):
            doc_id = f"{source_label}_{file_path.stem}_{i:04d}"
            ingest_document(
                text=chunk,
                metadata={
                    "source":     source_label,
                    "fraud_type": fraud_type,
                    "year":       year,
                    "file":       file_path.name,
                },
                doc_id=doc_id,
            )
            total_chunks += 1

        logger.info("  Ingested %d chunks from %s", i + 1, file_path.name)

    logger.info("Total chunks ingested: %d", total_chunks)
    return total_chunks


def main():
    parser = argparse.ArgumentParser(description="Ingest RAG advisory docs into ChromaDB")
    parser.add_argument("--source_dir", type=str, default="./rag_docs",
                        help="Directory containing .txt/.md/.pdf advisory files")
    parser.add_argument("--fraud_type", type=str, default="general",
                        choices=["upi", "smishing", "vishing", "phishing_url",
                                 "audio_deepfake", "digital_arrest", "qr_fraud", "general"],
                        help="Fraud category to tag chunks with")
    parser.add_argument("--source", type=str, default="custom",
                        help="Source label (e.g. NPCI, RBI, CERT-In, custom)")
    parser.add_argument("--year", type=str, default="2024")
    args = parser.parse_args()

    # Ensure backend root is in Python path
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    # Load env vars
    from dotenv import load_dotenv
    load_dotenv()

    count = ingest_directory(
        source_dir=args.source_dir,
        fraud_type=args.fraud_type,
        source_label=args.source,
        year=args.year,
    )
    print(f"\n✅ Done. {count} chunks ingested into ChromaDB.")


if __name__ == "__main__":
    main()

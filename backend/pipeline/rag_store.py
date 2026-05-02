"""
SecureVista v2.3 — RAG Advisory Store
=======================================
Additive module: manages a ChromaDB vector store of NPCI / RBI / CERT-In
regulatory advisories. Documents are embedded using NVIDIA NIM and queried
at inference time to ground the Autopilot LLM.

Usage:
    from pipeline.rag_store import query_advisories, ingest_document

    # Ingest a chunk of text
    ingest_document("RBI circular on UPI fraud...", {"source": "RBI", "fraud_type": "upi", "year": "2024"})

    # At inference time
    snippets = query_advisories("UPI collect fraud QR code", top_k=5)
"""

from __future__ import annotations

import logging
import os
from typing import Optional

logger = logging.getLogger("securevista.rag")

CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")
COLLECTION_NAME    = "securevista_advisories"
RAG_TOP_K          = int(os.getenv("RAG_TOP_K", "5"))

_collection = None  # lazy init


# ── Built-in seed advisories (works offline, no ingestion needed for MVP) ──────
SEED_ADVISORIES = [
    {
        "text": "NPCI Advisory: Never share your UPI PIN or OTP with anyone. Banks and NPCI will never ask for your PIN. If you receive a collect request from an unknown VPA, reject it immediately. Report UPI fraud to 1800-120-1740 or cybercrime.gov.in.",
        "metadata": {"source": "NPCI", "fraud_type": "upi", "year": "2024"},
    },
    {
        "text": "RBI Advisory: Be cautious of SMS messages claiming your account will be blocked. RBI never sends SMS asking you to click links to update KYC. Report phishing to phishing@rbi.org.in.",
        "metadata": {"source": "RBI", "fraud_type": "smishing", "year": "2024"},
    },
    {
        "text": "CERT-In Alert: 'Digital Arrest' scam — fraudsters impersonate CBI/ED/Police officers on video calls, claim you are under 'digital arrest'. No such legal concept exists in India. Disconnect immediately, call 1930.",
        "metadata": {"source": "CERT-In", "fraud_type": "digital_arrest", "year": "2024"},
    },
    {
        "text": "NPCI Guideline: QR code scams — scanning a QR code can only debit money from your account, never credit it. Anyone who asks you to scan a QR to receive money is a fraudster.",
        "metadata": {"source": "NPCI", "fraud_type": "qr_fraud", "year": "2023"},
    },
    {
        "text": "RBI Circular: Vishing (voice phishing) — fraudsters call posing as bank employees, ask for OTP/CVV/card number. Legitimate bank employees NEVER ask for these details. Hang up and call your bank's official number.",
        "metadata": {"source": "RBI", "fraud_type": "vishing", "year": "2024"},
    },
    {
        "text": "CERT-In Advisory: AnyDesk / screen-sharing scams — do not install remote access tools at anyone's request. Once installed, fraudsters can control your phone and conduct unauthorized transactions.",
        "metadata": {"source": "CERT-In", "fraud_type": "remote_access", "year": "2024"},
    },
    {
        "text": "NPCI UPI Safety: If you receive a UPI collect request, check the VPA/merchant name carefully. Fraudulent VPAs often mimic legitimate ones (e.g., paytm-support@ybl). Report at https://npci.org.in/fraud-reporting.",
        "metadata": {"source": "NPCI", "fraud_type": "upi", "year": "2024"},
    },
    {
        "text": "RBI Guidelines: Phishing URLs often use lookalike domains (e.g., sbi-secure.com instead of sbi.co.in). Always check URL begins with https:// and matches the official domain. Official RBI site: https://www.rbi.org.in.",
        "metadata": {"source": "RBI", "fraud_type": "phishing_url", "year": "2023"},
    },
    {
        "text": "Cybercrime Helpline: National Cyber Crime Helpline number is 1930. Online complaint portal: https://cybercrime.gov.in. Save these numbers. For financial fraud, report within the golden hour to maximize fund recovery chances.",
        "metadata": {"source": "MHA", "fraud_type": "general", "year": "2024"},
    },
    {
        "text": "NPCI Advisory on Deep Fake Audio: Fraudsters use AI-generated voice clones of relatives claiming emergencies. Verify by calling back on a known number. Do not transfer money based solely on a phone call.",
        "metadata": {"source": "NPCI", "fraud_type": "audio_deepfake", "year": "2025"},
    },
]


def _get_collection():
    """Lazy-initialize ChromaDB collection with seed data."""
    global _collection
    if _collection is not None:
        return _collection

    try:
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        client = chromadb.PersistentClient(
            path=CHROMA_PERSIST_DIR,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        _collection = client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        # Seed if empty
        if _collection.count() == 0:
            logger.info("RAG store empty — seeding with %d built-in advisories.", len(SEED_ADVISORIES))
            _seed_collection(_collection)
        else:
            logger.info("RAG store ready (%d docs).", _collection.count())
        return _collection

    except ImportError:
        logger.warning("chromadb not installed. RAG will use keyword fallback.")
        return None
    except Exception as exc:
        logger.error("ChromaDB init failed: %s", exc)
        return None


def _seed_collection(collection) -> None:
    """Insert built-in seed advisories with simple text-hash IDs."""
    from pipeline.nim_client import embed_text

    ids, embeddings, docs, metas = [], [], [], []
    for i, item in enumerate(SEED_ADVISORIES):
        doc_id = f"seed_{i:03d}"
        emb = embed_text(item["text"])
        ids.append(doc_id)
        embeddings.append(emb)
        docs.append(item["text"])
        metas.append(item["metadata"])

    collection.add(ids=ids, embeddings=embeddings, documents=docs, metadatas=metas)
    logger.info("Seeded %d advisory documents into RAG store.", len(ids))


def ingest_document(text: str, metadata: dict, doc_id: Optional[str] = None) -> str:
    """
    Ingest a single text chunk into the RAG store.

    Args:
        text: Raw text content (512–1024 chars recommended).
        metadata: Dict with keys: source, fraud_type, year, jurisdiction (optional).
        doc_id: Optional stable ID; auto-generated if None.

    Returns:
        The doc_id used.
    """
    from pipeline.nim_client import embed_text
    import hashlib

    if doc_id is None:
        doc_id = "doc_" + hashlib.sha256(text.encode()).hexdigest()[:12]

    col = _get_collection()
    if col is None:
        logger.warning("RAG store unavailable; skipping ingest of %s", doc_id)
        return doc_id

    emb = embed_text(text)
    col.upsert(ids=[doc_id], embeddings=[emb], documents=[text], metadatas=[metadata])
    logger.info("Ingested RAG doc %s (source=%s)", doc_id, metadata.get("source"))
    return doc_id


def query_advisories(query_text: str, fraud_type: Optional[str] = None, top_k: int = RAG_TOP_K) -> list[str]:
    """
    Query the RAG store for top-k relevant advisory snippets.

    Args:
        query_text: The fraud event context to embed and query.
        fraud_type: Optional filter (e.g. 'upi', 'smishing', 'audio_deepfake').
        top_k: Number of results to return.

    Returns:
        List of matching text snippets (empty list on failure).
    """
    from pipeline.nim_client import embed_text

    col = _get_collection()
    if col is None:
        # Keyword fallback — return seed advisories that contain query keywords
        keywords = query_text.lower().split()
        results = []
        for item in SEED_ADVISORIES:
            if any(kw in item["text"].lower() for kw in keywords):
                results.append(item["text"])
                if len(results) >= top_k:
                    break
        return results or [SEED_ADVISORIES[8]["text"]]  # general helpline fallback

    query_emb = embed_text(query_text)
    where_filter = {"fraud_type": {"$eq": fraud_type}} if fraud_type else None

    try:
        results = col.query(
            query_embeddings=[query_emb],
            n_results=min(top_k, max(col.count(), 1)),
            where=where_filter,
            include=["documents"],
        )
        docs = results.get("documents", [[]])[0]
        return docs
    except Exception as exc:
        logger.error("RAG query failed: %s", exc)
        return [SEED_ADVISORIES[8]["text"]]


def rag_store_status() -> dict:
    """Health check — returns collection count and status."""
    col = _get_collection()
    if col is None:
        return {"available": False, "count": 0, "mode": "keyword_fallback"}
    return {"available": True, "count": col.count(), "mode": "chromadb"}

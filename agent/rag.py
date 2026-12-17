import json
import math
import os
import re
from datetime import datetime, timezone
from google import genai
from sqlalchemy.orm import Session
from db.models import Addon, CompetitorDoc, Policy, Product, RagEmbedding


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _cosine_similarity(v1: list[float], v2: list[float]) -> float:
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    norm1 = math.sqrt(sum(a * a for a in v1))
    norm2 = math.sqrt(sum(b * b for b in v2))
    if norm1 == 0.0 or norm2 == 0.0:
        return 0.0
    return dot / (norm1 * norm2)


def _keyword_score(query: str, text: str) -> float:
    q_tokens = set(re.findall(r"[a-z0-9]+", query.lower()))
    t_tokens = set(re.findall(r"[a-z0-9]+", text.lower()))
    if not q_tokens or not t_tokens:
        return 0.0
    overlap = len(q_tokens & t_tokens)
    return overlap / math.sqrt(len(q_tokens) * len(t_tokens))


def embed_text_gemini(text: str) -> list[float] | None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        return None
    model_name = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
    try:
        client = genai.Client(api_key=api_key)
        res = client.models.embed_content(model=model_name, contents=text)
        if res and res.embeddings and len(res.embeddings) > 0:
            return list(res.embeddings[0].values)
    except Exception:
        if model_name != "gemini-embedding-001":
            try:
                res = client.models.embed_content(model="gemini-embedding-001", contents=text)
                if res and res.embeddings and len(res.embeddings) > 0:
                    return list(res.embeddings[0].values)
            except Exception:
                return None
        return None
    return None


def _build_chunks_from_db(db: Session) -> list[dict]:
    chunks = []
    for p in db.query(Product).filter(Product.active.is_(True)).all():
        try:
            feats = ", ".join(json.loads(p.key_features_json))
        except Exception:
            feats = p.key_features_json
        limit_str = f"Max {p.user_limit} users" if p.user_limit else "Unlimited users"
        chunk = (
            f"Product {p.code} ({p.name}): Annual {p.annual_price_inr} INR/user/mo, "
            f"Monthly {p.monthly_price_inr} INR/user/mo (excl. 18% GST). "
            f"{limit_str}. Ideal for: {p.ideal_for}. Features: {feats}."
        )
        chunks.append({"source_type": "product", "source_id": p.id, "chunk_text": chunk})

    for a in db.query(Addon).filter(Addon.active.is_(True)).all():
        chunk = (
            f"Add-on {a.name}: {a.price_inr} INR ({a.billing_unit}). "
            f"Description: {a.description}"
        )
        chunks.append({"source_type": "addon", "source_id": a.id, "chunk_text": chunk})

    for pol in db.query(Policy).all():
        chunk = f"Policy {pol.key}: {pol.value_json}"
        chunks.append({"source_type": "policy", "source_id": pol.id, "chunk_text": chunk})

    for doc in db.query(CompetitorDoc).all():
        chunk = f"Competitor {doc.competitor_name} - {doc.title}: {doc.content}"
        chunks.append({"source_type": "competitor", "source_id": doc.id, "chunk_text": chunk, "doc": doc})

    return chunks


def reindex_knowledge_base(db: Session, compute_embeddings: bool = True) -> int:
    chunks = _build_chunks_from_db(db)
    db.query(RagEmbedding).delete()
    indexed = 0
    for item in chunks:
        emb_vec = None
        if compute_embeddings:
            emb_vec = embed_text_gemini(item["chunk_text"])
        emb_json = json.dumps(emb_vec) if emb_vec else None
        if item["source_type"] == "competitor" and "doc" in item:
            item["doc"].embedding_json = emb_json
        db.add(
            RagEmbedding(
                source_type=item["source_type"],
                source_id=item["source_id"],
                chunk_text=item["chunk_text"],
                embedding_json=emb_json,
                updated_at=utcnow(),
            )
        )
        indexed += 1
    db.commit()
    return indexed


def retrieve_relevant_context(
    db: Session,
    query: str,
    top_k: int = 6,
    use_gemini_embeddings: bool = True,
) -> dict:
    existing = db.query(RagEmbedding).all()
    live_chunks = _build_chunks_from_db(db)

    if len(existing) != len(live_chunks):
        reindex_knowledge_base(db, compute_embeddings=use_gemini_embeddings)
        existing = db.query(RagEmbedding).all()

    query_vec = embed_text_gemini(query) if use_gemini_embeddings else None
    retrieval_mode = "keyword_fallback"

    scored = []
    for row in existing:
        score = 0.0
        if query_vec and row.embedding_json:
            try:
                doc_vec = json.loads(row.embedding_json)
                score = _cosine_similarity(query_vec, doc_vec)
                retrieval_mode = "gemini_embeddings"
            except Exception:
                score = _keyword_score(query, row.chunk_text)
        else:
            score = _keyword_score(query, row.chunk_text)
        scored.append(
            {
                "source_type": row.source_type,
                "source_id": row.source_id,
                "score": round(float(score), 4),
                "text": row.chunk_text,
            }
        )

    scored.sort(key=lambda x: x["score"], reverse=True)
    return {
        "mode": retrieval_mode,
        "chunks": scored[:top_k],
    }

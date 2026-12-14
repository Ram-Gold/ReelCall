import math
from typing import Any

from app.ai import get_embedder, get_reranker
from app.db import get_conn


def _to_confidence_pct(logit: float) -> float:
    clamped = max(-20.0, min(20.0, float(logit)))
    prob = 1.0 / (1.0 + math.exp(-clamped))
    return round(prob * 100.0, 1)


def _extract_score(item: Any) -> float:
    if isinstance(item, (int, float)):
        return float(item)
    return float(getattr(item, "score", 0.0))


def _score_field(reranker: Any, query: str, text: str) -> float:
    if not text.strip():
        return 0.0
    scores = list(reranker.rerank(query=query, documents=[text[:1500]]))
    return _to_confidence_pct(_extract_score(scores[0])) if scores else 0.0


def search_reels(query: str, limit: int = 4, offset: int = 0) -> dict[str, Any]:
    clean_query = query.strip()
    if not clean_query:
        return {"total": 0, "limit": limit, "offset": offset, "has_more": False, "results": []}

    query_vec = list(get_embedder().embed([clean_query]))[0].tolist()

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    r.id::text AS id,
                    r.platform,
                    r.source_url,
                    r.title,
                    r.transcript,
                    r.visual_summary,
                    r.created_at,
                    COALESCE(string_agg(f.ocr_text, ' '), '') AS ocr_text,
                    (ARRAY_AGG(f.image_path ORDER BY f.timestamp_sec ASC))[1] AS preview_image,
                    (1 - (r.embedding <=> %s::vector)) AS vec_sim,
                    ts_rank(r.search_tsv, plainto_tsquery('english', %s)) AS kw_rank
                FROM reels r
                LEFT JOIN reel_frames f ON f.reel_id = r.id
                WHERE r.status = 'ready'
                GROUP BY r.id
                ORDER BY (COALESCE(1 - (r.embedding <=> %s::vector), 0) + COALESCE(ts_rank(r.search_tsv, plainto_tsquery('english', %s)), 0)) DESC
                LIMIT 40
                """,
                (query_vec, clean_query, query_vec, clean_query),
            )
            candidates = cur.fetchall()

    if not candidates:
        return {"total": 0, "limit": limit, "offset": offset, "has_more": False, "results": []}

    reranker = get_reranker()
    combined_docs = [
        "\n".join(
            part
            for part in [c["title"], c["ocr_text"], c["transcript"], c["visual_summary"]]
            if part
        )[:2000]
        or c["title"]
        for c in candidates
    ]
    overall_raw = list(reranker.rerank(query=clean_query, documents=combined_docs))

    scored_results: list[dict[str, Any]] = []
    for idx, cand in enumerate(candidates):
        overall_pct = _to_confidence_pct(_extract_score(overall_raw[idx])) if idx < len(overall_raw) else 0.0
        ocr_pct = _score_field(reranker, clean_query, cand["ocr_text"])
        transcript_pct = _score_field(reranker, clean_query, cand["transcript"])
        visual_pct = _score_field(reranker, clean_query, cand["visual_summary"])

        scored_results.append(
            {
                "id": cand["id"],
                "platform": cand["platform"],
                "source_url": cand["source_url"],
                "title": cand["title"],
                "preview_image": f"/media/{cand['preview_image']}" if cand["preview_image"] else None,
                "confidence": overall_pct,
                "match_breakdown": {
                    "ocr": ocr_pct,
                    "transcript": transcript_pct,
                    "visual": visual_pct,
                },
                "snippets": {
                    "ocr": cand["ocr_text"][:220],
                    "transcript": cand["transcript"][:220],
                    "visual": cand["visual_summary"][:220],
                },
                "created_at": cand["created_at"].isoformat(),
            }
        )

    scored_results.sort(key=lambda item: item["confidence"], reverse=True)
    total = len(scored_results)
    page = scored_results[offset : offset + limit]

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": (offset + limit) < total,
        "results": page,
    }

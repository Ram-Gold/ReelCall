import os
import shutil
import uuid
from pathlib import Path
from typing import Any

import httpx
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.db import get_conn
from app.ingest import detect_platform, process_file_reel, process_url_reel
from app.search import search_reels

MEDIA_DIR = Path(os.getenv("MEDIA_DIR", "/app/media"))
MEDIA_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="ReelCall API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")


class CreateReelRequest(BaseModel):
    url: str


@app.get("/health")
def health_check() -> dict[str, str]:
    """Verify API and PostgreSQL connectivity."""
    try:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                cur.fetchone()
        return {"status": "ok", "db": "connected"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}") from exc


@app.post("/api/reels")
def create_reel_from_url(payload: CreateReelRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
    url = payload.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL is required.")

    reel_id = str(uuid.uuid4())
    platform = detect_platform(url)

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO reels (id, platform, source_url, title, status)
                VALUES (%s, %s, %s, %s, 'analyzing')
                RETURNING id::text AS id, platform, source_url, title, status, created_at
                """,
                (reel_id, platform, url, "Analyzing Reel..."),
            )
            row = cur.fetchone()
        conn.commit()

    background_tasks.add_task(process_url_reel, reel_id, url)
    return row


@app.post("/api/reels/upload")
def create_reel_from_upload(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form("Uploaded Reel"),
) -> dict[str, Any]:
    reel_id = str(uuid.uuid4())
    work_dir = MEDIA_DIR / "tmp" / reel_id
    work_dir.mkdir(parents=True, exist_ok=True)
    dest_path = work_dir / f"{reel_id}.mp4"

    with dest_path.open("wb") as out_file:
        shutil.copyfileobj(file.file, out_file)

    clean_title = (title or file.filename or "Uploaded Reel").strip()[:120]

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO reels (id, platform, source_url, title, status)
                VALUES (%s, 'upload', NULL, %s, 'analyzing')
                RETURNING id::text AS id, platform, source_url, title, status, created_at
                """,
                (reel_id, clean_title),
            )
            row = cur.fetchone()
        conn.commit()

    background_tasks.add_task(process_file_reel, reel_id, dest_path, clean_title)
    return row


@app.get("/api/reels")
def list_reels() -> list[dict[str, Any]]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    r.id::text AS id,
                    r.platform,
                    r.source_url,
                    r.title,
                    r.status,
                    r.error_message,
                    r.created_at,
                    (ARRAY_AGG(f.image_path ORDER BY f.timestamp_sec ASC))[1] AS preview_image
                FROM reels r
                LEFT JOIN reel_frames f ON f.reel_id = r.id
                GROUP BY r.id
                ORDER BY r.created_at DESC
                """
            )
            rows = cur.fetchall()

    for row in rows:
        row["preview_image"] = f"/media/{row['preview_image']}" if row["preview_image"] else None
    return rows


@app.get("/api/reels/{reel_id}")
def get_reel_detail(reel_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text AS id, platform, source_url, title, status, error_message,
                       transcript, visual_summary, ai_summary, created_at
                FROM reels
                WHERE id = %s
                """,
                (reel_id,),
            )
            reel = cur.fetchone()
            if not reel:
                raise HTTPException(status_code=404, detail="Reel not found.")

            cur.execute(
                """
                SELECT id, timestamp_sec, image_path, ocr_text, visual_note
                FROM reel_frames
                WHERE reel_id = %s
                ORDER BY timestamp_sec ASC
                """,
                (reel_id,),
            )
            frames = cur.fetchall()

    for frame in frames:
        frame["image_url"] = f"/media/{frame['image_path']}"
    reel["frames"] = frames
    video_file = MEDIA_DIR / "reels" / reel_id / "video.mp4"
    reel["video_url"] = f"/media/reels/{reel_id}/video.mp4" if video_file.exists() else None
    return reel


@app.post("/api/reels/{reel_id}/summary")
def generate_reel_summary(reel_id: str) -> dict[str, str]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("ALTER TABLE reels ADD COLUMN IF NOT EXISTS ai_summary TEXT;")
            cur.execute(
                """
                SELECT r.title, r.transcript, r.visual_summary, r.ai_summary,
                       COALESCE(string_agg(f.ocr_text, ' | '), '') AS ocr_text
                FROM reels r
                LEFT JOIN reel_frames f ON f.reel_id = r.id
                WHERE r.id = %s
                GROUP BY r.id
                """,
                (reel_id,),
            )
            reel = cur.fetchone()
            if not reel:
                raise HTTPException(status_code=404, detail="Reel not found.")
        conn.commit()

    if reel.get("ai_summary"):
        return {"ai_summary": reel["ai_summary"]}

    context = "\n".join(
        part
        for part in [
            f"Title: {reel['title']}",
            f"On-screen text: {reel['ocr_text']}" if reel["ocr_text"] else "",
            f"Transcript: {reel['transcript']}" if reel["transcript"] else "",
            f"Visuals: {reel['visual_summary']}" if reel["visual_summary"] else "",
        ]
        if part
    )
    prompt = (
        "Summarize what this saved Reel is about and its key takeaway in 2-3 concise sentences:\n\n"
        f"{context[:3500]}"
    )

    summary = ""
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if api_key:
        model = os.getenv("OPENROUTER_TEXT_MODEL", "qwen/qwen2.5-72b-instruct:free")
        try:
            resp = httpx.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "messages": [{"role": "user", "content": prompt}]},
                timeout=25.0,
            )
            if resp.status_code == 200:
                summary = (
                    resp.json()
                    .get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", "")
                    .strip()
                )
        except Exception:
            pass

    if not summary:
        ollama_url = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434")
        ollama_model = os.getenv("OLLAMA_TEXT_MODEL", "qwen2.5:1.5b")
        try:
            resp = httpx.post(
                f"{ollama_url}/api/generate",
                json={"model": ollama_model, "prompt": prompt, "stream": False},
                timeout=25.0,
            )
            if resp.status_code == 200:
                summary = (resp.json().get("response") or "").strip()
        except Exception:
            pass

    if not summary:
        raise HTTPException(
            status_code=503,
            detail="No AI summary provider available. Set OPENROUTER_API_KEY in .env or run a local Ollama text model.",
        )

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE reels SET ai_summary = %s WHERE id = %s", (summary, reel_id))
        conn.commit()

    return {"ai_summary": summary}


@app.get("/api/search")
def search_endpoint(
    q: str = Query(..., min_length=1),
    limit: int = Query(4, ge=1, le=20),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    return search_reels(query=q, limit=limit, offset=offset)


@app.delete("/api/reels/{reel_id}")
def delete_reel(reel_id: str) -> dict[str, str]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM reels WHERE id = %s RETURNING id::text AS id", (reel_id,))
            deleted = cur.fetchone()
            if not deleted:
                raise HTTPException(status_code=404, detail="Reel not found.")
        conn.commit()

    shutil.rmtree(MEDIA_DIR / "reels" / reel_id, ignore_errors=True)
    return {"deleted": reel_id}

import base64
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import httpx

from app.ai import get_embedder, get_ocr, get_whisper
from app.db import get_conn

MEDIA_DIR = Path(os.getenv("MEDIA_DIR", "/app/media"))
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_VISION_MODEL = os.getenv("OPENROUTER_VISION_MODEL", "qwen/qwen2.5-vl-32b-instruct:free")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434")
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL", "moondream")
COOKIES_FILE = MEDIA_DIR / "cookies.txt"


def detect_platform(url: str) -> str:
    lowered = url.lower()
    if "facebook.com" in lowered or "fb.watch" in lowered:
        return "facebook"
    if "instagram.com" in lowered:
        return "instagram"
    if "threads.net" in lowered or "threads.com" in lowered:
        return "threads"
    return "unknown"


def _run(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def _download_with_ytdlp(url: str, work_dir: Path, reel_id: str) -> tuple[Path, str]:
    out_template = str(work_dir / f"{reel_id}.%(ext)s")
    cmd = [
        "yt-dlp",
        "--no-playlist",
        "--impersonate",
        "chrome",
        "--write-info-json",
        "-f",
        "bv*+ba/b",
        "--merge-output-format",
        "mp4",
        "-o",
        out_template,
    ]
    if COOKIES_FILE.exists():
        cmd.extend(["--cookies", str(COOKIES_FILE)])
    cmd.append(url)

    res = _run(cmd, timeout=180)
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "yt-dlp failed").strip()
        raise RuntimeError(err[-400:])

    mp4_candidates = list(work_dir.glob(f"{reel_id}.*"))
    video_files = [p for p in mp4_candidates if p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}]
    if not video_files:
        raise RuntimeError("Download finished but no video file was produced.")

    title = "Saved Reel"
    info_path = work_dir / f"{reel_id}.info.json"
    if info_path.exists():
        try:
            info = json.loads(info_path.read_text(encoding="utf-8"))
            raw_title = (info.get("title") or info.get("description") or "").strip()
            if raw_title:
                title = raw_title[:120]
        except Exception:
            pass

    return video_files[0], title


def _probe_duration(video_path: Path) -> float:
    res = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        timeout=30,
    )
    try:
        return max(1.0, float(res.stdout.strip()))
    except Exception:
        return 10.0


def _extract_scene_frames(video_path: Path, frames_dir: Path) -> list[tuple[float, Path]]:
    frames_dir.mkdir(parents=True, exist_ok=True)
    pattern = str(frames_dir / "frame_%03d.jpg")

    # Dynamic scene-change extraction with no hard frame cap.
    res = _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vf",
            "select='gt(scene,0.15)',showinfo",
            "-vsync",
            "vfr",
            "-q:v",
            "3",
            pattern,
        ],
        timeout=120,
    )

    timestamps = [
        float(m.group(1))
        for m in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", res.stderr or "")
    ]
    saved_files = sorted(frames_dir.glob("frame_*.jpg"))

    # Dynamic fallback for static talking-head Reels: sample every 3 seconds across full duration.
    if len(saved_files) < 2:
        for old in saved_files:
            old.unlink(missing_ok=True)
        fallback_res = _run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(video_path),
                "-vf",
                "fps=1/3,showinfo",
                "-q:v",
                "3",
                pattern,
            ],
            timeout=120,
        )
        timestamps = [
            float(m.group(1))
            for m in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", fallback_res.stderr or "")
        ]
        saved_files = sorted(frames_dir.glob("frame_*.jpg"))

    paired: list[tuple[float, Path]] = []
    for idx, img_path in enumerate(saved_files):
        ts = round(timestamps[idx], 2) if idx < len(timestamps) else float(idx * 3)
        paired.append((ts, img_path))
    return paired


def _transcribe_audio(video_path: Path, work_dir: Path, ocr_hint: str = "") -> str:
    wav_path = work_dir / "audio.wav"
    res = _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            str(wav_path),
        ],
        timeout=60,
    )
    if res.returncode != 0 or not wav_path.exists():
        return ""

    whisper = get_whisper()
    transcribe_kwargs: dict[str, Any] = {
        "beam_size": 5,
        "vad_filter": True,
    }
    if ocr_hint.strip():
        transcribe_kwargs["initial_prompt"] = f"On-screen terms: {ocr_hint[:400]}"

    segments, _ = whisper.transcribe(str(wav_path), **transcribe_kwargs)
    lines: list[str] = []
    for seg in segments:
        text = seg.text.strip()
        if text:
            mins = int(seg.start // 60)
            secs = int(seg.start % 60)
            lines.append(f"[{mins:02d}:{secs:02d}] {text}")
    return "\n".join(lines)


def _describe_frame(img_path: Path) -> str:
    b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
    prompt = "Briefly describe what is shown in this video frame (UI, objects, style, setting) in 1 sentence."

    if OPENROUTER_API_KEY:
        try:
            resp = httpx.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": OPENROUTER_VISION_MODEL,
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                            ],
                        }
                    ],
                },
                timeout=25.0,
            )
            if resp.status_code == 200:
                return (
                    resp.json()
                    .get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", "")
                    .strip()
                )
        except Exception:
            pass

    try:
        resp = httpx.post(
            f"{OLLAMA_URL}/api/generate",
            json={
                "model": OLLAMA_VISION_MODEL,
                "prompt": prompt,
                "images": [b64],
                "stream": False,
            },
            timeout=20.0,
        )
        if resp.status_code == 200:
            return (resp.json().get("response") or "").strip()
    except Exception:
        pass
    return ""


def _analyze_frames(reel_id: str, frame_items: list[tuple[float, Path]]) -> list[dict[str, Any]]:
    ocr_engine = get_ocr()
    analyzed: list[dict[str, Any]] = []

    for idx, (ts, img_path) in enumerate(frame_items):
        ocr_lines: list[str] = []
        try:
            result, _ = ocr_engine(str(img_path))
            if result:
                ocr_lines = [entry[1].strip() for entry in result if entry[1].strip()]
        except Exception:
            pass

        # Run cloud/local vision captioning on up to 3 representative frames.
        visual_note = _describe_frame(img_path) if idx < 3 else ""

        rel_path = f"reels/{reel_id}/{img_path.name}"
        analyzed.append(
            {
                "timestamp_sec": ts,
                "image_path": rel_path,
                "ocr_text": " | ".join(ocr_lines),
                "visual_note": visual_note,
            }
        )
    return analyzed


def _save_analysis(
    reel_id: str,
    title: str,
    transcript: str,
    frames: list[dict[str, Any]],
) -> None:
    all_ocr = "\n".join(f["ocr_text"] for f in frames if f["ocr_text"])
    visual_summary = "\n".join(f["visual_note"] for f in frames if f["visual_note"])
    combined_for_embed = "\n".join(part for part in [title, all_ocr, transcript, visual_summary] if part)

    embedding_vec = [0.0] * 384
    if combined_for_embed.strip():
        embedding_vec = list(get_embedder().embed([combined_for_embed]))[0].tolist()

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE reels
                SET title = %s,
                    status = 'ready',
                    error_message = NULL,
                    transcript = %s,
                    visual_summary = %s,
                    embedding = %s,
                    search_tsv = (
                        setweight(to_tsvector('english', %s), 'A') ||
                        setweight(to_tsvector('english', %s), 'A') ||
                        setweight(to_tsvector('english', %s), 'B') ||
                        setweight(to_tsvector('english', %s), 'C')
                    )
                WHERE id = %s
                """,
                (
                    title,
                    transcript,
                    visual_summary,
                    embedding_vec,
                    title,
                    all_ocr,
                    transcript,
                    visual_summary,
                    reel_id,
                ),
            )
            cur.execute("DELETE FROM reel_frames WHERE reel_id = %s", (reel_id,))
            for frame in frames:
                cur.execute(
                    """
                    INSERT INTO reel_frames (reel_id, timestamp_sec, image_path, ocr_text, visual_note)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        reel_id,
                        frame["timestamp_sec"],
                        frame["image_path"],
                        frame["ocr_text"],
                        frame["visual_note"],
                    ),
                )
        conn.commit()


def _mark_incomplete(reel_id: str, message: str) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE reels SET status = 'incomplete', error_message = %s WHERE id = %s",
                (message[:500], reel_id),
            )
        conn.commit()


def _run_pipeline(reel_id: str, video_path: Path, title: str, work_dir: Path) -> None:
    reel_dir = MEDIA_DIR / "reels" / reel_id
    reel_dir.mkdir(parents=True, exist_ok=True)
    saved_video = reel_dir / "video.mp4"
    if video_path.resolve() != saved_video.resolve():
        shutil.copy2(video_path, saved_video)

    frame_items = _extract_scene_frames(saved_video, reel_dir)
    # Run OCR + frame analysis first so on-screen terms can bias Whisper's transcription.
    frames = _analyze_frames(reel_id, frame_items)
    seen_ocr: list[str] = []
    for f in frames:
        if f["ocr_text"] and f["ocr_text"] not in seen_ocr:
            seen_ocr.append(f["ocr_text"])
    ocr_hint = " ".join(seen_ocr)

    transcript = _transcribe_audio(saved_video, work_dir, ocr_hint=ocr_hint)
    _save_analysis(reel_id, title, transcript, frames)


def process_url_reel(reel_id: str, url: str) -> None:
    work_dir = MEDIA_DIR / "tmp" / reel_id
    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        video_path, title = _download_with_ytdlp(url, work_dir, reel_id)
        _run_pipeline(reel_id, video_path, title, work_dir)
    except Exception as exc:
        _mark_incomplete(reel_id, f"Analysis incomplete: {exc}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def process_file_reel(reel_id: str, video_path: Path, title: str) -> None:
    work_dir = video_path.parent
    try:
        _run_pipeline(reel_id, video_path, title, work_dir)
    except Exception as exc:
        _mark_incomplete(reel_id, f"Analysis incomplete: {exc}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

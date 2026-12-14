# ReelCall

Local-first AI Reel bookmarking and smart search (Facebook, Instagram, Threads, or MP4 upload) running in Docker.

## Stack
- **Frontend:** React + Vite + Tailwind CSS + shadcn/ui + Sonner
- **Backend:** Python + FastAPI + `yt-dlp[curl-cffi]` + `yt-dlp-threads` + `ffmpeg`
- **Local AI:** `faster-whisper` (`small` int8, OCR-guided), `rapidocr-onnxruntime`, `fastembed` (`bge-small-en-v1.5` + `ms-marco-MiniLM-L-6-v2` reranker), and optional OpenRouter `:free` / Ollama for vision & on-demand summaries
- **Database:** PostgreSQL 16 + `pgvector`

## Quick Start
```bash
cp .env.example .env   # Optional: add OPENROUTER_API_KEY
docker compose up --build
```
Open `http://localhost:5173`.

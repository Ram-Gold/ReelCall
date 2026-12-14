# ReelCall

**Save Reels you actually want to find again.**  
ReelCall is a self-hosted, local-first AI bookmark manager for short-form videos (Facebook, Instagram, Threads, or MP4 uploads). Paste a link, let ReelCall extract what was *said*, *shown on screen*, and *visually happening*, and search your saved library by memory—like a half-remembered quote or a UI style—without paying for cloud AI APIs.

---

## Why ReelCall? (The Goal)

Most people save dozens of Reels every week and never look at them again because social apps only let you scroll a flat saved list. ReelCall turns your saved Reels into a **private, searchable knowledge base** you own and run on your own machine in Docker.

---

## What Works Today

* **Save & Watch Offline:** Paste a Facebook, Instagram, or Threads Reel URL (`yt-dlp[curl-cffi]` + `yt-dlp-threads`) or upload an MP4 directly. Videos and scene-change keyframes stay in `./data/media`.
* **Dynamic Scene-Change Keyframes:** `ffmpeg` captures frames whenever the scene changes (`select='gt(scene,0.15)'`) instead of bloating your disk with frame-by-frame captures.
* **OCR-Guided Speech Transcription:** `RapidOCR` reads on-screen text first and feeds those exact spellings into `faster-whisper` (`small`, `int8` CPU) so brand names, app names, and quotes transcribe accurately.
* **Smart Search with Confidence Breakdown:** Hybrid PostgreSQL (`pgvector` + `tsvector`) recall + a fast local `fastembed` Cross-Encoder reranker ranks your Reels from highest to lowest confidence, showing **OCR %**, **Transcript %**, and **Visual %** match scores (with 4+4 preloaded "Show more" results).
* **On-Demand Cached AI Summary:** Click **Summarize Reel** inside any Reel's detail modal to generate and cache a takeaway via OpenRouter (`:free` models) or local Ollama.

---

## Self-Hosting Quick Start

### 1. Clone & Configure
```bash
git clone https://github.com/Ram-Gold/ReelCall.git
cd ReelCall
cp .env.example .env
```
*(Optional)* Add a free `OPENROUTER_API_KEY` in `.env` if you want cloud vision frame descriptions and on-demand AI summaries without loading your local CPU.

### 2. Start with Docker
```bash
docker compose up --build
```
Once running, open:
* **Web UI:** `http://localhost:5173`
* **API Health:** `http://localhost:8000/health`
* **API Docs:** `http://localhost:8000/docs`

### 3. (Optional) Private / Login-Walled Meta Reels
Meta frequently blocks anonymous downloads. If `yt-dlp` hits a login wall on Facebook or Instagram, export your browser cookies to `./data/media/cookies.txt`—ReelCall will pick it up automatically. Otherwise, use the **Upload MP4** button right in the UI.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | React, Vite, Tailwind CSS, shadcn/ui, Sonner |
| **Backend & Worker** | Python, FastAPI, `yt-dlp`, `ffmpeg` |
| **Local AI (CPU, $0)** | `faster-whisper`, `rapidocr-onnxruntime`, `fastembed` (`bge-small-en-v1.5` & `ms-marco-MiniLM-L-6-v2`) |
| **Optional Vision / Summary** | OpenRouter (`:free` models) or local Ollama |
| **Database & Search** | PostgreSQL 16 + `pgvector` + `tsvector` |

---

## Roadmap

* **Semantic Tags:** Auto-tag saved Reels by topic, style, and format for instant filtering.
* **Live Whispering:** Stream live transcription progress into the UI while a Reel is analyzing.
* **Export / Import:** Back up and restore your ReelCall library (metadata + transcripts + media).
* **Image Support:** Save and OCR-index static screenshots, carousels, and design inspiration images alongside Reels.

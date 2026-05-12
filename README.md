# AI Chatbot — Groq + FastAPI + Gradio + PostgreSQL

A Claude-style AI coding assistant that generates code files with a dedicated viewer panel.

---

## Features

- 💬 **Streaming chat** powered by Groq (LLaMA 3.3 70B — free tier)
- 📄 **File artifact cards** — code appears as clickable cards, not raw text
- 🖥 **Right-side code viewer** with syntax highlighting + download
- 🗄 **PostgreSQL** stores sessions, messages, and file content as TEXT
- ⚡ **FastAPI** backend with SSE streaming
- 🎨 **Gradio** two-column UI

---

## Project Structure

```
chatbot/
├── backend/
│   ├── main.py            # FastAPI app + all routes
│   ├── groq_client.py     # Groq SDK wrapper with streaming
│   ├── file_detector.py   # Extracts code blocks from LLM responses
│   ├── database.py        # SQLAlchemy models (Session, Message, FileArtifact)
│   └── schemas.py         # Pydantic request/response models
├── frontend/
│   ├── gradio_app.py      # Gradio two-column UI
│   └── file_detector_ui.py # UI-side placeholder replacement
├── requirements.txt
├── .env.example
└── README.md
```

---

## Why file content is stored as TEXT in the database

- Code files are small (rarely > 50 KB)
- No filesystem dependency — safe on ephemeral free-tier hosts (Railway, Render)
- Instantly queryable and servable via `GET /file/{id}`
- No upload/download complexity — just a TEXT column

---

## Quick Setup

### 1. Clone and install

```bash
git clone <your-repo>
cd chatbot
python -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and fill in:
#   GROQ_API_KEY   → https://console.groq.com (free)
#   DATABASE_URL   → your PostgreSQL connection string
```

### 3. Set up PostgreSQL (free options)

**Local:**
```bash
psql -U postgres -c "CREATE DATABASE chatbot_db;"
# DATABASE_URL=postgresql://postgres:password@localhost:5432/chatbot_db
```

**Supabase (free cloud):**
1. Create project at https://supabase.com
2. Go to Settings → Database → Connection string
3. Use the "URI" format in your .env

**Railway (free cloud):**
1. Create project at https://railway.app
2. Add PostgreSQL plugin
3. Copy the DATABASE_URL from the plugin

Tables are created automatically on first run — no migrations needed.

### 4. Run the backend

```bash
cd backend
uvicorn main:app --reload --port 8000
```

API docs available at: http://localhost:8000/docs

### 5. Run the frontend (new terminal)

```bash
cd frontend
python gradio_app.py
```

UI available at: http://localhost:7860

---

## How it works

### File artifact flow

```
User asks for code
      ↓
FastAPI receives prompt → loads history from DB
      ↓
Groq streams response (LLaMA 3.3 70B)
      ↓
file_detector.py finds fenced code blocks
      ↓
Each code file saved to file_artifacts table (content as TEXT)
      ↓
SSE event: {"type": "file", "id": "...", "filename": "...", "language": "..."}
      ↓
Gradio replaces code block with clickable file card
      ↓
User clicks card → GET /file/{id} → right panel shows code
      ↓
User clicks Download → GET /file/{id}/download → browser saves file
```

### Supported file types

| Language   | Extension | Filename comment example        |
|------------|-----------|----------------------------------|
| Python     | .py       | `# filename: solution.py`        |
| JavaScript | .js       | `// filename: app.js`            |
| HTML       | .html     | `<!-- filename: index.html -->`  |
| Java       | .java     | `// filename: Main.java`         |

---

## API Reference

| Method   | Route                    | Description                         |
|----------|--------------------------|-------------------------------------|
| POST     | `/chat`                  | Stream chat response (SSE)          |
| GET      | `/file/{id}`             | Get file content (JSON)             |
| GET      | `/file/{id}/download`    | Download raw file                   |
| GET      | `/history/{session_id}`  | Get session with all messages       |
| GET      | `/sessions`              | List all sessions                   |
| DELETE   | `/session/{session_id}`  | Delete session + all data           |
| GET      | `/health`                | Health check                        |

---

## Free hosting options

| Service       | Backend (FastAPI) | Database (PostgreSQL) |
|---------------|-------------------|-----------------------|
| Railway       | ✅ Free tier      | ✅ Free tier          |
| Render        | ✅ Free tier      | ✅ Free tier (90 days)|
| Supabase      | —                 | ✅ Free tier          |
| Fly.io        | ✅ Free tier      | —                     |

Recommended: **Railway** — deploy both FastAPI and Postgres in one project.

---

## Extending to more file types

Add entries to `LANGUAGE_MAP` in `backend/file_detector.py`:

```python
LANGUAGE_MAP = {
    ...
    "typescript": ("ts", "script.ts"),
    "cpp":        ("cpp", "main.cpp"),
    "rust":       ("rs", "main.rs"),
}
```

Also add to `SUPPORTED` in `frontend/file_detector_ui.py`.

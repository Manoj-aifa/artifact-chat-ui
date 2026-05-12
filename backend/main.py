"""
main.py - FastAPI backend

Routes:
  POST /chat              - stream a response, detect + save file artifacts
  GET  /file/{file_id}    - return file content (for viewer + download)
  GET  /history/{session} - return full session with all messages
  GET  /sessions          - list all sessions
  DELETE /session/{id}    - delete a session and all its data
"""

import os
import sys
sys.path.insert(0, os.path.dirname(__file__))

from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session as DBSession
import json
from datetime import datetime

from database import get_db, init_db, Session, Message, FileArtifact
from schemas import ChatRequest, SessionOut, SessionListItem, FileContentOut, MessageOut
from groq_client import stream_chat
from file_detector import extract_files

app = FastAPI(title="AI Chatbot API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()
    print("✅ Database tables created / verified")


# ── POST /chat ────────────────────────────────────────────────────────────────

@app.post("/chat")
async def chat(request: ChatRequest, db: DBSession = Depends(get_db)):
    """
    Stream a chat response as Server-Sent Events (SSE).

    SSE event types:
      data: {"type": "text",  "chunk": "..."}          - text chunk while streaming
      data: {"type": "file",  "id": "...", "filename": "...", "language": "..."}
      data: {"type": "done",  "session_id": "..."}      - stream complete
      data: {"type": "error", "message": "..."}         - on failure
    """

    # 1. Get or create session
    session_id = request.session_id
    if session_id:
        session = db.query(Session).filter(Session.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
    else:
        session = Session(title=request.prompt[:60])
        db.add(session)
        db.commit()
        db.refresh(session)
        session_id = session.id

    # 2. Load conversation history for context
    history = [
        {"role": msg.role, "content": msg.content}
        for msg in session.messages
    ]

    # 3. Save user message immediately
    user_msg = Message(session_id=session_id, role="user", content=request.prompt)
    db.add(user_msg)
    db.commit()

    async def event_generator():
        full_response = []

        try:
            # 4. Stream from Groq
            for chunk in stream_chat(request.prompt, history):
                full_response.append(chunk)
                payload = json.dumps({"type": "text", "chunk": chunk})
                yield f"data: {payload}\n\n"

            # 5. Assemble full response
            complete_text = "".join(full_response)

            # 6. Detect and extract file artifacts
            clean_text, extracted_files = extract_files(complete_text)

            # 7. Save assistant message
            assistant_msg = Message(
                session_id=session_id,
                role="assistant",
                content=complete_text   # store original with fenced blocks
            )
            db.add(assistant_msg)
            db.commit()
            db.refresh(assistant_msg)

            # 8. Save each file artifact and emit a FILE event
            for ef in extracted_files:
                artifact = FileArtifact(
                    message_id=assistant_msg.id,
                    filename=ef.filename,
                    language=ef.language,
                    content=ef.content,
                )
                db.add(artifact)
                db.commit()
                db.refresh(artifact)

                file_payload = json.dumps({
                    "type": "file",
                    "id": artifact.id,
                    "filename": artifact.filename,
                    "language": artifact.language,
                })
                yield f"data: {file_payload}\n\n"

            # 9. Done
            done_payload = json.dumps({"type": "done", "session_id": session_id})
            yield f"data: {done_payload}\n\n"

        except Exception as e:
            error_payload = json.dumps({"type": "error", "message": str(e)})
            yield f"data: {error_payload}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
    )


# ── GET /file/{file_id} ───────────────────────────────────────────────────────

@app.get("/file/{file_id}", response_model=FileContentOut)
def get_file(file_id: str, db: DBSession = Depends(get_db)):
    """
    Return file content for the right-side code viewer.
    Gradio fetches this when the user clicks a file card.
    """
    artifact = db.query(FileArtifact).filter(FileArtifact.id == file_id).first()
    if not artifact:
        raise HTTPException(status_code=404, detail="File not found")
    return artifact


@app.get("/file/{file_id}/download")
def download_file(file_id: str, db: DBSession = Depends(get_db)):
    """
    Serve the raw file content with a download header.
    The browser will prompt Save As with the correct filename.
    """
    artifact = db.query(FileArtifact).filter(FileArtifact.id == file_id).first()
    if not artifact:
        raise HTTPException(status_code=404, detail="File not found")

    return StreamingResponse(
        iter([artifact.content]),
        media_type="text/plain",
        headers={
            "Content-Disposition": f'attachment; filename="{artifact.filename}"'
        }
    )


# ── GET /history/{session_id} ─────────────────────────────────────────────────

@app.get("/history/{session_id}", response_model=SessionOut)
def get_history(session_id: str, db: DBSession = Depends(get_db)):
    """Return a full session with all messages and file artifacts."""
    session = db.query(Session).filter(Session.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


# ── GET /sessions ─────────────────────────────────────────────────────────────

@app.get("/sessions", response_model=list[SessionListItem])
def list_sessions(db: DBSession = Depends(get_db)):
    """Return all sessions sorted by most recent first."""
    return db.query(Session).order_by(Session.created_at.desc()).all()


# ── DELETE /session/{session_id} ──────────────────────────────────────────────

@app.delete("/session/{session_id}")
def delete_session(session_id: str, db: DBSession = Depends(get_db)):
    """Delete a session and cascade-delete all its messages and files."""
    session = db.query(Session).filter(Session.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    db.delete(session)
    db.commit()
    return {"status": "deleted", "session_id": session_id}


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}

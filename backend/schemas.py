"""
schemas.py - Pydantic models for FastAPI request/response validation
"""

from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


# ── Request models ────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    prompt: str
    session_id: Optional[str] = None   # if None, backend creates a new session


# ── Response models ───────────────────────────────────────────────────────────

class FileArtifactOut(BaseModel):
    id: str
    filename: str
    language: str
    created_at: datetime

    class Config:
        from_attributes = True


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    created_at: datetime
    files: List[FileArtifactOut] = []

    class Config:
        from_attributes = True


class SessionOut(BaseModel):
    id: str
    title: Optional[str]
    created_at: datetime
    messages: List[MessageOut] = []

    class Config:
        from_attributes = True


class SessionListItem(BaseModel):
    id: str
    title: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class FileContentOut(BaseModel):
    id: str
    filename: str
    language: str
    content: str
    created_at: datetime

    class Config:
        from_attributes = True

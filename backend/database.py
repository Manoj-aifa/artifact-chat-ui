"""
database.py - SQLAlchemy models and DB session factory
Stores: sessions, messages, and file artifacts (content as TEXT)
"""

import os
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import (
    create_engine, Column, String, Text, DateTime,
    ForeignKey, Integer
)
from sqlalchemy.orm import DeclarativeBase, sessionmaker, relationship
from sqlalchemy.dialects.postgresql import UUID
import uuid

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:password@localhost:5432/chatbot_db")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


class Session(Base):
    """
    Represents a conversation session.
    One session = one chat thread with its own history.
    """
    __tablename__ = "sessions"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    messages = relationship("Message", back_populates="session", cascade="all, delete-orphan", order_by="Message.created_at")


class Message(Base):
    """
    A single message in a session (role: 'user' or 'assistant').
    Stores the full text content of each turn.
    """
    __tablename__ = "messages"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String, ForeignKey("sessions.id"), nullable=False)
    role = Column(String(20), nullable=False)   # 'user' or 'assistant'
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("Session", back_populates="messages")
    files = relationship("FileArtifact", back_populates="message", cascade="all, delete-orphan")


class FileArtifact(Base):
    """
    A code file extracted from an assistant message.

    WHY store content as TEXT (not the file itself):
    - Code files are small (rarely > 50KB)
    - No filesystem dependency — works on ephemeral hosts (Railway, Render)
    - Instantly queryable and servable via GET /file/{id}
    - No upload/download complexity

    Supported languages: python, javascript, html, java
    (extendable to any language with a fenced code block)
    """
    __tablename__ = "file_artifacts"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    message_id = Column(String, ForeignKey("messages.id"), nullable=False)
    filename = Column(String(255), nullable=False)   # e.g. "solution.py"
    language = Column(String(50), nullable=False)    # e.g. "python"
    content = Column(Text, nullable=False)           # the actual code as plain text
    created_at = Column(DateTime, default=datetime.utcnow)

    message = relationship("Message", back_populates="files")


def get_db():
    """FastAPI dependency — yields a DB session and closes it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables. Call once on startup."""
    Base.metadata.create_all(bind=engine)

# backend/src/jd_ingestion/database/models/translation.py

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Text,
    DECIMAL,
)
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from datetime import datetime

from .base import Base, JSONBType


class TranslationProject(Base):
    """
    Translation Project - Groups related translation memory entries.

    Organizes translations by project for better management and context.
    """

    __tablename__ = "translation_projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, index=True)
    description = Column(Text, nullable=True)
    source_language = Column(String(10), nullable=False, index=True)
    target_language = Column(String(10), nullable=False, index=True)
    project_type = Column(String(50), default="job_descriptions", nullable=False)
    status = Column(String(20), default="active", nullable=False, index=True)
    created_by = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, onupdate=datetime.utcnow, nullable=True)

    # Relationships
    translations = relationship(
        "TranslationMemory", back_populates="project", cascade="all, delete-orphan"
    )
    creator = relationship("User", foreign_keys=[created_by])


class TranslationMemory(Base):
    """
    Translation Memory - Stores source-target translation pairs with metadata.

    Enables reuse of previously translated content with semantic similarity search.
    """

    __tablename__ = "translation_memory"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(
        Integer,
        ForeignKey("translation_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_text = Column(Text, nullable=False)
    target_text = Column(Text, nullable=False)
    source_language = Column(String(10), nullable=False, index=True)
    target_language = Column(String(10), nullable=False, index=True)
    domain = Column(String(100), nullable=True, index=True)
    subdomain = Column(String(100), nullable=True)
    quality_score: float = Column(DECIMAL(4, 3), nullable=True)  # type: ignore[assignment]
    confidence_score: float = Column(DECIMAL(4, 3), nullable=True)  # type: ignore[assignment]
    usage_count = Column(Integer, default=0, nullable=False)
    last_used = Column(DateTime, nullable=True)
    translation_metadata = Column(JSONBType, nullable=True)
    created_by = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, onupdate=datetime.utcnow, nullable=True)

    # Relationships
    project = relationship("TranslationProject", back_populates="translations")
    embeddings = relationship(
        "TranslationEmbedding",
        back_populates="translation",
        cascade="all, delete-orphan",
    )
    creator = relationship("User", foreign_keys=[created_by])


class TranslationEmbedding(Base):
    """
    Translation Embedding - Stores vector embeddings for semantic similarity search.

    Uses pgvector for efficient similarity matching across translation memory.
    """

    __tablename__ = "translation_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    translation_id = Column(
        Integer,
        ForeignKey("translation_memory.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    embedding = Column(Vector(1536), nullable=False)
    embedding_model = Column(
        String(100), default="text-embedding-ada-002", nullable=False
    )
    text_hash = Column(String(64), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    translation = relationship("TranslationMemory", back_populates="embeddings")

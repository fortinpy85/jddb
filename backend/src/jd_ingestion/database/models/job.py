# backend/src/jd_ingestion/database/models/job.py

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Text,
    Date,
    Float,
)
from sqlalchemy.orm import relationship, synonym
from pgvector.sqlalchemy import Vector
from datetime import datetime

from .base import Base


class JobDescription(Base):
    __tablename__ = "job_descriptions"

    id = Column(Integer, primary_key=True, index=True)
    job_number = Column(String(20), unique=True, index=True, nullable=True)
    title = Column(String(500), nullable=True)
    classification = Column(String(10), nullable=True)
    language = Column(String(2), nullable=True)
    file_path = Column(String(1000), nullable=True)
    raw_content = Column(Text, nullable=True)
    processed_date = Column(DateTime, default=datetime.utcnow, nullable=True)
    file_hash = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True
    )

    # Relationships with CASCADE delete-orphan for proper ORM-level deletion handling
    sections = relationship(
        "JobSection", back_populates="job", cascade="all, delete-orphan"
    )
    chunks = relationship(
        "ContentChunk", back_populates="job", cascade="all, delete-orphan"
    )
    job_metadata = relationship(
        "JobMetadata", back_populates="job", uselist=False, cascade="all, delete-orphan"
    )
    # Synonym for backward compatibility - tests expect 'metadata_entry'
    metadata_entry = synonym("job_metadata")
    quality_metrics = relationship(
        "DataQualityMetrics",
        back_populates="job",
        uselist=False,
        cascade="all, delete-orphan",
    )
    skills = relationship(
        "Skill",
        secondary="job_description_skills",
        back_populates="job_descriptions",
        lazy="selectin",
    )


class JobSection(Base):
    __tablename__ = "job_sections"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(
        Integer, ForeignKey("job_descriptions.id", ondelete="CASCADE"), nullable=False
    )
    section_type = Column(String(50), nullable=True)
    section_content = Column(Text, nullable=True)
    section_order = Column(Integer, nullable=True)

    # Relationships
    job = relationship("JobDescription", back_populates="sections")
    chunks = relationship("ContentChunk", back_populates="section")


class JobMetadata(Base):
    __tablename__ = "job_metadata"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(
        Integer, ForeignKey("job_descriptions.id", ondelete="CASCADE"), nullable=False
    )
    reports_to = Column(String(500), nullable=True)
    department = Column(String(200), nullable=True)
    location = Column(String(200), nullable=True)
    fte_count = Column(Integer, nullable=True)
    salary_budget = Column(Float, nullable=True)  # Use Float for SQLite compatibility
    effective_date = Column(Date, nullable=True)

    # Relationships
    job = relationship("JobDescription", back_populates="job_metadata")


class ContentChunk(Base):
    __tablename__ = "content_chunks"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(
        Integer, ForeignKey("job_descriptions.id", ondelete="CASCADE"), nullable=False
    )
    section_id = Column(
        Integer, ForeignKey("job_sections.id", ondelete="CASCADE"), nullable=True
    )
    chunk_text = Column(Text, nullable=True)
    chunk_index = Column(Integer, nullable=True)
    embedding = Column(Vector(1536), nullable=True)

    # Relationships
    job = relationship("JobDescription", back_populates="chunks")
    section = relationship("JobSection", back_populates="chunks")

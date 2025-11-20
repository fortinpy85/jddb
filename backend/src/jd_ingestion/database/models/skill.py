# backend/src/jd_ingestion/database/models/skill.py

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Text,
    Table,
    Float,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base, JSONBType


# Association table for many-to-many relationship between JobDescription and Skill
job_description_skills = Table(
    "job_description_skills",
    Base.metadata,
    Column("id", Integer, primary_key=True, index=True),
    Column(
        "job_id",
        Integer,
        ForeignKey("job_descriptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "skill_id",
        Integer,
        ForeignKey("skills.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "confidence", Float, nullable=True
    ),  # Confidence score from Lightcast extraction
    Column("created_at", DateTime, default=datetime.utcnow, nullable=False),
)


class Skill(Base):
    """
    Lightcast Skills - Standardized skills from Lightcast Open Skills taxonomy.

    This table stores skills extracted from job descriptions using the Lightcast API.
    Each skill is uniquely identified by its Lightcast ID and can be associated with
    multiple job descriptions through the job_description_skills association table.
    """

    __tablename__ = "skills"

    id = Column(Integer, primary_key=True, index=True)
    lightcast_id = Column(
        String(50), unique=True, index=True, nullable=False
    )  # Lightcast skill ID (e.g., "KS123ABC")
    name = Column(String(500), nullable=False, index=True)  # Skill name
    skill_type = Column(
        String(100), nullable=True, index=True
    )  # Skill type/category from Lightcast
    description = Column(Text, nullable=True)  # Skill description
    category = Column(String(200), nullable=True)  # Additional categorization
    subcategory = Column(String(200), nullable=True)
    skill_metadata = Column(JSONBType, nullable=True)  # Additional Lightcast metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, onupdate=datetime.utcnow, nullable=True)

    # Relationships
    job_descriptions = relationship(
        "JobDescription",
        secondary=job_description_skills,
        back_populates="skills",
        lazy="selectin",
    )

# backend/src/jd_ingestion/database/models/comparison.py

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    DECIMAL,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base, JSONBType


class JobComparison(Base):
    __tablename__ = "job_comparisons"

    id = Column(Integer, primary_key=True, index=True)
    job1_id = Column(
        Integer, ForeignKey("job_descriptions.id", ondelete="CASCADE"), nullable=False
    )
    job2_id = Column(
        Integer, ForeignKey("job_descriptions.id", ondelete="CASCADE"), nullable=False
    )
    comparison_type = Column(String(50), nullable=True)
    similarity_score: float = Column(DECIMAL(4, 3), nullable=True)  # type: ignore[assignment]
    overall_score: float = Column(DECIMAL(4, 3), nullable=True)  # type: ignore[assignment]
    section_scores = Column(JSONBType, nullable=True)
    differences = Column(JSONBType, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    job1 = relationship("JobDescription", foreign_keys=[job1_id])
    job2 = relationship("JobDescription", foreign_keys=[job2_id])

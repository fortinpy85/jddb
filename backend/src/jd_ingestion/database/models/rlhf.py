# backend/src/jd_ingestion/database/models/rlhf.py

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Text,
    Float,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base, JSONBType


class RLHFFeedback(Base):
    """
    RLHF (Reinforcement Learning from Human Feedback) Feedback

    Captures user feedback on AI suggestions to improve model performance.
    Tracks accept/reject decisions, modifications, and user preferences.
    """

    __tablename__ = "rlhf_feedback"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    job_id = Column(
        Integer,
        ForeignKey("job_descriptions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    event_type = Column(
        String(50), nullable=False, index=True
    )  # accept, reject, modify, generate
    original_text = Column(Text, nullable=False)
    suggested_text = Column(Text, nullable=True)
    final_text = Column(Text, nullable=True)
    suggestion_type = Column(
        String(50), nullable=True, index=True
    )  # grammar, style, clarity, bias, compliance
    user_action = Column(
        String(50), nullable=False, index=True
    )  # accepted, rejected, modified
    confidence = Column(Float, nullable=True)  # AI confidence score (0.000-1.000)
    feedback_metadata = Column(
        JSONBType, nullable=True
    )  # Additional context (renamed from 'metadata' to avoid SQLAlchemy reserved name)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)

    # Relationships
    user = relationship("User", foreign_keys=[user_id])
    job = relationship("JobDescription", foreign_keys=[job_id])

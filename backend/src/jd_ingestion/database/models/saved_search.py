# backend/src/jd_ingestion/database/models/saved_search.py

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Text,
)
from datetime import datetime

from .base import Base, JSONBType


class SavedSearch(Base):
    __tablename__ = "saved_searches"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    user_id = Column(String, nullable=True)
    session_id = Column(String, nullable=True)
    search_query = Column(Text, nullable=True)
    search_type = Column(String, default="text", nullable=False)
    search_filters = Column(JSONBType, nullable=True)
    is_public = Column(String, default="private", nullable=False)
    is_favorite = Column(String, default="false", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, onupdate=datetime.utcnow, nullable=True)
    last_used = Column(DateTime, nullable=True)
    use_count = Column(Integer, default=0, nullable=False)
    last_result_count = Column(Integer, nullable=True)
    last_execution_time_ms = Column(Integer, nullable=True)
    search_metadata = Column(JSONBType, nullable=True)

# backend/src/jd_ingestion/database/models/analytics.py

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

from .base import Base, JSONBType


class SearchAnalytics(Base):
    __tablename__ = "search_analytics"

    id = Column(Integer, primary_key=True, index=True)
    search_id = Column(String(100), nullable=True)
    user_id = Column(String(100), nullable=True)
    session_id = Column(String(100), nullable=True)
    ip_address = Column(String(45), nullable=True)
    query_text = Column(Text, nullable=True)
    query_hash = Column(String(64), nullable=True)
    search_type = Column(String(20), nullable=True)
    filters_applied = Column(JSONBType, nullable=True)
    execution_time_ms = Column(Integer, nullable=True)
    total_response_time_ms = Column(Integer, nullable=True)
    embedding_time_ms = Column(Integer, nullable=True)
    total_results = Column(Integer, nullable=True)
    returned_results = Column(Integer, nullable=True)
    has_results = Column(String(10), nullable=True)
    clicked_results = Column(JSONBType, nullable=True)
    result_rankings = Column(JSONBType, nullable=True)
    user_satisfaction = Column(Integer, nullable=True)
    timestamp = Column(DateTime, nullable=True)
    api_version = Column(String(10), nullable=True)
    client_type = Column(String(20), nullable=True)
    error_occurred = Column(String(10), nullable=True)
    error_type = Column(String(50), nullable=True)
    error_message = Column(Text, nullable=True)


class DataQualityMetrics(Base):
    __tablename__ = "data_quality_metrics"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(
        Integer,
        ForeignKey("job_descriptions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    content_completeness_score: float = Column(DECIMAL(4, 3), nullable=True)  # type: ignore[assignment]
    sections_completeness_score: float = Column(DECIMAL(4, 3), nullable=True)  # type: ignore[assignment]
    metadata_completeness_score: float = Column(DECIMAL(4, 3), nullable=True)  # type: ignore[assignment]
    has_structured_fields = Column(String(10), nullable=True)
    has_all_sections = Column(String(10), nullable=True)
    has_embeddings = Column(String(10), nullable=True)
    processing_errors_count = Column(Integer, default=0, nullable=True)
    validation_errors_count = Column(Integer, default=0, nullable=True)
    content_extraction_success = Column(String(10), nullable=True)
    raw_content_length = Column(Integer, nullable=True)
    processed_content_length = Column(Integer, nullable=True)
    sections_extracted_count = Column(Integer, nullable=True)
    chunks_generated_count = Column(Integer, nullable=True)
    language_detection_confidence: float = Column(DECIMAL(4, 3), nullable=True)  # type: ignore[assignment]
    encoding_issues_detected = Column(String(10), nullable=True)
    validation_results = Column(JSONBType, nullable=True)
    quality_flags = Column(JSONBType, nullable=True)
    last_calculated = Column(DateTime, nullable=True)
    calculation_version = Column(String(20), nullable=True)

    # Relationships
    job = relationship("JobDescription", back_populates="quality_metrics")


class UsageAnalytics(Base):
    __tablename__ = "usage_analytics"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, nullable=True)
    session_id = Column(String(100), nullable=True)
    user_id = Column(String(100), nullable=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(500), nullable=True)
    action_type = Column(String(50), nullable=True)
    endpoint = Column(String(200), nullable=True)
    http_method = Column(String(10), nullable=True)
    resource_id = Column(String(100), nullable=True)
    response_time_ms = Column(Integer, nullable=True)
    status_code = Column(Integer, nullable=True)
    search_query = Column(Text, nullable=True)
    search_filters = Column(JSONBType, nullable=True)
    results_count = Column(Integer, nullable=True)
    processing_time_ms = Column(Integer, nullable=True)
    files_processed = Column(Integer, nullable=True)
    request_metadata = Column(JSONBType, nullable=True)


class SystemMetrics(Base):
    __tablename__ = "system_metrics"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, nullable=True)
    metric_type = Column(String(50), nullable=True)
    total_requests = Column(Integer, nullable=True)
    unique_sessions = Column(Integer, nullable=True)
    total_searches = Column(Integer, nullable=True)
    total_uploads = Column(Integer, nullable=True)
    total_exports = Column(Integer, nullable=True)
    avg_response_time_ms = Column(Integer, nullable=True)
    error_rate: float = Column(DECIMAL(5, 4), nullable=True)  # type: ignore[assignment]
    total_ai_requests = Column(Integer, nullable=True)
    total_tokens_used = Column(Integer, nullable=True)
    total_ai_cost_usd: float = Column(DECIMAL(12, 6), nullable=True)  # type: ignore[assignment]
    total_jobs_processed = Column(Integer, nullable=True)
    total_embeddings_generated = Column(Integer, nullable=True)
    storage_size_bytes = Column(Integer, nullable=True)
    avg_data_quality_score: float = Column(DECIMAL(4, 3), nullable=True)  # type: ignore[assignment]
    period_start = Column(DateTime, nullable=True)
    period_end = Column(DateTime, nullable=True)
    detailed_metrics = Column(JSONBType, nullable=True)


class AIUsageTracking(Base):
    __tablename__ = "ai_usage_tracking"

    id = Column(Integer, primary_key=True, index=True)
    request_timestamp = Column(DateTime, nullable=True)
    service_type = Column(String(50), nullable=True)
    operation_type = Column(String(50), nullable=True)
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    cost_usd: float = Column(DECIMAL(10, 6), nullable=True)  # type: ignore[assignment]
    request_id = Column(String(100), nullable=True)
    model_name = Column(String(100), nullable=True)
    success = Column(String(10), nullable=True)
    error_message = Column(Text, nullable=True)
    request_metadata = Column(JSONBType, nullable=True)

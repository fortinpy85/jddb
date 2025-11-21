# backend/src/jd_ingestion/database/models/base.py

from sqlalchemy import JSON
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator


# Type adapter that uses JSONB for PostgreSQL, JSON for other databases (like SQLite)
class JSONBType(TypeDecorator):
    """
    Platform-agnostic JSON/JSONB type.

    Uses JSONB for PostgreSQL for better performance and indexing.
    Falls back to JSON for other databases like SQLite.
    """

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        else:
            return dialect.type_descriptor(JSON())

    def __repr__(self):
        return "JSONB"

    def __str__(self):
        return "JSONB"


class Base(DeclarativeBase):
    pass

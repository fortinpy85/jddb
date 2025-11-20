# backend/src/jd_ingestion/database/models/user.py

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Boolean,
    ForeignKey,
    JSON,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base
from ...auth.security import pwd_context


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    first_name = Column(String, nullable=True)
    last_name = Column(String, nullable=True)
    role = Column(String, default="user", nullable=False)
    department = Column(String, nullable=True)
    security_clearance = Column(String, nullable=True)
    preferred_language = Column(String, default="en", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    last_login = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, onupdate=datetime.utcnow, nullable=True)

    sessions = relationship("UserSession", back_populates="user")
    permissions = relationship("UserPermission", back_populates="user")

    def set_password(self, password: str) -> None:
        """Hash and set the password."""
        # Bcrypt has a maximum password length of 72 bytes
        # Truncate password to ensure it's within bcrypt limits
        if len(password.encode("utf-8")) > 72:
            password = password.encode("utf-8")[:72].decode("utf-8", errors="ignore")
        self.password_hash = pwd_context.hash(password)  # type: ignore[assignment]

    def verify_password(self, password: str) -> bool:
        """Verify a password against the hash."""
        return bool(pwd_context.verify(password, self.password_hash))  # type: ignore[arg-type]

    def update_last_login(self) -> None:
        """Update the last login timestamp."""
        self.last_login = datetime.utcnow()  # type: ignore[assignment]


class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    session_token = Column(String, unique=True, index=True, nullable=False)
    ip_address = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_activity = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="sessions")


class UserPermission(Base):
    __tablename__ = "user_permissions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    resource_type = Column(String, nullable=False)
    resource_id = Column(Integer, nullable=True)
    permission_type = Column(String, nullable=False)
    granted_by = Column(Integer, nullable=True)
    granted_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="permissions")


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        String, nullable=True
    )  # Allow string IDs to match SavedSearch pattern
    session_id = Column(
        String, nullable=True
    )  # Add session_id for session-based preferences
    preference_type = Column(
        String, nullable=False
    )  # Add preference type (ui, search, etc.)
    preference_key = Column(String, nullable=False)
    preference_value = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, onupdate=datetime.utcnow, nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "user_id", "preference_type", "preference_key", name="uq_user_preference"
        ),
    )

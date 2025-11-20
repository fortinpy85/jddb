"""Preference service for user preferences management."""

from typing import Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from datetime import datetime

from ..database.models.user import UserPreference
from ..utils.logging import get_logger

logger = get_logger(__name__)


class PreferenceService:
    """Service for managing user preferences."""

    def __init__(self, db: AsyncSession):
        """Initialize the preference service.

        Args:
            db: Async SQLAlchemy session
        """
        self.db = db

    async def get_user_preferences(
        self,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        preference_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Get user preferences.

        Args:
            user_id: The user ID (optional)
            session_id: The session ID (optional)
            preference_type: Filter by preference type (optional)

        Returns:
            Dictionary of user preferences grouped by type and key
        """
        try:
            # Build query conditions
            conditions = []
            if user_id:
                conditions.append(UserPreference.user_id == str(user_id))
            if session_id:
                conditions.append(UserPreference.session_id == session_id)
            if preference_type:
                conditions.append(UserPreference.preference_type == preference_type)

            # Query preferences
            query = select(UserPreference)
            if conditions:
                query = query.where(and_(*conditions))

            result = await self.db.execute(query)
            preferences = result.scalars().all()

            # Group preferences by type and key
            grouped_prefs: Dict[str, Any] = {}
            for pref in preferences:
                if pref.preference_type not in grouped_prefs:
                    grouped_prefs[pref.preference_type] = {}
                grouped_prefs[pref.preference_type][pref.preference_key] = (
                    pref.preference_value
                )

            logger.info(
                f"Retrieved {len(preferences)} preferences for user_id={user_id}, "
                f"session_id={session_id}, type={preference_type}"
            )
            return grouped_prefs

        except Exception as e:
            logger.error(f"Error getting user preferences: {str(e)}")
            raise

    async def set_user_preference(
        self,
        key: str,
        value: Any,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        preference_type: str = "general",
    ) -> Dict[str, Any]:
        """Set a user preference.

        Args:
            key: Preference key
            value: Preference value
            user_id: The user ID (optional)
            session_id: The session ID (optional)
            preference_type: Type of preference (default: "general")

        Returns:
            Dictionary representing the created/updated preference
        """
        try:
            # Check if preference exists
            query = select(UserPreference).where(
                and_(
                    UserPreference.user_id == user_id,
                    UserPreference.preference_type == preference_type,
                    UserPreference.preference_key == key,
                )
            )
            result = await self.db.execute(query)
            existing_pref = result.scalar_one_or_none()

            if existing_pref:
                # Update existing preference
                existing_pref.preference_value = value  # type: ignore
                existing_pref.updated_at = datetime.utcnow()  # type: ignore
                existing_pref.session_id = session_id  # type: ignore
                await self.db.commit()
                await self.db.refresh(existing_pref)

                logger.info(
                    f"Updated preference: user_id={user_id}, type={preference_type}, key={key}"
                )
                return {
                    "id": existing_pref.id,
                    "user_id": existing_pref.user_id,
                    "session_id": existing_pref.session_id,
                    "preference_type": existing_pref.preference_type,
                    "preference_key": existing_pref.preference_key,
                    "preference_value": existing_pref.preference_value,
                    "created_at": existing_pref.created_at.isoformat()
                    if existing_pref.created_at
                    else None,
                    "updated_at": existing_pref.updated_at.isoformat()
                    if existing_pref.updated_at
                    else None,
                }
            else:
                # Create new preference
                new_pref = UserPreference(
                    user_id=user_id,
                    session_id=session_id,
                    preference_type=preference_type,
                    preference_key=key,
                    preference_value=value,
                )
                self.db.add(new_pref)
                await self.db.commit()
                await self.db.refresh(new_pref)

                logger.info(
                    f"Created preference: user_id={user_id}, type={preference_type}, key={key}"
                )
                return {
                    "id": new_pref.id,
                    "user_id": new_pref.user_id,
                    "session_id": new_pref.session_id,
                    "preference_type": new_pref.preference_type,
                    "preference_key": new_pref.preference_key,
                    "preference_value": new_pref.preference_value,
                    "created_at": new_pref.created_at.isoformat()
                    if new_pref.created_at
                    else None,
                    "updated_at": new_pref.updated_at.isoformat()
                    if new_pref.updated_at
                    else None,
                }

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error setting user preference: {str(e)}")
            raise

    async def update_user_preferences(
        self,
        preferences: Dict[str, Any],
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        preference_type: str = "general",
    ) -> Dict[str, Any]:
        """Update multiple user preferences.

        Args:
            preferences: Dictionary of preferences to update (key: value pairs)
            user_id: The user ID (optional)
            session_id: The session ID (optional)
            preference_type: Type of preference (default: "general")

        Returns:
            Dictionary with update results
        """
        try:
            updated_count = 0
            created_count = 0
            errors = []

            for key, value in preferences.items():
                try:
                    result = await self.set_user_preference(
                        key=key,
                        value=value,
                        user_id=user_id,
                        session_id=session_id,
                        preference_type=preference_type,
                    )
                    if result.get("created_at") == result.get("updated_at"):
                        created_count += 1
                    else:
                        updated_count += 1
                except Exception as e:
                    errors.append({"key": key, "error": str(e)})
                    logger.error(f"Error updating preference {key}: {str(e)}")

            logger.info(
                f"Batch update: {created_count} created, {updated_count} updated, "
                f"{len(errors)} errors"
            )

            return {
                "success": True,
                "created": created_count,
                "updated": updated_count,
                "total": len(preferences),
                "errors": errors,
            }

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error updating user preferences: {str(e)}")
            raise

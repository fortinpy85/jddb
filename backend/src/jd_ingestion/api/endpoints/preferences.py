"""
Session-based User Preferences API.

Provides endpoints for managing user preferences without authentication,
using session IDs for preference storage and retrieval.
"""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from ...database.connection import get_async_session
from ...services.preference_service import PreferenceService
from ...utils.logging import get_logger


async def get_preference_service(
    db: AsyncSession = Depends(get_async_session),
) -> PreferenceService:
    return PreferenceService(db)


logger = get_logger(__name__)

router = APIRouter(prefix="/preferences", tags=["preferences"])


class PreferenceUpdate(BaseModel):
    """Request model for updating a preference."""

    key: str = Field(..., description="Preference key")
    value: Any = Field(..., description="Preference value (any JSON-serializable type)")


class PreferenceResponse(BaseModel):
    """Response model for a single preference."""

    key: str
    value: Any
    updated_at: Optional[str] = None


class PreferencesResponse(BaseModel):
    """Response model for all preferences."""

    preferences: Dict[str, Any]
    session_id: str


def get_session_id(x_session_id: Optional[str] = Header(None)) -> str:
    """
    Extract session ID from header.

    In production, this would validate and create sessions properly.
    For now, we accept any session ID or generate a default.
    """
    return x_session_id or "default-session"


@router.get("", response_model=PreferencesResponse)
async def get_all_preferences(
    session_id: str = Depends(get_session_id),
    preference_service: PreferenceService = Depends(get_preference_service),
):
    """
    Get all preferences for the current session.

    Returns a dictionary of all preference key-value pairs.
    """
    try:
        preferences_list = await preference_service.get_all_preferences(session_id)

        # Convert to dictionary
        preferences_dict = {
            str(pref.preference_key): pref.preference_value for pref in preferences_list
        }

        logger.info(
            f"Retrieved {len(preferences_dict)} preferences for session {session_id}"
        )

        return PreferencesResponse(preferences=preferences_dict, session_id=session_id)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving preferences: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve preferences: {str(e)}"
        )


@router.post("", status_code=200)
async def update_preference(
    preference: PreferenceUpdate,
    session_id: str = Depends(get_session_id),
    preference_service: PreferenceService = Depends(get_preference_service),
):
    """
    Update or create a single preference.

    If the preference exists, it will be updated. Otherwise, a new one is created.
    """
    try:
        await preference_service.update_preference(
            session_id, preference.key, preference.value
        )

        return {
            "message": "Preference updated successfully",
            "key": preference.key,
            "value": preference.value,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating preference: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Failed to update preference: {str(e)}"
        )


@router.post("/bulk", status_code=200)
async def update_preferences_bulk(
    preferences: Dict[str, Any],
    session_id: str = Depends(get_session_id),
    preference_service: PreferenceService = Depends(get_preference_service),
):
    """
    Update multiple preferences at once.

    Accepts a dictionary of key-value pairs and updates/creates all preferences.
    This is more efficient than making individual calls for each preference.
    """
    try:
        result = await preference_service.update_preferences_bulk(
            session_id, preferences
        )

        logger.info(
            f"Bulk update: {result['updated']} updated, {result['created']} created for session {session_id}"
        )

        return {
            "message": "Preferences updated successfully",
            "updated": result["updated"],
            "created": result["created"],
            "total": result["updated"] + result["created"],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in bulk update: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Failed to update preferences: {str(e)}"
        )


@router.get("/{key}", response_model=PreferenceResponse)
async def get_preference(
    key: str,
    session_id: str = Depends(get_session_id),
    preference_service: PreferenceService = Depends(get_preference_service),
):
    """
    Get a specific preference by key.

    Returns 404 if the preference doesn't exist.
    """
    try:
        preference = await preference_service.get_preference(session_id, key)

        if not preference:
            raise HTTPException(status_code=404, detail=f"Preference '{key}' not found")

        return PreferenceResponse(
            key=str(preference.preference_key),
            value=preference.preference_value,
            updated_at=preference.updated_at.isoformat()
            if preference.updated_at
            else None,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving preference: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve preference: {str(e)}"
        )


@router.delete("/{key}", status_code=200)
async def delete_preference(
    key: str,
    session_id: str = Depends(get_session_id),
    preference_service: PreferenceService = Depends(get_preference_service),
):
    """
    Delete a specific preference.

    Returns 404 if the preference doesn't exist.
    """
    try:
        await preference_service.delete_preference(session_id, key)

        logger.info(f"Deleted preference '{key}' for session {session_id}")

        return {"message": f"Preference '{key}' deleted successfully"}

    except HTTPException:
        raise
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting preference: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Failed to delete preference: {str(e)}"
        )


@router.delete("", status_code=200)
async def reset_all_preferences(
    session_id: str = Depends(get_session_id),
    preference_service: PreferenceService = Depends(get_preference_service),
):
    """
    Delete all preferences for the current session.

    This is useful for resetting to defaults.
    """
    try:
        deleted_count = await preference_service.reset_all_preferences(session_id)
        logger.info(f"Reset {deleted_count} preferences for session {session_id}")

        return {
            "message": "All preferences reset successfully",
            "deleted": deleted_count,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error resetting preferences: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Failed to reset preferences: {str(e)}"
        )

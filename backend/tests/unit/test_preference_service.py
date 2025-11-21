"""
Unit tests for PreferenceService.
"""

import pytest
from unittest.mock import AsyncMock, Mock
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from jd_ingestion.services.preference_service import PreferenceService
from jd_ingestion.database.models.user import UserPreference


@pytest.fixture
def mock_db():
    """Mock database session."""
    return AsyncMock(spec=AsyncSession)


@pytest.fixture
def mock_preference():
    """Mock UserPreference instance."""
    pref = Mock(spec=UserPreference)
    pref.id = 1
    pref.user_id = "test-user-123"
    pref.session_id = "test-session-456"
    pref.preference_type = "general"
    pref.preference_key = "theme"
    pref.preference_value = "dark"
    pref.created_at = datetime.utcnow()
    pref.updated_at = datetime.utcnow()
    return pref


class TestPreferenceService:
    """Test PreferenceService."""

    def test_init(self, mock_db):
        """Test service initialization."""
        service = PreferenceService(mock_db)
        assert service.db == mock_db

    async def test_get_user_preferences_with_user_id(self, mock_db, mock_preference):
        """Test getting preferences filtered by user_id."""
        service = PreferenceService(mock_db)

        # Create multiple preferences with different types
        pref1 = Mock(spec=UserPreference)
        pref1.preference_type = "general"
        pref1.preference_key = "theme"
        pref1.preference_value = "dark"

        pref2 = Mock(spec=UserPreference)
        pref2.preference_type = "general"
        pref2.preference_key = "language"
        pref2.preference_value = "en"

        pref3 = Mock(spec=UserPreference)
        pref3.preference_type = "notifications"
        pref3.preference_key = "email_enabled"
        pref3.preference_value = True

        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = [pref1, pref2, pref3]
        mock_db.execute = AsyncMock(return_value=mock_result)

        preferences = await service.get_user_preferences(user_id="test-user")

        # Should be grouped by type
        assert "general" in preferences
        assert "notifications" in preferences
        assert preferences["general"]["theme"] == "dark"
        assert preferences["general"]["language"] == "en"
        assert preferences["notifications"]["email_enabled"] is True

    async def test_get_user_preferences_with_session_id(self, mock_db):
        """Test getting preferences filtered by session_id."""
        service = PreferenceService(mock_db)

        pref = Mock(spec=UserPreference)
        pref.preference_type = "general"
        pref.preference_key = "theme"
        pref.preference_value = "light"

        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = [pref]
        mock_db.execute = AsyncMock(return_value=mock_result)

        preferences = await service.get_user_preferences(session_id="test-session")

        assert "general" in preferences
        assert preferences["general"]["theme"] == "light"

    async def test_get_user_preferences_with_type_filter(self, mock_db):
        """Test getting preferences filtered by preference_type."""
        service = PreferenceService(mock_db)

        pref = Mock(spec=UserPreference)
        pref.preference_type = "notifications"
        pref.preference_key = "email_enabled"
        pref.preference_value = True

        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = [pref]
        mock_db.execute = AsyncMock(return_value=mock_result)

        preferences = await service.get_user_preferences(
            user_id="test-user", preference_type="notifications"
        )

        assert "notifications" in preferences
        assert len(preferences) == 1

    async def test_get_user_preferences_empty(self, mock_db):
        """Test getting preferences when none exist."""
        service = PreferenceService(mock_db)

        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db.execute = AsyncMock(return_value=mock_result)

        preferences = await service.get_user_preferences(user_id="test-user")

        assert preferences == {}

    async def test_get_user_preferences_error(self, mock_db):
        """Test error handling in get_user_preferences."""
        service = PreferenceService(mock_db)

        mock_db.execute = AsyncMock(side_effect=Exception("Database error"))

        with pytest.raises(Exception, match="Database error"):
            await service.get_user_preferences(user_id="test-user")

    async def test_set_user_preference_new(self, mock_db):
        """Test setting a new preference."""
        service = PreferenceService(mock_db)

        # No existing preference
        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=mock_result)

        created_pref = None

        def mock_add(pref):
            nonlocal created_pref
            created_pref = pref
            pref.id = 1
            pref.created_at = datetime.utcnow()
            pref.updated_at = datetime.utcnow()

        mock_db.add = Mock(side_effect=mock_add)
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        result = await service.set_user_preference(
            key="theme",
            value="dark",
            user_id="test-user",
            session_id="test-session",
            preference_type="general",
        )

        assert result is not None
        assert result["preference_key"] == "theme"
        assert result["preference_value"] == "dark"
        assert result["user_id"] == "test-user"
        assert result["preference_type"] == "general"
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()

    async def test_set_user_preference_update_existing(self, mock_db, mock_preference):
        """Test updating an existing preference."""
        service = PreferenceService(mock_db)

        # Existing preference
        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = mock_preference
        mock_db.execute = AsyncMock(return_value=mock_result)
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        result = await service.set_user_preference(
            key="theme",
            value="light",
            user_id="test-user-123",
            preference_type="general",
        )

        assert result is not None
        assert result["preference_value"] == "light"
        assert mock_preference.preference_value == "light"
        mock_db.commit.assert_called_once()

    async def test_set_user_preference_error_rollback(self, mock_db):
        """Test error handling and rollback in set_user_preference."""
        service = PreferenceService(mock_db)

        mock_db.execute = AsyncMock(side_effect=Exception("Database error"))
        mock_db.rollback = AsyncMock()

        with pytest.raises(Exception, match="Database error"):
            await service.set_user_preference(
                key="theme", value="dark", user_id="test-user"
            )

        mock_db.rollback.assert_called_once()

    async def test_update_user_preferences_batch(self, mock_db):
        """Test updating multiple preferences at once."""
        service = PreferenceService(mock_db)

        # Mock set_user_preference to return success
        async def mock_set_preference(**kwargs):
            return {
                "id": 1,
                "user_id": kwargs.get("user_id"),
                "preference_key": kwargs.get("key"),
                "preference_value": kwargs.get("value"),
                "created_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat(),
            }

        service.set_user_preference = AsyncMock(side_effect=mock_set_preference)

        preferences_to_update = {
            "theme": "dark",
            "language": "en",
            "timezone": "UTC",
        }

        result = await service.update_user_preferences(
            preferences=preferences_to_update,
            user_id="test-user",
            preference_type="general",
        )

        assert result["success"] is True
        assert result["total"] == 3
        assert len(result["errors"]) == 0
        assert service.set_user_preference.call_count == 3

    async def test_update_user_preferences_with_errors(self, mock_db):
        """Test batch update with some errors."""
        service = PreferenceService(mock_db)

        call_count = 0

        async def mock_set_preference(**kwargs):
            nonlocal call_count
            call_count += 1
            if kwargs.get("key") == "invalid_key":
                raise Exception("Invalid preference key")
            return {
                "id": 1,
                "user_id": kwargs.get("user_id"),
                "preference_key": kwargs.get("key"),
                "preference_value": kwargs.get("value"),
                "created_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat(),
            }

        service.set_user_preference = AsyncMock(side_effect=mock_set_preference)

        preferences_to_update = {
            "theme": "dark",
            "invalid_key": "bad_value",
            "language": "en",
        }

        result = await service.update_user_preferences(
            preferences=preferences_to_update, user_id="test-user"
        )

        assert result["success"] is True
        assert result["total"] == 3
        assert len(result["errors"]) == 1
        assert result["errors"][0]["key"] == "invalid_key"

    async def test_update_user_preferences_empty(self, mock_db):
        """Test batch update with empty preferences."""
        service = PreferenceService(mock_db)

        result = await service.update_user_preferences(
            preferences={}, user_id="test-user"
        )

        assert result["success"] is True
        assert result["total"] == 0
        assert result["created"] == 0
        assert result["updated"] == 0
        assert len(result["errors"]) == 0

    async def test_update_user_preferences_error(self, mock_db):
        """Test error handling in batch update - errors are captured, not raised."""
        service = PreferenceService(mock_db)

        # Mock set_user_preference to raise an exception
        service.set_user_preference = AsyncMock(
            side_effect=Exception("Database error for key")
        )

        # The method should handle errors gracefully and return them in errors list
        result = await service.update_user_preferences(
            preferences={"theme": "dark", "language": "en"}, user_id="test-user"
        )

        # Should return success=True but with errors recorded
        assert result["success"] is True
        assert result["total"] == 2
        assert len(result["errors"]) == 2
        assert all("Database error" in str(err["error"]) for err in result["errors"])

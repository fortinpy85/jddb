"""
Unit tests for SavedSearchService.
"""

import pytest
from unittest.mock import AsyncMock, Mock
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from jd_ingestion.services.saved_search_service import SavedSearchService
from jd_ingestion.database.models.saved_search import SavedSearch


@pytest.fixture
def mock_db():
    """Mock database session."""
    return AsyncMock(spec=AsyncSession)


@pytest.fixture
def mock_saved_search():
    """Mock SavedSearch instance."""
    search = Mock(spec=SavedSearch)
    search.id = 1
    search.name = "Test Search"
    search.description = "A test search"
    search.user_id = "test-user-123"
    search.session_id = "test-session-456"
    search.search_query = "software engineer"
    search.search_type = "text"
    search.search_filters = {"location": "Ottawa"}
    search.is_public = "private"
    search.is_favorite = "false"
    search.search_metadata = {"source": "manual"}
    search.created_at = datetime.utcnow()
    search.updated_at = datetime.utcnow()
    search.last_used = None
    search.use_count = 0
    search.last_result_count = None
    search.last_execution_time_ms = None
    return search


class TestSavedSearchService:
    """Test SavedSearchService."""

    def test_init(self, mock_db):
        """Test service initialization."""
        service = SavedSearchService(mock_db)
        assert service.db == mock_db

    def test_search_to_dict(self, mock_saved_search):
        """Test _search_to_dict helper method."""
        service = SavedSearchService(Mock())
        result = service._search_to_dict(mock_saved_search)

        assert result["id"] == 1
        assert result["name"] == "Test Search"
        assert result["description"] == "A test search"
        assert result["user_id"] == "test-user-123"
        assert result["search_query"] == "software engineer"
        assert result["search_type"] == "text"
        assert result["search_filters"] == {"location": "Ottawa"}
        assert result["is_public"] == "private"
        assert result["is_favorite"] == "false"
        assert result["search_metadata"] == {"source": "manual"}
        assert result["use_count"] == 0

    async def test_create_saved_search_success(self, mock_db):
        """Test creating a new saved search."""
        service = SavedSearchService(mock_db)

        created_search = None

        def mock_add(search):
            nonlocal created_search
            created_search = search
            search.id = 1
            search.created_at = datetime.utcnow()
            search.updated_at = datetime.utcnow()

        mock_db.add = Mock(side_effect=mock_add)
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        result = await service.create_saved_search(
            name="My Search",
            search_query="python developer",
            user_id="user-123",
            session_id="session-456",
            description="Search for Python devs",
            search_type="text",
            search_filters={"experience": "5+"},
            is_public="public",
            is_favorite="true",
            search_metadata={"tags": ["backend"]},
        )

        assert result is not None
        assert result["name"] == "My Search"
        assert result["search_query"] == "python developer"
        assert result["user_id"] == "user-123"
        assert result["search_type"] == "text"
        assert result["is_public"] == "public"
        assert result["is_favorite"] == "true"
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()

    async def test_create_saved_search_minimal_params(self, mock_db):
        """Test creating saved search with only required parameters."""
        service = SavedSearchService(mock_db)

        created_search = None

        def mock_add(search):
            nonlocal created_search
            created_search = search
            search.id = 1

        mock_db.add = Mock(side_effect=mock_add)
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        result = await service.create_saved_search(
            name="Simple Search", search_query="test query"
        )

        assert result is not None
        assert result["name"] == "Simple Search"
        assert result["search_query"] == "test query"

    async def test_create_saved_search_error_rollback(self, mock_db):
        """Test error handling and rollback in create_saved_search."""
        service = SavedSearchService(mock_db)

        mock_db.add = Mock()
        mock_db.commit = AsyncMock(side_effect=Exception("Database error"))
        mock_db.rollback = AsyncMock()

        with pytest.raises(Exception, match="Database error"):
            await service.create_saved_search(
                name="Test", search_query="query", user_id="user-123"
            )

        mock_db.rollback.assert_called_once()

    async def test_list_saved_searches_by_user(self, mock_db, mock_saved_search):
        """Test listing searches filtered by user_id."""
        service = SavedSearchService(mock_db)

        # Mock count query
        mock_count_result = Mock()
        mock_count_result.scalar.return_value = 1

        # Mock data query
        mock_data_result = Mock()
        mock_data_result.scalars.return_value.all.return_value = [mock_saved_search]

        mock_db.execute = AsyncMock(side_effect=[mock_count_result, mock_data_result])

        searches, total_count = await service.list_saved_searches(user_id="test-user")

        assert len(searches) == 1
        assert total_count == 1
        assert searches[0]["name"] == "Test Search"

    async def test_list_saved_searches_with_public(self, mock_db, mock_saved_search):
        """Test listing searches including public ones."""
        service = SavedSearchService(mock_db)

        mock_count_result = Mock()
        mock_count_result.scalar.return_value = 1

        mock_data_result = Mock()
        mock_data_result.scalars.return_value.all.return_value = [mock_saved_search]

        mock_db.execute = AsyncMock(side_effect=[mock_count_result, mock_data_result])

        searches, total_count = await service.list_saved_searches(
            user_id="test-user", include_public=True
        )

        assert len(searches) == 1
        assert total_count == 1

    async def test_list_saved_searches_favorites_only(self, mock_db):
        """Test listing only favorite searches."""
        service = SavedSearchService(mock_db)

        favorite_search = Mock(spec=SavedSearch)
        favorite_search.id = 1
        favorite_search.name = "Favorite Search"
        favorite_search.is_favorite = "true"
        favorite_search.created_at = datetime.utcnow()
        favorite_search.updated_at = datetime.utcnow()
        favorite_search.last_used = None
        favorite_search.use_count = 0
        favorite_search.user_id = "test-user"
        favorite_search.session_id = None
        favorite_search.search_query = "test"
        favorite_search.search_type = "text"
        favorite_search.search_filters = None
        favorite_search.is_public = "private"
        favorite_search.search_metadata = None
        favorite_search.description = None
        favorite_search.last_result_count = None
        favorite_search.last_execution_time_ms = None

        mock_count_result = Mock()
        mock_count_result.scalar.return_value = 1

        mock_data_result = Mock()
        mock_data_result.scalars.return_value.all.return_value = [favorite_search]

        mock_db.execute = AsyncMock(side_effect=[mock_count_result, mock_data_result])

        searches, total_count = await service.list_saved_searches(
            user_id="test-user", favorites_only=True
        )

        assert len(searches) == 1
        assert searches[0]["is_favorite"] == "true"

    async def test_list_saved_searches_with_type_filter(
        self, mock_db, mock_saved_search
    ):
        """Test listing searches filtered by search_type."""
        service = SavedSearchService(mock_db)

        mock_count_result = Mock()
        mock_count_result.scalar.return_value = 1

        mock_data_result = Mock()
        mock_data_result.scalars.return_value.all.return_value = [mock_saved_search]

        mock_db.execute = AsyncMock(side_effect=[mock_count_result, mock_data_result])

        searches, total_count = await service.list_saved_searches(
            user_id="test-user", search_type="text"
        )

        assert len(searches) == 1
        assert searches[0]["search_type"] == "text"

    async def test_list_saved_searches_pagination(self, mock_db, mock_saved_search):
        """Test pagination parameters."""
        service = SavedSearchService(mock_db)

        mock_count_result = Mock()
        mock_count_result.scalar.return_value = 10

        mock_data_result = Mock()
        mock_data_result.scalars.return_value.all.return_value = [mock_saved_search]

        mock_db.execute = AsyncMock(side_effect=[mock_count_result, mock_data_result])

        searches, total_count = await service.list_saved_searches(
            user_id="test-user", skip=5, limit=5
        )

        assert len(searches) == 1
        assert total_count == 10

    async def test_list_saved_searches_empty(self, mock_db):
        """Test listing when no searches exist."""
        service = SavedSearchService(mock_db)

        mock_count_result = Mock()
        mock_count_result.scalar.return_value = 0

        mock_data_result = Mock()
        mock_data_result.scalars.return_value.all.return_value = []

        mock_db.execute = AsyncMock(side_effect=[mock_count_result, mock_data_result])

        searches, total_count = await service.list_saved_searches(user_id="test-user")

        assert len(searches) == 0
        assert total_count == 0

    async def test_list_saved_searches_error(self, mock_db):
        """Test error handling in list_saved_searches."""
        service = SavedSearchService(mock_db)

        mock_db.execute = AsyncMock(side_effect=Exception("Database error"))

        with pytest.raises(Exception, match="Database error"):
            await service.list_saved_searches(user_id="test-user")

    async def test_get_saved_search_success(self, mock_db, mock_saved_search):
        """Test getting a saved search by ID."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = mock_saved_search
        mock_db.execute = AsyncMock(return_value=mock_result)

        result = await service.get_saved_search(search_id=1)

        assert result is not None
        assert result["id"] == 1
        assert result["name"] == "Test Search"

    async def test_get_saved_search_not_found(self, mock_db):
        """Test getting a non-existent saved search."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=mock_result)

        result = await service.get_saved_search(search_id=999)

        assert result is None

    async def test_get_saved_search_error(self, mock_db):
        """Test error handling in get_saved_search."""
        service = SavedSearchService(mock_db)

        mock_db.execute = AsyncMock(side_effect=Exception("Database error"))

        with pytest.raises(Exception, match="Database error"):
            await service.get_saved_search(search_id=1)

    async def test_update_saved_search_success(self, mock_db, mock_saved_search):
        """Test updating a saved search."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = mock_saved_search
        mock_db.execute = AsyncMock(return_value=mock_result)
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        result = await service.update_saved_search(
            search_id=1,
            name="Updated Search",
            description="Updated description",
            is_favorite="true",
        )

        assert result is not None
        assert mock_saved_search.name == "Updated Search"
        assert mock_saved_search.description == "Updated description"
        assert mock_saved_search.is_favorite == "true"
        mock_db.commit.assert_called_once()

    async def test_update_saved_search_not_found(self, mock_db):
        """Test updating a non-existent saved search."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=mock_result)

        result = await service.update_saved_search(search_id=999, name="Updated")

        assert result is None

    async def test_update_saved_search_error_rollback(self, mock_db, mock_saved_search):
        """Test error handling and rollback in update_saved_search."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = mock_saved_search
        mock_db.execute = AsyncMock(return_value=mock_result)
        mock_db.commit = AsyncMock(side_effect=Exception("Database error"))
        mock_db.rollback = AsyncMock()

        with pytest.raises(Exception, match="Database error"):
            await service.update_saved_search(search_id=1, name="Updated")

        mock_db.rollback.assert_called_once()

    async def test_delete_saved_search_success(self, mock_db, mock_saved_search):
        """Test deleting a saved search."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = mock_saved_search
        mock_db.execute = AsyncMock(return_value=mock_result)
        mock_db.delete = AsyncMock()
        mock_db.commit = AsyncMock()

        result = await service.delete_saved_search(search_id=1)

        assert result is not None
        assert result["id"] == 1
        mock_db.delete.assert_called_once_with(mock_saved_search)
        mock_db.commit.assert_called_once()

    async def test_delete_saved_search_not_found(self, mock_db):
        """Test deleting a non-existent saved search."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=mock_result)

        result = await service.delete_saved_search(search_id=999)

        assert result is None

    async def test_delete_saved_search_error_rollback(self, mock_db, mock_saved_search):
        """Test error handling and rollback in delete_saved_search."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = mock_saved_search
        mock_db.execute = AsyncMock(return_value=mock_result)
        mock_db.delete = AsyncMock(side_effect=Exception("Database error"))
        mock_db.rollback = AsyncMock()

        with pytest.raises(Exception, match="Database error"):
            await service.delete_saved_search(search_id=1)

        mock_db.rollback.assert_called_once()

    async def test_execute_saved_search_success(self, mock_db, mock_saved_search):
        """Test executing a saved search with stats update."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = mock_saved_search
        mock_db.execute = AsyncMock(return_value=mock_result)
        mock_db.commit = AsyncMock()

        result = await service.execute_saved_search(search_id=1, update_stats=True)

        assert result is not None
        assert result["search_id"] == 1
        assert result["name"] == "Test Search"
        assert result["search_query"] == "software engineer"
        assert result["search_type"] == "text"
        assert mock_saved_search.use_count == 1
        mock_db.commit.assert_called_once()

    async def test_execute_saved_search_without_stats_update(
        self, mock_db, mock_saved_search
    ):
        """Test executing a saved search without updating stats."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = mock_saved_search
        mock_db.execute = AsyncMock(return_value=mock_result)

        result = await service.execute_saved_search(search_id=1, update_stats=False)

        assert result is not None
        assert result["search_id"] == 1
        # use_count should remain 0 since update_stats=False
        assert mock_saved_search.use_count == 0

    async def test_execute_saved_search_not_found(self, mock_db):
        """Test executing a non-existent saved search."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=mock_result)

        result = await service.execute_saved_search(search_id=999)

        assert "error" in result
        assert result["error"] == "Saved search not found"

    async def test_execute_saved_search_error_rollback(
        self, mock_db, mock_saved_search
    ):
        """Test error handling and rollback in execute_saved_search."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = mock_saved_search
        mock_db.execute = AsyncMock(return_value=mock_result)
        mock_db.commit = AsyncMock(side_effect=Exception("Database error"))
        mock_db.rollback = AsyncMock()

        with pytest.raises(Exception, match="Database error"):
            await service.execute_saved_search(search_id=1)

        mock_db.rollback.assert_called_once()

    async def test_get_popular_public_searches_success(
        self, mock_db, mock_saved_search
    ):
        """Test getting popular public searches."""
        service = SavedSearchService(mock_db)

        # Create multiple public searches with different use counts
        popular_search = Mock(spec=SavedSearch)
        popular_search.id = 2
        popular_search.name = "Popular Search"
        popular_search.is_public = "public"
        popular_search.use_count = 100
        popular_search.created_at = datetime.utcnow()
        popular_search.updated_at = datetime.utcnow()
        popular_search.last_used = datetime.utcnow()
        popular_search.user_id = "user-456"
        popular_search.session_id = None
        popular_search.search_query = "popular query"
        popular_search.search_type = "text"
        popular_search.search_filters = None
        popular_search.is_favorite = "false"
        popular_search.search_metadata = None
        popular_search.description = "Popular search"
        popular_search.last_result_count = 50
        popular_search.last_execution_time_ms = 150

        mock_saved_search.is_public = "public"
        mock_saved_search.use_count = 50

        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = [
            popular_search,
            mock_saved_search,
        ]
        mock_db.execute = AsyncMock(return_value=mock_result)

        searches = await service.get_popular_public_searches(limit=10)

        assert len(searches) == 2
        assert searches[0]["name"] == "Popular Search"
        assert searches[0]["use_count"] == 100

    async def test_get_popular_public_searches_empty(self, mock_db):
        """Test getting popular searches when none exist."""
        service = SavedSearchService(mock_db)

        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db.execute = AsyncMock(return_value=mock_result)

        searches = await service.get_popular_public_searches()

        assert len(searches) == 0

    async def test_get_popular_public_searches_with_limit(
        self, mock_db, mock_saved_search
    ):
        """Test getting popular searches with custom limit."""
        service = SavedSearchService(mock_db)

        mock_saved_search.is_public = "public"
        mock_saved_search.use_count = 25

        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = [mock_saved_search]
        mock_db.execute = AsyncMock(return_value=mock_result)

        searches = await service.get_popular_public_searches(limit=5)

        assert len(searches) == 1

    async def test_get_popular_public_searches_error(self, mock_db):
        """Test error handling in get_popular_public_searches."""
        service = SavedSearchService(mock_db)

        mock_db.execute = AsyncMock(side_effect=Exception("Database error"))

        with pytest.raises(Exception, match="Database error"):
            await service.get_popular_public_searches()

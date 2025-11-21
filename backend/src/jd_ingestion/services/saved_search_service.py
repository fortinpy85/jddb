"""Saved search service for managing saved searches."""

from typing import Dict, Any, List, Tuple, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, and_, or_
from datetime import datetime

from ..database.models.saved_search import SavedSearch
from ..utils.logging import get_logger

logger = get_logger(__name__)


class SavedSearchService:
    """Service for managing saved searches."""

    def __init__(self, db: AsyncSession):
        """Initialize the saved search service.

        Args:
            db: Async SQLAlchemy session
        """
        self.db = db

    def _search_to_dict(self, search: SavedSearch) -> Dict[str, Any]:
        """Convert SavedSearch model to dictionary.

        Args:
            search: SavedSearch model instance

        Returns:
            Dictionary representation of the saved search
        """
        return {
            "id": search.id,
            "name": search.name,
            "description": search.description,
            "user_id": search.user_id,
            "session_id": search.session_id,
            "search_query": search.search_query,
            "search_type": search.search_type,
            "search_filters": search.search_filters,
            "is_public": search.is_public,
            "is_favorite": search.is_favorite,
            "created_at": search.created_at.isoformat() if search.created_at else None,
            "updated_at": search.updated_at.isoformat() if search.updated_at else None,
            "last_used": search.last_used.isoformat() if search.last_used else None,
            "use_count": search.use_count,
            "last_result_count": search.last_result_count,
            "last_execution_time_ms": search.last_execution_time_ms,
            "search_metadata": search.search_metadata,
        }

    async def create_saved_search(
        self,
        name: str,
        search_query: str,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        description: Optional[str] = None,
        search_type: str = "text",
        search_filters: Optional[Dict[str, Any]] = None,
        is_public: str = "private",
        is_favorite: str = "false",
        search_metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Create a new saved search.

        Args:
            name: Name of the saved search
            search_query: The search query text
            user_id: Optional user ID
            session_id: Optional session ID
            description: Optional description
            search_type: Type of search (default: "text")
            search_filters: Optional search filters as JSON
            is_public: Public visibility ("public" or "private")
            is_favorite: Favorite status ("true" or "false")
            search_metadata: Optional metadata as JSON
            **kwargs: Additional keyword arguments (ignored)

        Returns:
            Dictionary representing the created saved search
        """
        try:
            new_search = SavedSearch(
                name=name,
                description=description,
                user_id=user_id,
                session_id=session_id,
                search_query=search_query,
                search_type=search_type,
                search_filters=search_filters,
                is_public=is_public,
                is_favorite=is_favorite,
                search_metadata=search_metadata,
                use_count=0,
            )
            self.db.add(new_search)
            await self.db.commit()
            await self.db.refresh(new_search)

            logger.info(
                f"Created saved search '{name}' (ID: {new_search.id}) for user_id={user_id}"
            )
            return self._search_to_dict(new_search)

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error creating saved search: {str(e)}")
            raise

    async def list_saved_searches(
        self,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        include_public: bool = False,
        favorites_only: bool = False,
        search_type: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
        **kwargs,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """List saved searches with pagination.

        Args:
            user_id: Optional user ID to filter by
            session_id: Optional session ID to filter by
            include_public: Whether to include public searches
            favorites_only: Filter to favorites only
            search_type: Filter by search type
            skip: Number of records to skip
            limit: Maximum number of records to return
            **kwargs: Additional keyword arguments (ignored)

        Returns:
            Tuple of (list of saved searches, total count)
        """
        try:
            # Build query conditions
            conditions = []

            # User/session filters
            if user_id:
                if include_public:
                    conditions.append(
                        or_(
                            SavedSearch.user_id == user_id,
                            SavedSearch.is_public == "public",
                        )
                    )
                else:
                    conditions.append(SavedSearch.user_id == user_id)
            elif session_id:
                conditions.append(SavedSearch.session_id == session_id)
            elif include_public:
                conditions.append(SavedSearch.is_public == "public")

            # Additional filters
            if favorites_only:
                conditions.append(SavedSearch.is_favorite == "true")
            if search_type:
                conditions.append(SavedSearch.search_type == search_type)

            # Build query
            query = select(SavedSearch)
            if conditions:
                query = query.where(and_(*conditions))

            # Get total count
            count_query = select(func.count()).select_from(query.subquery())
            count_result = await self.db.execute(count_query)
            total_count = count_result.scalar() or 0

            # Apply pagination and ordering
            query = query.order_by(
                desc(SavedSearch.last_used), desc(SavedSearch.created_at)
            )
            query = query.offset(skip).limit(limit)

            # Execute query
            result = await self.db.execute(query)
            searches = result.scalars().all()

            logger.info(
                f"Listed {len(searches)} saved searches "
                f"(total: {total_count}, user_id={user_id}, session_id={session_id})"
            )
            return ([self._search_to_dict(s) for s in searches], total_count)

        except Exception as e:
            logger.error(f"Error listing saved searches: {str(e)}")
            raise

    async def get_saved_search(self, search_id: int) -> Optional[Dict[str, Any]]:
        """Get a saved search by ID.

        Args:
            search_id: The search ID

        Returns:
            Dictionary representing the saved search or None
        """
        try:
            query = select(SavedSearch).where(SavedSearch.id == search_id)
            result = await self.db.execute(query)
            search = result.scalar_one_or_none()

            if search:
                logger.info(f"Retrieved saved search ID: {search_id}")
                return self._search_to_dict(search)
            else:
                logger.warning(f"Saved search ID {search_id} not found")
                return None

        except Exception as e:
            logger.error(f"Error getting saved search {search_id}: {str(e)}")
            raise

    async def update_saved_search(
        self,
        search_id: int,
        name: Optional[str] = None,
        description: Optional[str] = None,
        search_query: Optional[str] = None,
        search_type: Optional[str] = None,
        search_filters: Optional[Dict[str, Any]] = None,
        is_public: Optional[str] = None,
        is_favorite: Optional[str] = None,
        search_metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Optional[Dict[str, Any]]:
        """Update a saved search.

        Args:
            search_id: The search ID
            name: Updated name
            description: Updated description
            search_query: Updated search query
            search_type: Updated search type
            search_filters: Updated search filters
            is_public: Updated public visibility
            is_favorite: Updated favorite status
            search_metadata: Updated metadata
            **kwargs: Additional keyword arguments (ignored)

        Returns:
            Dictionary representing the updated saved search or None
        """
        try:
            query = select(SavedSearch).where(SavedSearch.id == search_id)
            result = await self.db.execute(query)
            search = result.scalar_one_or_none()

            if not search:
                logger.warning(f"Saved search ID {search_id} not found for update")
                return None

            # Update fields if provided
            if name is not None:
                search.name = name  # type: ignore
            if description is not None:
                search.description = description  # type: ignore
            if search_query is not None:
                search.search_query = search_query  # type: ignore
            if search_type is not None:
                search.search_type = search_type  # type: ignore
            if search_filters is not None:
                search.search_filters = search_filters  # type: ignore
            if is_public is not None:
                search.is_public = is_public  # type: ignore
            if is_favorite is not None:
                search.is_favorite = is_favorite  # type: ignore
            if search_metadata is not None:
                search.search_metadata = search_metadata  # type: ignore

            search.updated_at = datetime.utcnow()  # type: ignore

            await self.db.commit()
            await self.db.refresh(search)

            logger.info(f"Updated saved search ID: {search_id}")
            return self._search_to_dict(search)

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error updating saved search {search_id}: {str(e)}")
            raise

    async def delete_saved_search(self, search_id: int) -> Optional[Dict[str, Any]]:
        """Delete a saved search.

        Args:
            search_id: The search ID

        Returns:
            Dictionary representing the deleted saved search or None
        """
        try:
            query = select(SavedSearch).where(SavedSearch.id == search_id)
            result = await self.db.execute(query)
            search = result.scalar_one_or_none()

            if not search:
                logger.warning(f"Saved search ID {search_id} not found for deletion")
                return None

            search_dict = self._search_to_dict(search)
            await self.db.delete(search)
            await self.db.commit()

            logger.info(f"Deleted saved search ID: {search_id}")
            return search_dict

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error deleting saved search {search_id}: {str(e)}")
            raise

    async def execute_saved_search(
        self, search_id: int, update_stats: bool = True
    ) -> Dict[str, Any]:
        """Execute a saved search and update usage statistics.

        Args:
            search_id: The search ID
            update_stats: Whether to update usage statistics (default: True)

        Returns:
            Dictionary with search parameters for execution
        """
        try:
            query = select(SavedSearch).where(SavedSearch.id == search_id)
            result = await self.db.execute(query)
            search = result.scalar_one_or_none()

            if not search:
                logger.warning(f"Saved search ID {search_id} not found for execution")
                return {"error": "Saved search not found", "search_id": search_id}

            # Update usage statistics
            if update_stats:
                search.last_used = datetime.utcnow()  # type: ignore
                search.use_count = (search.use_count or 0) + 1  # type: ignore
                await self.db.commit()

            logger.info(
                f"Executed saved search ID: {search_id} (use count: {search.use_count})"
            )

            # Return search parameters for execution by the caller
            return {
                "search_id": search.id,
                "name": search.name,
                "search_query": search.search_query,
                "search_type": search.search_type,
                "search_filters": search.search_filters,
                "search_metadata": search.search_metadata,
            }

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error executing saved search {search_id}: {str(e)}")
            raise

    async def get_popular_public_searches(
        self, limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Get popular public searches ordered by usage.

        Args:
            limit: Maximum number of searches to return

        Returns:
            List of popular public searches
        """
        try:
            query = (
                select(SavedSearch)
                .where(SavedSearch.is_public == "public")
                .order_by(desc(SavedSearch.use_count), desc(SavedSearch.created_at))
                .limit(limit)
            )

            result = await self.db.execute(query)
            searches = result.scalars().all()

            logger.info(f"Retrieved {len(searches)} popular public searches")
            return [self._search_to_dict(s) for s in searches]

        except Exception as e:
            logger.error(f"Error getting popular public searches: {str(e)}")
            raise

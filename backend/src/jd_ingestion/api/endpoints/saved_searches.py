"""
API endpoints for saved searches and user preferences.
"""

from datetime import datetime
from typing import Dict, Any, Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from ...database.connection import get_async_session
from ...services.analytics_service import AnalyticsService
from ...services.saved_search_service import SavedSearchService
from ...services.preference_service import PreferenceService
from ...utils.logging import get_logger


async def get_analytics_service(
    db: AsyncSession = Depends(get_async_session),
) -> AnalyticsService:
    return AnalyticsService()


async def get_saved_search_service(
    db: AsyncSession = Depends(get_async_session),
) -> SavedSearchService:
    return SavedSearchService(db)


async def get_preference_service(
    db: AsyncSession = Depends(get_async_session),
) -> PreferenceService:
    return PreferenceService(db)


logger = get_logger(__name__)
router = APIRouter(tags=["saved-searches"])


class SavedSearchDetail(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    search_query: Optional[str] = None
    search_type: str
    search_filters: Optional[Dict] = None
    is_public: bool
    is_favorite: bool
    search_metadata: Optional[Dict] = None
    created_at: datetime
    updated_at: datetime
    last_used: Optional[datetime] = None
    use_count: int
    last_result_count: Optional[int] = None
    last_execution_time_ms: Optional[int] = None

    class Config:
        from_attributes = True


class CreateSavedSearchResponse(BaseModel):
    status: str
    search: SavedSearchDetail


class ListSavedSearchResponse(BaseModel):
    status: str
    searches: List[SavedSearchDetail]
    pagination: Dict[str, int]


class GetSavedSearchResponse(BaseModel):
    status: str
    search: SavedSearchDetail


class UpdateSavedSearchResponse(BaseModel):
    status: str
    search: SavedSearchDetail


class SavedSearchRequest(BaseModel):
    """Request model for creating/updating saved searches."""

    name: str
    description: Optional[str] = None
    search_query: Optional[str] = None
    search_type: str = "text"
    search_filters: Optional[Dict] = None
    is_public: bool = False
    is_favorite: bool = False
    search_metadata: Optional[Dict] = None


class SavedSearchUpdate(BaseModel):
    """Request model for updating saved searches."""

    name: Optional[str] = None
    description: Optional[str] = None
    search_query: Optional[str] = None
    search_type: Optional[str] = None
    search_filters: Optional[Dict] = None
    is_public: Optional[bool] = None
    is_favorite: Optional[bool] = None
    search_metadata: Optional[Dict] = None


class UserPreferenceRequest(BaseModel):
    """Request model for setting user preferences."""

    preference_type: str
    preference_key: str
    preference_value: Any


def get_user_session(request: Request) -> Dict[str, Optional[str]]:
    """Extract user and session information from request."""
    user_id = request.headers.get("x-user-id")
    session_id = request.headers.get("x-session-id")
    return {"user_id": user_id, "session_id": session_id}


@router.post("/", response_model=CreateSavedSearchResponse)
async def create_saved_search(
    search_request: SavedSearchRequest,
    request: Request,
    saved_search_service: SavedSearchService = Depends(get_saved_search_service),
) -> CreateSavedSearchResponse:
    """
    Create a new saved search.

    Args:
        search_request: Search creation parameters
        request: FastAPI request object for user identification
        db: Database session

    Returns:
        Created saved search details
    """
    try:
        user_info = get_user_session(request)

        # Validate that we have some form of user identification
        if not user_info["user_id"] and not user_info["session_id"]:
            raise HTTPException(
                status_code=400,
                detail="Either x-user-id or x-session-id header is required",
            )

        saved_search = await saved_search_service.create_saved_search(
            name=search_request.name,
            description=search_request.description,
            user_id=user_info["user_id"],
            session_id=user_info["session_id"],
            search_query=search_request.search_query,
            search_type=search_request.search_type,
            search_filters=search_request.search_filters,
            is_public=search_request.is_public,
            is_favorite=search_request.is_favorite,
            search_metadata=search_request.search_metadata,
        )

        return CreateSavedSearchResponse(
            status="success", search=SavedSearchDetail.from_orm(saved_search)
        )

    except HTTPException:
        # Re-raise HTTP exceptions (like 400 for missing headers)
        raise
    except Exception as e:
        logger.error("Failed to create saved search", error=str(e))
        # Note: db session rollback is handled by the service layer
        raise HTTPException(
            status_code=500, detail=f"Failed to create saved search: {str(e)}"
        )


@router.get("/", response_model=ListSavedSearchResponse)
async def list_saved_searches(
    request: Request,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    search_type: Optional[str] = Query(None),
    is_favorite: Optional[bool] = Query(None),
    db: AsyncSession = Depends(get_async_session),
    saved_search_service: SavedSearchService = Depends(get_saved_search_service),
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> ListSavedSearchResponse:
    """
    List saved searches for the current user/session.

    Args:
        request: FastAPI request object for user identification
        skip: Number of searches to skip
        limit: Maximum number of searches to return
        search_type: Filter by search type
        is_favorite: Filter by favorite status
        db: Database session

    Returns:
        List of saved searches
    """
    try:
        user_info = get_user_session(request)

        if not user_info["user_id"] and not user_info["session_id"]:
            raise HTTPException(
                status_code=400,
                detail="Either x-user-id or x-session-id header is required",
            )

        searches, total_count = await saved_search_service.list_saved_searches(
            user_id=user_info["user_id"],
            session_id=user_info["session_id"],
            skip=skip,
            limit=limit,
            search_type=search_type,
            is_favorite=is_favorite,
        )

        # Track the list activity
        await analytics_service.track_activity(
            db=db,
            action_type="list_saved_searches",
            endpoint="/api/saved-searches/",
            http_method="GET",
            session_id=user_info["session_id"],
            user_id=user_info["user_id"],
            results_count=len(searches),
        )

        return ListSavedSearchResponse(
            status="success",
            searches=[SavedSearchDetail.from_orm(search) for search in searches],
            pagination={
                "skip": skip,
                "limit": limit,
                "total": total_count,
                "has_more": skip + limit < total_count,
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to list saved searches", error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to list saved searches: {str(e)}"
        )


@router.get("/{search_id}", response_model=GetSavedSearchResponse)
async def get_saved_search(
    search_id: int,
    request: Request,
    db: AsyncSession = Depends(get_async_session),
    saved_search_service: SavedSearchService = Depends(get_saved_search_service),
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> GetSavedSearchResponse:
    """
    Get a specific saved search.

    Args:
        search_id: ID of the saved search
        request: FastAPI request object for user identification
        db: Database session

    Returns:
        Saved search details
    """
    try:
        user_info = get_user_session(request)

        search = await saved_search_service.get_saved_search(search_id)

        if not search:
            raise HTTPException(status_code=404, detail="Saved search not found")

        # Check permissions
        can_access = (
            search.is_public
            or (user_info["user_id"] and search.user_id == user_info["user_id"])
            or (
                user_info["session_id"] and search.session_id == user_info["session_id"]
            )
        )

        if not can_access:
            raise HTTPException(
                status_code=403, detail="Access denied to this saved search"
            )

        # Track the access
        await analytics_service.track_activity(
            db=db,
            action_type="view_saved_search",
            endpoint=f"/api/saved-searches/{search_id}",
            http_method="GET",
            session_id=user_info["session_id"],
            user_id=user_info["user_id"],
            resource_id=str(search_id),
        )

        return GetSavedSearchResponse(
            status="success", search=SavedSearchDetail.from_orm(search)
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get saved search", search_id=search_id, error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to get saved search: {str(e)}"
        )


@router.put("/{search_id}", response_model=UpdateSavedSearchResponse)
async def update_saved_search(
    search_id: int,
    search_update: SavedSearchUpdate,
    request: Request,
    db: AsyncSession = Depends(get_async_session),
    saved_search_service: SavedSearchService = Depends(get_saved_search_service),
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> UpdateSavedSearchResponse:
    """
    Update a saved search.

    Args:
        search_id: ID of the saved search
        search_update: Updated search parameters
        request: FastAPI request object for user identification
        db: Database session

    Returns:
        Updated saved search details
    """
    try:
        user_info = get_user_session(request)

        updated_search = await saved_search_service.update_saved_search(
            search_id=search_id,
            user_id=user_info["user_id"],
            session_id=user_info["session_id"],
            search_update=search_update,
        )

        if not updated_search:
            raise HTTPException(
                status_code=404, detail="Saved search not found or permission denied"
            )

        # Track the update
        await analytics_service.track_activity(
            db=db,
            action_type="update_saved_search",
            endpoint=f"/api/saved-searches/{search_id}",
            http_method="PUT",
            session_id=user_info["session_id"],
            user_id=user_info["user_id"],
            resource_id=str(search_id),
        )

        logger.info(
            "Saved search updated", search_id=search_id, name=updated_search.name
        )

        return UpdateSavedSearchResponse(
            status="success", search=SavedSearchDetail.from_orm(updated_search)
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to update saved search", search_id=search_id, error=str(e))
        # Note: db session rollback is handled by the service layer
        raise HTTPException(
            status_code=500, detail=f"Failed to update saved search: {str(e)}"
        )


@router.delete("/{search_id}")
async def delete_saved_search(
    search_id: int,
    request: Request,
    db: AsyncSession = Depends(get_async_session),
    saved_search_service: SavedSearchService = Depends(get_saved_search_service),
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> Dict[str, Any]:
    """
    Delete a saved search.

    Args:
        search_id: ID of the saved search
        request: FastAPI request object for user identification
        db: Database session

    Returns:
        Deletion confirmation
    """
    try:
        user_info = get_user_session(request)

        deleted_search = await saved_search_service.delete_saved_search(
            search_id=search_id,
            user_id=user_info["user_id"],
            session_id=user_info["session_id"],
        )

        if not deleted_search:
            raise HTTPException(
                status_code=404, detail="Saved search not found or permission denied"
            )

        # Track the deletion
        await analytics_service.track_activity(
            db=db,
            action_type="delete_saved_search",
            endpoint=f"/api/saved-searches/{search_id}",
            http_method="DELETE",
            session_id=user_info["session_id"],
            user_id=user_info["user_id"],
            resource_id=str(search_id),
            metadata={"deleted_search_name": deleted_search.name},
        )

        logger.info(
            "Saved search deleted", search_id=search_id, name=deleted_search.name
        )

        return {
            "status": "success",
            "message": f"Saved search '{deleted_search.name}' deleted successfully",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to delete saved search", search_id=search_id, error=str(e))
        # Note: db session rollback is handled by the service layer
        raise HTTPException(
            status_code=500, detail=f"Failed to delete saved search: {str(e)}"
        )


class ExecuteSavedSearchResponse(BaseModel):
    status: str
    search: Dict[str, Any]
    execution_info: Dict[str, Any]


@router.post("/{search_id}/execute", response_model=ExecuteSavedSearchResponse)
async def execute_saved_search(
    search_id: int,
    request: Request,
    db: AsyncSession = Depends(get_async_session),
    saved_search_service: SavedSearchService = Depends(get_saved_search_service),
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> Dict[str, Any]:
    """
    Execute a saved search and update its usage statistics.

    Args:
        search_id: ID of the saved search
        request: FastAPI request object for user identification
        db: Database session

    Returns:
        Execution details and redirect information
    """
    try:
        user_info = get_user_session(request)

        search = await saved_search_service.execute_saved_search(
            search_id=search_id,
            user_id=user_info["user_id"],
            session_id=user_info["session_id"],
        )

        if not search:
            raise HTTPException(
                status_code=404, detail="Saved search not found or access denied"
            )

        # Track the execution
        await analytics_service.track_activity(
            db=db,
            action_type="execute_saved_search",
            endpoint=f"/api/saved-searches/{search_id}/execute",
            http_method="POST",
            session_id=user_info["session_id"],
            user_id=user_info["user_id"],
            resource_id=str(search_id),
            search_query=str(search.search_query) if search.search_query else None,
            search_filters=dict(search.search_filters)
            if search.search_filters
            else None,
        )

        logger.info("Saved search executed", search_id=search_id, name=search.name)

        return {
            "status": "success",
            "search": {
                "id": search.id,
                "name": search.name,
                "search_query": search.search_query,
                "search_type": search.search_type,
                "search_filters": search.search_filters,
            },
            "execution_info": {
                "message": "Search parameters retrieved successfully",
                "use_count": search.use_count,
                "redirect_url": f"/api/search/jobs?query={search.search_query or ''}",
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Failed to execute saved search", search_id=search_id, error=str(e)
        )
        raise HTTPException(
            status_code=500, detail=f"Failed to execute saved search: {str(e)}"
        )


class PopularSearchItem(BaseModel):
    id: int
    name: str
    description: Optional[str]
    search_type: str
    use_count: int
    last_used: Optional[datetime]
    created_at: Optional[datetime]


class PopularPublicSearchesResponse(BaseModel):
    status: str
    popular_searches: List[PopularSearchItem]


@router.get("/public/popular", response_model=PopularPublicSearchesResponse)
async def get_popular_public_searches(
    limit: int = Query(10, ge=1, le=50),
    saved_search_service: SavedSearchService = Depends(get_saved_search_service),
) -> Dict[str, Any]:
    """
    Get popular public saved searches.

    Args:
        limit: Maximum number of searches to return
        db: Database session

    Returns:
        List of popular public searches
    """
    try:
        searches = await saved_search_service.get_popular_public_searches(limit=limit)

        return {
            "status": "success",
            "popular_searches": [
                {
                    "id": search.id,
                    "name": search.name,
                    "description": search.description,
                    "search_type": search.search_type,
                    "use_count": search.use_count,
                    "last_used": (
                        search.last_used.isoformat() if search.last_used else None
                    ),
                    "created_at": (
                        search.created_at.isoformat() if search.created_at else None
                    ),
                }
                for search in searches
            ],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get popular public searches", error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to get popular searches: {str(e)}"
        )

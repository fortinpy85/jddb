"""
Bilingual Document API Endpoints

FastAPI endpoints for concurrent bilingual document editing and management.
"""

import logging
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...database.connection import get_async_session
from ...services.bilingual_document_service import BilingualDocumentService
from ...auth.dependencies import CurrentUser


async def get_bilingual_document_service(
    db: AsyncSession = Depends(get_async_session),
) -> BilingualDocumentService:
    return BilingualDocumentService(db)


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/bilingual-documents", tags=["bilingual-documents"])


# Pydantic Models
class SegmentUpdate(BaseModel):
    id: str = Field(..., description="Segment identifier")
    english: Optional[str] = Field(None, description="English content")
    french: Optional[str] = Field(None, description="French content")
    status: Optional[str] = Field(None, description="Translation status")


class SegmentStatusUpdate(BaseModel):
    segment_id: str = Field(..., description="Segment identifier")
    status: str = Field(..., description="New status (draft, review, approved)")


class BatchStatusUpdate(BaseModel):
    segment_ids: List[str] = Field(..., description="List of segment IDs")
    status: str = Field(..., description="New status to apply")


class DocumentSaveRequest(BaseModel):
    segments: List[SegmentUpdate] = Field(..., description="Segments to save")


class BilingualDocumentResponse(BaseModel):
    success: bool
    document: Dict[str, Any]


@router.get("/{job_id}", response_model=BilingualDocumentResponse)
async def get_bilingual_document(
    job_id: int,
    bilingual_service: BilingualDocumentService = Depends(
        get_bilingual_document_service
    ),
):
    """
    Get bilingual document with all segments and translation status.

    Args:
        job_id: Job description ID
        db: Database session

    Returns:
        Bilingual document with segments and metadata
    """
    try:
        document = await bilingual_service.get_bilingual_document(job_id)
        return {
            "success": True,
            "document": document,
        }
    except Exception as e:
        logger.error(f"Error fetching bilingual document {job_id}: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch bilingual document: {str(e)}",
        )


class UpdateSegmentResponse(BaseModel):
    success: bool
    segment: Dict[str, Any]


@router.put("/{job_id}/segments/{segment_id}", response_model=UpdateSegmentResponse)
async def update_segment(
    job_id: int,
    segment_id: str,
    current_user: CurrentUser,
    language: str = Query(..., description="Language code (en or fr)"),
    content: str = Query(..., description="New content"),
    bilingual_service: BilingualDocumentService = Depends(
        get_bilingual_document_service
    ),
):
    """
    Update a specific segment's content.

    Args:
        job_id: Job description ID
        segment_id: Segment identifier
        language: Language code
        content: New content
        user_id: User making the change
        db: Database session

    Returns:
        Updated segment data
    """
    try:
        if language not in ["en", "fr"]:
            raise HTTPException(
                status_code=400,
                detail="Language must be 'en' or 'fr'",
            )

        updated = await bilingual_service.update_segment(
            job_id, segment_id, language, content, str(current_user.id)
        )

        return {
            "success": True,
            "segment": updated,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating segment {segment_id}: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update segment: {str(e)}",
        )


class UpdateSegmentStatusResponse(BaseModel):
    success: bool
    segment: Dict[str, Any]


@router.put(
    "/{job_id}/segments/{segment_id}/status", response_model=UpdateSegmentStatusResponse
)
async def update_segment_status(
    job_id: int,
    segment_id: str,
    request: SegmentStatusUpdate,
    current_user: CurrentUser,
    bilingual_service: BilingualDocumentService = Depends(
        get_bilingual_document_service
    ),
):
    """
    Update a segment's translation status.

    Args:
        job_id: Job description ID
        segment_id: Segment identifier
        request: Status update request
        user_id: User making the change
        db: Database session

    Returns:
        Updated segment with new status
    """
    try:
        if request.status not in ["draft", "review", "approved"]:
            raise HTTPException(
                status_code=400,
                detail="Status must be 'draft', 'review', or 'approved'",
            )

        updated = await bilingual_service.update_segment_status(
            job_id, segment_id, request.status, str(current_user.id)
        )

        return {
            "success": True,
            "segment": updated,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating segment status {segment_id}: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update segment status: {str(e)}",
        )


class BatchUpdateStatusResponse(BaseModel):
    success: bool
    result: Dict[str, Any]


@router.post("/{job_id}/batch-status", response_model=BatchUpdateStatusResponse)
async def batch_update_status(
    job_id: int,
    request: BatchStatusUpdate,
    current_user: CurrentUser,
    bilingual_service: BilingualDocumentService = Depends(
        get_bilingual_document_service
    ),
):
    """
    Update status for multiple segments at once.

    Args:
        job_id: Job description ID
        request: Batch status update request
        user_id: User making the changes
        db: Database session

    Returns:
        Summary of updated segments
    """
    try:
        if request.status not in ["draft", "review", "approved"]:
            raise HTTPException(
                status_code=400,
                detail="Status must be 'draft', 'review', or 'approved'",
            )

        result = await bilingual_service.batch_update_status(
            job_id, request.segment_ids, request.status, str(current_user.id)
        )

        return {
            "success": True,
            "result": result,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error batch updating status for job {job_id}: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to batch update status: {str(e)}",
        )


class SaveBilingualDocumentResponse(BaseModel):
    success: bool
    result: Dict[str, Any]


@router.post("/{job_id}/save", response_model=SaveBilingualDocumentResponse)
async def save_bilingual_document(
    job_id: int,
    request: DocumentSaveRequest,
    current_user: CurrentUser,
    bilingual_service: BilingualDocumentService = Depends(
        get_bilingual_document_service
    ),
):
    """
    Save all segments of a bilingual document.

    Args:
        job_id: Job description ID
        request: Document save request with segments
        user_id: User saving the document
        db: Database session

    Returns:
        Save operation result
    """
    try:
        segments_data = [segment.dict() for segment in request.segments]

        result = await bilingual_service.save_bilingual_document(
            job_id, segments_data, str(current_user.id)
        )

        return {
            "success": True,
            "result": result,
        }
    except Exception as e:
        logger.error(f"Error saving bilingual document {job_id}: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save bilingual document: {str(e)}",
        )


class TranslationHistoryResponse(BaseModel):
    success: bool
    history: List[Dict[str, Any]]
    count: int


@router.get("/{job_id}/history", response_model=TranslationHistoryResponse)
async def get_translation_history(
    job_id: int,
    limit: int = Query(50, ge=1, le=200, description="Max number of history entries"),
    bilingual_service: BilingualDocumentService = Depends(
        get_bilingual_document_service
    ),
):
    """
    Get translation status change history.

    Args:
        job_id: Job description ID
        limit: Maximum number of history entries
        db: Database session

    Returns:
        List of status change records
    """
    try:
        history = await bilingual_service.get_translation_history(job_id, limit)

        return {
            "success": True,
            "history": history,
            "count": len(history),
        }
    except Exception as e:
        logger.error(f"Error fetching translation history for job {job_id}: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch translation history: {str(e)}",
        )


class DocumentCompletenessResponse(BaseModel):
    success: bool
    completeness: Dict[str, Any]


@router.get("/{job_id}/completeness", response_model=DocumentCompletenessResponse)
async def get_document_completeness(
    job_id: int,
    bilingual_service: BilingualDocumentService = Depends(
        get_bilingual_document_service
    ),
):
    """
    Calculate translation completeness metrics.

    Args:
        job_id: Job description ID
        db: Database session

    Returns:
        Completeness metrics for both languages
    """
    try:
        completeness = await bilingual_service.calculate_document_completeness(job_id)

        return {
            "success": True,
            "completeness": completeness,
        }
    except Exception as e:
        logger.error(f"Error calculating completeness for job {job_id}: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to calculate completeness: {str(e)}",
        )

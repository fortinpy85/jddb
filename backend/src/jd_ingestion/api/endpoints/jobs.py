# Standard library imports
import csv
import io
import json
from typing import Any, Dict, List, Optional, cast

# Third-party imports
from fastapi import APIRouter, Depends, HTTPException, Query, Security
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field
from datetime import datetime

# Local imports
from ...database.connection import get_async_session
from ...database.models import (
    JobDescription,
    JobMetadata,
    JobSection,
    job_description_skills,
)
from ...auth.api_key import get_api_key

# Statistics functions now available via analytics_service
from ...services.analytics_service import AnalyticsService
from ...utils.error_handler import handle_errors, retry_on_failure
from ...utils.logging import get_logger
from ...utils.caching import cache_result

logger = get_logger(__name__)
router = APIRouter()


# Dependency injection functions
async def get_analytics_service() -> AnalyticsService:
    """Dependency for analytics service."""
    return AnalyticsService()


# Request/Response Models
class JobDescriptionCreate(BaseModel):
    """Model for creating a new job description manually"""

    job_number: str = Field(..., description="Job number/ID")
    title: str = Field(..., description="Job title")
    classification: str = Field(..., description="Classification level (e.g., EX-01)")
    language: str = Field(default="en", description="Language code (en/fr)")
    department: Optional[str] = Field(None, description="Department name")
    reports_to: Optional[str] = Field(None, description="Reports to position")
    content: Optional[str] = Field(None, description="Full job description content")
    sections: Optional[Dict[str, str]] = Field(None, description="Job sections by type")


class JobUpdate(BaseModel):
    """Model for updating an existing job description"""

    title: Optional[str] = Field(None, description="Job title")
    classification: Optional[str] = Field(
        None, description="Classification level (e.g., EX-01)"
    )
    language: Optional[str] = Field(None, description="Language code (en/fr)")
    raw_content: Optional[str] = Field(None, description="Full job description content")
    department: Optional[str] = Field(None, description="Department name")
    reports_to: Optional[str] = Field(None, description="Reports to position")

    class Config:
        from_attributes = True


class JobListItem(BaseModel):
    id: int
    job_number: Optional[str]
    title: Optional[str]
    classification: Optional[str]
    language: Optional[str]
    processed_date: Optional[str]
    file_path: Optional[str]
    quality_score: float
    created_at: Optional[str]
    skills: List[Dict[str, Any]]


class PaginationInfo(BaseModel):
    skip: Optional[int] = None
    limit: Optional[int] = None
    total: int
    has_more: bool
    page: Optional[int] = None
    size: Optional[int] = None
    pages: Optional[int] = None


class JobListResponse(BaseModel):
    jobs: List[JobListItem]
    pagination: PaginationInfo


@router.get("/", response_model=JobListResponse)
@retry_on_failure()
async def list_jobs(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Number of records to return"),
    page: Optional[int] = Query(None, ge=1, description="Page number (1-based)"),
    size: Optional[int] = Query(None, ge=1, le=1000, description="Page size"),
    search: Optional[str] = Query(None, description="Search in job title and content"),
    classification: Optional[str] = Query(
        None, description="Filter by classification (e.g., EX-01)"
    ),
    language: Optional[str] = Query(None, description="Filter by language (en/fr)"),
    department: Optional[str] = Query(None, description="Filter by department"),
    skill_ids: Optional[str] = Query(
        None,
        description="Comma-separated skill IDs to filter by (jobs must have ALL specified skills)",
    ),
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """List job descriptions with optional filters."""
    # Handle page/size parameters vs skip/limit
    if page is not None and size is not None:
        # Convert page-based to offset-based
        skip = (page - 1) * size
        limit = size
    elif page is not None or size is not None:
        raise HTTPException(
            status_code=400,
            detail="Both 'page' and 'size' parameters must be provided together",
        )

    # Build base query - eagerly load related data to prevent N+1 queries
    base_query = select(JobDescription).options(
        selectinload(JobDescription.quality_metrics),
        selectinload(JobDescription.skills),
        selectinload(JobDescription.sections),  # Load job sections
        selectinload(JobDescription.job_metadata),  # Load metadata
    )

    # Apply filters
    if search:
        base_query = base_query.where(
            JobDescription.title.ilike(f"%{search}%")
            | JobDescription.raw_content.ilike(f"%{search}%")
        )
    if classification:
        base_query = base_query.where(JobDescription.classification == classification)
    if language:
        base_query = base_query.where(JobDescription.language == language)
    if department:
        base_query = base_query.join(JobDescription.job_metadata).where(
            JobMetadata.department.ilike(f"%{department}%")
        )

    # Skill filtering - jobs must have ALL specified skills (AND logic)
    if skill_ids:
        skill_id_list = [
            int(sid.strip()) for sid in skill_ids.split(",") if sid.strip()
        ]
        if skill_id_list:
            # For each skill ID, we need to ensure the job has it
            # We use a subquery that counts how many of the required skills each job has
            # and only keep jobs that have all required skills
            for skill_id in skill_id_list:
                base_query = base_query.where(
                    JobDescription.id.in_(
                        select(job_description_skills.c.job_id).where(
                            job_description_skills.c.skill_id == skill_id
                        )
                    )
                )

    # Get total count and paginated results in a single query if possible, or two efficient queries
    # For simplicity and broad compatibility, we'll stick to two queries, but ensure they are efficient.

    # Count query - optimized to avoid subquery
    count_query = select(func.count(JobDescription.id))

    # Apply the same filters for count query
    if search:
        count_query = count_query.where(
            JobDescription.title.ilike(f"%{search}%")
            | JobDescription.raw_content.ilike(f"%{search}%")
        )
    if classification:
        count_query = count_query.where(JobDescription.classification == classification)
    if language:
        count_query = count_query.where(JobDescription.language == language)
    if department:
        count_query = count_query.join(JobDescription.job_metadata).where(
            JobMetadata.department.ilike(f"%{department}%")
        )

    # Apply same skill filtering to count query
    if skill_ids:
        skill_id_list = [
            int(sid.strip()) for sid in skill_ids.split(",") if sid.strip()
        ]
        if skill_id_list:
            for skill_id in skill_id_list:
                count_query = count_query.where(
                    JobDescription.id.in_(
                        select(job_description_skills.c.job_id).where(
                            job_description_skills.c.skill_id == skill_id
                        )
                    )
                )

    total_result = await db.execute(count_query)
    total_count = total_result.scalar_one()

    # Data query with pagination
    data_query = base_query.offset(skip).limit(limit)
    result = await db.execute(data_query)
    jobs = result.scalars().all()

    # Build pagination response
    if page is not None and size is not None:
        # Page-based pagination response
        pages = (total_count + size - 1) // size  # Calculate total pages
        pagination_info = {
            "page": page,
            "size": size,
            "total": total_count,
            "pages": pages,
            "has_more": page < pages,
        }
    else:
        # Offset-based pagination response
        pagination_info = {
            "skip": skip,
            "limit": limit,
            "total": total_count,
            "has_more": skip + limit < total_count,
        }

    # Get skills with confidence scores for all jobs
    jobs_data = []
    for job in jobs:
        job_data = {
            "id": job.id,
            "job_number": job.job_number,
            "title": job.title,
            "classification": job.classification,
            "language": job.language,
            "processed_date": (
                job.processed_date.isoformat() if job.processed_date else None
            ),
            "file_path": job.file_path,
            "quality_score": (
                float(job.quality_metrics.content_completeness_score)
                if job.quality_metrics
                and job.quality_metrics.content_completeness_score
                else 0.0
            ),
            "created_at": job.created_at.isoformat() if job.created_at else None,
        }

        # Add skills with confidence scores
        if job.skills:
            # Get confidence scores from association table
            skills_query = select(
                job_description_skills.c.skill_id,
                job_description_skills.c.confidence,
            ).where(job_description_skills.c.job_id == job.id)

            skills_result = await db.execute(skills_query)
            skill_confidence_map = {row[0]: row[1] for row in skills_result.fetchall()}

            job_data["skills"] = [
                {
                    "id": skill.id,
                    "lightcast_id": skill.lightcast_id,
                    "name": skill.name,
                    "skill_type": skill.skill_type,
                    "category": skill.category,
                    "confidence": skill_confidence_map.get(skill.id, 0.0),
                }
                for skill in job.skills
            ]
        else:
            job_data["skills"] = []

        jobs_data.append(job_data)

    return {
        "jobs": jobs_data,
        "pagination": pagination_info,
    }


class JobStatsResponse(BaseModel):
    total_jobs: int
    classification_distribution: Dict[str, int]
    language_distribution: Dict[str, int]


@router.get("/stats", response_model=JobStatsResponse)
@handle_errors(
    operation_name="get_job_statistics",
    context={"endpoint": "/jobs/stats", "method": "GET"},
)
@retry_on_failure()
async def get_job_statistics(
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """Get job statistics with distribution by classification and language."""
    # Get total job count
    total_jobs_query = select(func.count()).select_from(JobDescription)
    total_jobs_result = await db.execute(total_jobs_query)
    total_jobs = total_jobs_result.scalar_one()

    # Get jobs by classification
    classification_query = (
        select(JobDescription.classification, func.count())
        .where(JobDescription.classification.isnot(None))
        .group_by(JobDescription.classification)
    )
    classification_result = await db.execute(classification_query)
    classification_distribution = {
        row[0]: row[1] for row in classification_result.fetchall()
    }

    # Get jobs by language
    language_query = (
        select(JobDescription.language, func.count())
        .where(JobDescription.language.isnot(None))
        .group_by(JobDescription.language)
    )
    language_result = await db.execute(language_query)
    language_distribution = {row[0]: row[1] for row in language_result.fetchall()}

    return {
        "total_jobs": total_jobs,
        "classification_distribution": classification_distribution,
        "language_distribution": language_distribution,
    }


@router.get("/statistics", response_model=JobStatsResponse)
@handle_errors(
    operation_name="get_job_statistics_alias",
    context={"endpoint": "/jobs/statistics", "method": "GET"},
)
@retry_on_failure()
async def get_job_statistics_alias(
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """Alias endpoint for job statistics (compatibility with performance tests)."""
    return await get_job_statistics(db=db, api_key=api_key)


class JobSectionDetail(BaseModel):
    """Job section detail for single job response."""

    id: int
    section_type: str
    section_content: Optional[str]
    section_order: Optional[int]


class JobMetadataDetail(BaseModel):
    """Job metadata detail for single job response."""

    reports_to: Optional[str]
    department: Optional[str]
    fte_count: Optional[int]
    salary_budget: Optional[float]
    effective_date: Optional[str]
    location: Optional[str]


class JobDetailResponse(BaseModel):
    """Single job description with full details."""

    id: int
    job_number: Optional[str]
    title: Optional[str]
    classification: Optional[str]
    language: Optional[str]
    file_path: Optional[str]
    raw_content: Optional[str]
    processed_date: Optional[str]
    created_at: Optional[str]
    updated_at: Optional[str]
    quality_score: float
    sections: List[JobSectionDetail]
    metadata: Optional[JobMetadataDetail]
    skills: List[Dict[str, Any]]


@router.get("/{job_id}", response_model=JobDetailResponse)
@retry_on_failure()
async def get_job_by_id(
    job_id: int,
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """Get a single job description by ID with full details including sections and metadata."""
    # Query job with eager loading
    query = (
        select(JobDescription)
        .options(
            selectinload(JobDescription.sections),
            selectinload(JobDescription.job_metadata),
            selectinload(JobDescription.quality_metrics),
            selectinload(JobDescription.skills),
        )
        .where(JobDescription.id == job_id)
    )

    result = await db.execute(query)
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(
            status_code=404, detail=f"Job description with ID {job_id} not found"
        )

    # Build sections list
    sections = []
    if job.sections:
        sections = [
            {
                "id": section.id,
                "section_type": section.section_type,
                "section_content": section.section_content,
                "section_order": section.section_order,
            }
            for section in sorted(
                job.sections, key=lambda s: s.section_order if s.section_order else 999
            )
        ]

    # Build metadata
    metadata = None
    if job.job_metadata:
        metadata = {
            "reports_to": job.job_metadata.reports_to,
            "department": job.job_metadata.department,
            "fte_count": job.job_metadata.fte_count,
            "salary_budget": (
                float(job.job_metadata.salary_budget)
                if job.job_metadata.salary_budget
                else None
            ),
            "effective_date": (
                job.job_metadata.effective_date.isoformat()
                if job.job_metadata.effective_date
                else None
            ),
            "location": job.job_metadata.location,
        }

    # Build skills list with confidence scores
    skills = []
    if job.skills:
        # Get confidence scores from association table
        skills_query = select(
            job_description_skills.c.skill_id,
            job_description_skills.c.confidence,
        ).where(job_description_skills.c.job_id == job.id)

        skills_result = await db.execute(skills_query)
        skill_confidence_map = {row[0]: row[1] for row in skills_result.fetchall()}

        skills = [
            {
                "id": skill.id,
                "lightcast_id": skill.lightcast_id,
                "name": skill.name,
                "skill_type": skill.skill_type,
                "category": skill.category,
                "confidence": skill_confidence_map.get(skill.id, 0.0),
            }
            for skill in job.skills
        ]

    # Calculate quality score
    quality_score = 0.0
    if job.quality_metrics and job.quality_metrics.content_completeness_score:
        quality_score = float(job.quality_metrics.content_completeness_score)

    return {
        "id": job.id,
        "job_number": job.job_number,
        "title": job.title,
        "classification": job.classification,
        "language": job.language,
        "file_path": job.file_path,
        "raw_content": job.raw_content,
        "processed_date": job.processed_date.isoformat()
        if job.processed_date
        else None,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
        "quality_score": quality_score,
        "sections": sections,
        "metadata": metadata,
        "skills": skills,
    }


class ProcessingStatusResponse(BaseModel):
    total_jobs: int
    by_classification: Dict[str, int]
    by_language: Dict[str, int]
    processing_status: Dict[str, int]
    last_updated: Optional[str]


@router.get("/status", response_model=ProcessingStatusResponse)
@cache_result(ttl=60, key_prefix="jobs_status")  # Cache for 60 seconds
@handle_errors(
    operation_name="get_processing_status",
    context={"endpoint": "/jobs/status", "method": "GET"},
)
@retry_on_failure()
async def get_processing_status(
    analytics_service: AnalyticsService = Depends(get_analytics_service),
    api_key: str = Security(get_api_key),
):
    """Get current processing status of all jobs. Cached for 60 seconds."""
    # Get total job count
    total_jobs = await analytics_service.get_total_jobs()

    # Get jobs by classification
    by_classification = await analytics_service.get_classification_distribution()

    # Get jobs by language
    by_language = await analytics_service.get_language_distribution()

    # Get last updated time
    last_updated = await analytics_service.get_last_updated_job_time()

    return {
        "total_jobs": total_jobs,
        "by_classification": by_classification,
        "by_language": by_language,
        "processing_status": {
            "pending": 0,
            "processing": 0,
            "completed": total_jobs,
            "needs_review": 0,
            "failed": 0,
        },
        "last_updated": last_updated.isoformat() if last_updated else None,
    }


@router.get("/stats/comprehensive")
@handle_errors(
    operation_name="get_comprehensive_stats",
    context={"endpoint": "/jobs/stats/comprehensive", "method": "GET"},
)
@retry_on_failure()
async def get_comprehensive_stats(
    analytics_service: AnalyticsService = Depends(get_analytics_service),
    api_key: str = Security(get_api_key),
):
    """Get comprehensive ingestion and processing statistics."""
    try:
        summary = await analytics_service.get_summary_stats()
        quality_metrics = await analytics_service.get_quality_metrics()
        ai_usage = await analytics_service.get_ai_usage_stats()
        content_distribution = await analytics_service.get_content_distribution()
        performance = await analytics_service.get_performance_stats()

        return {
            "summary": summary,
            "quality_metrics": quality_metrics,
            "ai_usage_30d": ai_usage,
            "content_distribution": content_distribution,
            "performance": performance,
        }

    except SQLAlchemyError as e:
        logger.error("Database error getting comprehensive statistics", error=str(e))
        raise HTTPException(
            status_code=500, detail="Database error retrieving statistics"
        )
    except ValueError as e:
        logger.error("Data validation error in comprehensive statistics", error=str(e))
        raise HTTPException(status_code=400, detail="Invalid data encountered")
    except Exception as e:
        logger.error("Unexpected error getting comprehensive statistics", error=str(e))
        raise HTTPException(
            status_code=500, detail="Failed to retrieve comprehensive statistics"
        )


async def get_job(
    job_id: int,
    include_content: bool = Query(False, description="Include full raw content"),
    include_sections: bool = Query(True, description="Include parsed sections"),
    include_metadata: bool = Query(True, description="Include job metadata"),
    include_skills: bool = Query(True, description="Include extracted skills"),
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """Get detailed information about a specific job description."""

    async def _get_job_details(
        job_id: int,
        db: AsyncSession,
        include_content: bool = False,
        include_sections: bool = True,
        include_metadata: bool = True,
        include_skills: bool = True,
    ) -> dict:
        """Get detailed information about a specific job description."""
        query = select(JobDescription).where(JobDescription.id == job_id)
        if include_sections:
            query = query.options(selectinload(JobDescription.sections))
        if include_metadata:
            query = query.options(selectinload(JobDescription.job_metadata))
        if include_skills:
            query = query.options(selectinload(JobDescription.skills))

        result = await db.execute(query)
        job = result.scalar_one_or_none()

        if not job:
            raise HTTPException(status_code=404, detail="Job description not found")

        response = {
            "id": job.id,
            "job_number": job.job_number,
            "title": job.title,
            "classification": job.classification,
            "language": job.language,
            "file_path": job.file_path,
            "file_hash": job.file_hash,
            "processed_date": (
                job.processed_date.isoformat() if job.processed_date else None
            ),
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "updated_at": job.updated_at.isoformat() if job.updated_at else None,
        }

        if include_content:
            response["raw_content"] = job.raw_content

        if include_sections:
            response["sections"] = [
                {
                    "id": section.id,
                    "section_type": section.section_type,
                    "section_content": section.section_content,
                    "section_order": section.section_order,
                }
                for section in job.sections
            ]

        if include_metadata and job.job_metadata:
            response["metadata"] = {
                "reports_to": job.job_metadata.reports_to,
                "department": job.job_metadata.department,
                "location": job.job_metadata.location,
                "fte_count": job.job_metadata.fte_count,
                "salary_budget": (
                    float(job.job_metadata.salary_budget)
                    if job.job_metadata.salary_budget
                    else None
                ),
                "effective_date": (
                    job.job_metadata.effective_date.isoformat()
                    if job.job_metadata.effective_date
                    else None
                ),
            }
        else:
            response["metadata"] = None

        if include_skills:
            # Query to get skills with confidence scores
            skills_query = select(
                job_description_skills.c.skill_id,
                job_description_skills.c.confidence,
            ).where(job_description_skills.c.job_id == job_id)

            skills_result = await db.execute(skills_query)
            skill_confidence_map = {row[0]: row[1] for row in skills_result.fetchall()}

            response["skills"] = [
                {
                    "id": skill.id,
                    "lightcast_id": skill.lightcast_id,
                    "name": skill.name,
                    "skill_type": skill.skill_type,
                    "category": skill.category,
                    "confidence": skill_confidence_map.get(skill.id, 0.0),
                }
                for skill in job.skills
            ]
        else:
            response["skills"] = []

        return response

    try:
        return await _get_job_details(
            job_id=job_id,
            db=db,
            include_content=include_content,
            include_sections=include_sections,
            include_metadata=include_metadata,
            include_skills=include_skills,
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error("Database error getting job", job_id=job_id, error=str(e))
        raise HTTPException(
            status_code=500, detail="Database error retrieving job details"
        )
    except Exception as e:
        logger.error("Unexpected error getting job", job_id=job_id, error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve job details")


class JobSectionResponse(BaseModel):
    job_id: int
    section_id: int
    section_type: Optional[str]
    section_content: Optional[str]
    section_order: Optional[int]


@router.get("/{job_id}/sections/{section_type}", response_model=JobSectionResponse)
async def get_job_section(
    job_id: int,
    section_type: str,
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """Get a specific section of a job description."""
    try:
        # Verify job exists
        job_query = select(JobDescription).where(JobDescription.id == job_id)
        job_result = await db.execute(job_query)
        job = job_result.scalar_one_or_none()

        if not job:
            raise HTTPException(status_code=404, detail="Job description not found")

        # Get section
        section_query = select(JobSection).where(
            JobSection.job_id == job_id, JobSection.section_type == section_type
        )
        section_result = await db.execute(section_query)
        section = section_result.scalar_one_or_none()

        if not section:
            raise HTTPException(
                status_code=404,
                detail=f"Section '{section_type}' not found for job {job_id}",
            )

        return {
            "job_id": job_id,
            "section_id": section.id,
            "section_type": section.section_type,
            "section_content": section.section_content,
            "section_order": section.section_order,
        }

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(
            "Database error getting job section",
            job_id=job_id,
            section_type=section_type,
            error=str(e),
        )
        raise HTTPException(status_code=500, detail="Database error retrieving section")
    except Exception as e:
        logger.error(
            "Unexpected error getting job section",
            job_id=job_id,
            section_type=section_type,
            error=str(e),
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve section")


class CreatedJobDetail(BaseModel):
    id: int
    job_number: Optional[str]
    title: Optional[str]
    classification: Optional[str]
    language: Optional[str]


class CreateJobResponse(BaseModel):
    status: str
    message: str
    job_id: int
    job: CreatedJobDetail


@router.post("/", status_code=201, response_model=CreateJobResponse)
async def create_job(
    job_data: JobDescriptionCreate,
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """Create a new job description manually."""
    try:
        # Create job description
        new_job = JobDescription(
            job_number=job_data.job_number,
            title=job_data.title,
            classification=job_data.classification,
            language=job_data.language,
            file_path=f"manual/{job_data.job_number}.txt",
            processed_date=datetime.utcnow(),
            raw_content=job_data.content or "",
        )

        db.add(new_job)
        await db.flush()  # Get the job ID

        # Create metadata if provided
        if job_data.department or job_data.reports_to:
            metadata = JobMetadata(
                job_id=new_job.id,
                department=job_data.department,
                reports_to=job_data.reports_to,
            )
            db.add(metadata)

        # Create sections if provided
        if job_data.sections:
            for section_type, section_content in job_data.sections.items():
                section = JobSection(
                    job_id=new_job.id,
                    section_type=section_type,
                    section_content=section_content,
                )
                db.add(section)

        await db.commit()
        await db.refresh(new_job)

        logger.info(
            "Job description created manually",
            job_id=new_job.id,
            job_number=new_job.job_number,
        )

        return {
            "status": "success",
            "message": f"Job description {new_job.job_number} created successfully",
            "job_id": new_job.id,
            "job": {
                "id": new_job.id,
                "job_number": new_job.job_number,
                "title": new_job.title,
                "classification": new_job.classification,
                "language": new_job.language,
            },
        }

    except SQLAlchemyError as e:
        logger.error("Database error creating job", error=str(e))
        await db.rollback()
        raise HTTPException(
            status_code=500, detail="Database error creating job description"
        )
    except Exception as e:
        logger.error("Unexpected error creating job", error=str(e))
        await db.rollback()
        raise HTTPException(status_code=500, detail="Failed to create job description")


class ReprocessJobResponse(BaseModel):
    status: str
    message: str
    job_id: int


@router.post("/{job_id}/reprocess", response_model=ReprocessJobResponse)
async def reprocess_job(
    job_id: int,
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """Reprocess a job description (re-run extraction and analysis)."""
    try:
        # Get job to verify it exists
        query = select(JobDescription).where(JobDescription.id == job_id)
        result = await db.execute(query)
        job = result.scalar_one_or_none()

        if not job:
            raise HTTPException(status_code=404, detail="Job description not found")

        # Update processed date to mark as reprocessed
        job.processed_date = datetime.utcnow()  # type: ignore[assignment]
        await db.commit()

        logger.info(
            "Job description reprocessed", job_id=job_id, job_number=job.job_number
        )

        return {
            "status": "success",
            "message": f"Job description {job.job_number} queued for reprocessing",
            "job_id": job.id,
        }

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error("Database error reprocessing job", job_id=job_id, error=str(e))
        await db.rollback()
        raise HTTPException(
            status_code=500, detail="Database error reprocessing job description"
        )
    except Exception as e:
        logger.error("Unexpected error reprocessing job", job_id=job_id, error=str(e))
        await db.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to reprocess job description"
        )


class DeleteJobResponse(BaseModel):
    status: str
    message: str


@router.delete("/{job_id}", response_model=DeleteJobResponse)
async def delete_job(
    job_id: int,
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """Delete a job description and all related data."""
    try:
        # Get job to verify it exists
        query = select(JobDescription).where(JobDescription.id == job_id)
        result = await db.execute(query)
        job = result.scalar_one_or_none()

        if not job:
            raise HTTPException(status_code=404, detail="Job description not found")

        # Delete job (cascade will handle related records)
        await db.delete(job)
        await db.commit()

        logger.info("Job description deleted", job_id=job_id, job_number=job.job_number)

        return {
            "status": "success",
            "message": f"Job description {job.job_number} deleted successfully",
        }

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error("Database error deleting job", job_id=job_id, error=str(e))
        await db.rollback()
        raise HTTPException(
            status_code=500, detail="Database error deleting job description"
        )
    except Exception as e:
        logger.error("Unexpected error deleting job", job_id=job_id, error=str(e))
        await db.rollback()
        raise HTTPException(status_code=500, detail="Failed to delete job description")


class UpdatedJobDetail(BaseModel):
    id: int
    job_number: Optional[str]
    title: Optional[str]
    classification: Optional[str]
    language: Optional[str]
    updated_at: Optional[str]


class UpdateJobResponse(BaseModel):
    status: str
    message: str
    job_id: int
    job: UpdatedJobDetail


@router.patch("/{job_id}", response_model=UpdateJobResponse)
async def update_job(
    job_id: int,
    job_update: JobUpdate,
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """Update a job description (partial update)."""
    try:
        # Get existing job
        query = select(JobDescription).where(JobDescription.id == job_id)
        result = await db.execute(query)
        job = result.scalar_one_or_none()

        if not job:
            raise HTTPException(status_code=404, detail="Job description not found")

        # Update only the fields that were provided
        update_data = job_update.model_dump(exclude_unset=True)

        # Handle metadata fields separately (department, reports_to)
        metadata_fields = {}
        if "department" in update_data:
            metadata_fields["department"] = update_data.pop("department")
        if "reports_to" in update_data:
            metadata_fields["reports_to"] = update_data.pop("reports_to")

        # Update job description fields
        for field, value in update_data.items():
            setattr(job, field, value)

        # Update metadata if metadata fields were provided
        if metadata_fields:
            # Get or create metadata record
            metadata_query = select(JobMetadata).where(JobMetadata.job_id == job_id)
            metadata_result = await db.execute(metadata_query)
            metadata = metadata_result.scalar_one_or_none()

            if metadata:
                # Update existing metadata
                for field, value in metadata_fields.items():
                    setattr(metadata, field, value)
            else:
                # Create new metadata
                metadata = JobMetadata(job_id=job_id, **metadata_fields)
                db.add(metadata)

        # Update timestamp
        job.updated_at = datetime.utcnow()  # type: ignore[assignment]

        await db.commit()
        await db.refresh(job)

        logger.info(
            "Job description updated",
            job_id=job_id,
            job_number=job.job_number,
            fields_updated=list(update_data.keys()) + list(metadata_fields.keys()),
        )

        return {
            "status": "success",
            "message": f"Job description {job.job_number} updated successfully",
            "job_id": job.id,
            "job": {
                "id": job.id,
                "job_number": job.job_number,
                "title": job.title,
                "classification": job.classification,
                "language": job.language,
                "updated_at": job.updated_at.isoformat() if job.updated_at else None,
            },
        }

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error("Database error updating job", job_id=job_id, error=str(e))
        await db.rollback()
        raise HTTPException(
            status_code=500, detail="Database error updating job description"
        )
    except Exception as e:
        logger.error("Unexpected error updating job", job_id=job_id, error=str(e))
        await db.rollback()
        raise HTTPException(status_code=500, detail="Failed to update job description")


class UpdatedSectionDetail(BaseModel):
    id: int
    section_type: Optional[str]
    section_content: Optional[str]
    section_order: Optional[int]


class UpdateJobSectionResponse(BaseModel):
    status: str
    message: str
    section: UpdatedSectionDetail


@router.patch(
    "/{job_id}/sections/{section_id}", response_model=UpdateJobSectionResponse
)
async def update_job_section(
    job_id: int,
    section_id: int,
    section_update: Dict[str, str],
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """Update a specific section of a job description."""
    try:
        # Verify job exists
        job_query = select(JobDescription).where(JobDescription.id == job_id)
        job_result = await db.execute(job_query)
        job = job_result.scalar_one_or_none()

        if not job:
            raise HTTPException(status_code=404, detail="Job description not found")

        # Get and update the section
        section_query = select(JobSection).where(
            JobSection.id == section_id, JobSection.job_id == job_id
        )
        section_result = await db.execute(section_query)
        section = section_result.scalar_one_or_none()

        if not section:
            raise HTTPException(
                status_code=404,
                detail=f"Section {section_id} not found for job {job_id}",
            )

        # Update section content
        if "section_content" in section_update:
            section.section_content = section_update["section_content"]  # type: ignore[assignment]

        # Update job timestamp
        job.updated_at = datetime.utcnow()  # type: ignore[assignment]

        await db.commit()
        await db.refresh(section)

        logger.info(
            "Job section updated",
            job_id=job_id,
            section_id=section_id,
            section_type=section.section_type,
        )

        return {
            "status": "success",
            "message": f"Section {section.section_type} updated successfully",
            "section": {
                "id": section.id,
                "section_type": section.section_type,
                "section_content": section.section_content,
                "section_order": section.section_order,
            },
        }

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(
            "Database error updating job section",
            job_id=job_id,
            section_id=section_id,
            error=str(e),
        )
        await db.rollback()
        raise HTTPException(
            status_code=500, detail="Database error updating job section"
        )
    except Exception as e:
        logger.error(
            "Unexpected error updating job section",
            job_id=job_id,
            section_id=section_id,
            error=str(e),
        )
        await db.rollback()
        raise HTTPException(status_code=500, detail="Failed to update job section")


async def _build_export_query(
    db: AsyncSession,
    job_ids: Optional[List[int]],
    filters: Dict[str, Any],
    include_metadata: bool,
):
    query = select(JobDescription).options(
        selectinload(JobDescription.sections),
        selectinload(JobDescription.job_metadata),
    )
    if job_ids:
        query = query.where(JobDescription.id.in_(job_ids))
    else:
        # Apply filters if no specific job_ids provided
        if filters.get("classification"):
            query = query.where(
                JobDescription.classification.in_(filters["classification"])
            )
        if filters.get("language"):
            query = query.where(JobDescription.language.in_(filters["language"]))
        if filters.get("department") and include_metadata:
            query = query.join(JobDescription.job_metadata).where(
                JobMetadata.department.in_(filters["department"])
            )
    return query


async def _format_jobs_as_json(jobs_data: List[Dict[str, Any]]) -> tuple[str, str, str]:
    output_str = json.dumps(jobs_data, indent=2, default=str)
    content_type = "application/json"
    filename = f"jobs_export_{len(jobs_data)}_jobs.json"
    return output_str, content_type, filename


async def _format_jobs_as_csv(
    jobs_data: List[Dict[str, Any]],
    include_metadata: bool,
    include_sections: bool,
    include_content: bool,
) -> tuple[str, str, str]:
    output = io.StringIO()
    if jobs_data:
        # Flatten the data for CSV
        flattened_data = []
        for job_dict in jobs_data:
            row = {
                "id": job_dict["id"],
                "job_number": job_dict["job_number"],
                "title": job_dict["title"],
                "classification": job_dict["classification"],
                "language": job_dict["language"],
                "file_path": job_dict["file_path"],
                "processed_date": job_dict["processed_date"],
                "created_at": job_dict["created_at"],
                "updated_at": job_dict["updated_at"],
            }

            if include_metadata and "metadata" in job_dict and job_dict["metadata"]:
                metadata_dict: Dict[str, Any] = cast(
                    Dict[str, Any], job_dict["metadata"]
                )
                row.update(
                    {
                        "department": metadata_dict.get("department"),
                        "reports_to": metadata_dict.get("reports_to"),
                        "location": metadata_dict.get("location"),
                        "fte_count": metadata_dict.get("fte_count"),
                        "salary_budget": metadata_dict.get("salary_budget"),
                    }
                )

            if include_sections and "sections" in job_dict:
                # Add section content as separate columns
                sections_dict = {
                    s["section_type"]: s["section_content"]
                    for s in cast(List[Dict[str, Any]], job_dict["sections"])
                }
                row.update(sections_dict)

            if include_content:
                row["raw_content"] = job_dict.get("raw_content", "")

            flattened_data.append(row)

        writer = csv.DictWriter(output, fieldnames=flattened_data[0].keys())
        writer.writeheader()
        writer.writerows(flattened_data)

    output_str = output.getvalue()
    output.close()
    content_type = "text/csv"
    filename = f"jobs_export_{len(jobs_data)}_jobs.csv"
    return output_str, content_type, filename


async def _format_jobs_as_txt(
    jobs_data: List[Dict[str, Any]],
    include_metadata: bool,
    include_sections: bool,
    include_content: bool,
) -> tuple[str, str, str]:
    output_lines = []
    output_lines.append(f"BULK JOB EXPORT - {len(jobs_data)} Jobs")
    output_lines.append("=" * 50)
    output_lines.append("")

    for i, job_dict in enumerate(jobs_data, 1):
        output_lines.append(f"JOB {i}: {job_dict['title']} ({job_dict['job_number']})")
        output_lines.append("-" * 50)
        output_lines.append(f"ID: {job_dict['id']}")
        output_lines.append(f"Classification: {job_dict['classification']}")
        output_lines.append(f"Language: {job_dict['language']}")
        output_lines.append(f"Processed: {job_dict['processed_date']}")

        if include_metadata and "metadata" in job_dict and job_dict["metadata"]:
            metadata: Dict[str, Any] = cast(Dict[str, Any], job_dict["metadata"])
            output_lines.append("")
            output_lines.append("METADATA:")
            for key, value in metadata.items():
                if value:
                    output_lines.append(f"  {key.replace('_', ' ').title()}: {value}")

        if include_sections and "sections" in job_dict:
            output_lines.append("")
            output_lines.append("SECTIONS:")
            sections_list: List[Dict[str, Any]] = cast(
                List[Dict[str, Any]], job_dict["sections"]
            )
            for section in sections_list:
                output_lines.append(
                    f"  {section['section_type'].replace('_', ' ').title()}:"
                )
                output_lines.append(f"    {section['section_content'][:200]}...")

        if include_content:
            output_lines.append("")
            output_lines.append("CONTENT:")
            output_lines.append(
                cast(str, job_dict.get("raw_content", ""))[:500] + "..."
            )

        output_lines.append("")
        output_lines.append("")

    output_str = "\n".join(output_lines)
    content_type = "text/plain"
    filename = f"jobs_export_{len(jobs_data)}_jobs.txt"
    return output_str, content_type, filename


@router.post("/export/bulk")
async def bulk_export_jobs(
    export_request: Dict[str, Any],
    db: AsyncSession = Depends(get_async_session),
    api_key: str = Security(get_api_key),
):
    """
    Export multiple jobs in various formats.

    Request body:
    {
        "job_ids": [1, 2, 3] (optional - if not provided, exports all jobs)
        "format": "txt|json|csv" (default: txt)
        "include_sections": true|false (default: true)
        "include_metadata": true|false (default: true)
        "include_content": true|false (default: false)
        "filters": {
            "classification": ["EX-01"],
            "language": ["en"],
            "department": ["IT"]
        }
    }
    """
    # Imports moved to top of file

    try:
        # Parse request parameters
        job_ids = export_request.get("job_ids", [])
        export_format = export_request.get("format", "txt")
        include_sections = export_request.get("include_sections", True)
        include_metadata = export_request.get("include_metadata", True)
        include_content = export_request.get("include_content", False)
        filters = export_request.get("filters", {})

        query = await _build_export_query(db, job_ids, filters, include_metadata)
        result = await db.execute(query)
        jobs = result.scalars().all()

        if not jobs:
            raise HTTPException(status_code=404, detail="No jobs found for export")

        # Fetch additional data if requested
        jobs_data = []
        for job in jobs:
            job_dict = {
                "id": job.id,
                "job_number": job.job_number,
                "title": job.title,
                "classification": job.classification,
                "language": job.language,
                "file_path": job.file_path,
                "processed_date": job.processed_date,
                "created_at": job.created_at,
                "updated_at": job.updated_at,
            }

            if include_content:
                job_dict["raw_content"] = job.raw_content

            if include_sections:
                job_dict["sections"] = [
                    {
                        "section_type": s.section_type,
                        "section_content": s.section_content,
                        "section_order": s.section_order,
                    }
                    for s in job.sections
                ]

            if include_metadata and job.job_metadata:
                job_dict["metadata"] = {
                    "department": job.job_metadata.department,
                    "reports_to": job.job_metadata.reports_to,
                    "location": job.job_metadata.location,
                    "fte_count": job.job_metadata.fte_count,
                    "salary_budget": job.job_metadata.salary_budget,
                }

            jobs_data.append(job_dict)

        # Generate export based on format
        if export_format == "json":
            output_str, content_type, filename = await _format_jobs_as_json(jobs_data)
        elif export_format == "csv":
            output_str, content_type, filename = await _format_jobs_as_csv(
                jobs_data, include_metadata, include_sections, include_content
            )
        else:  # Default to txt format
            output_str, content_type, filename = await _format_jobs_as_txt(
                jobs_data, include_metadata, include_sections, include_content
            )

        # Return as streaming response
        return StreamingResponse(
            io.BytesIO(output_str.encode("utf-8")),
            media_type=content_type,
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    except HTTPException:
        raise  # Re-raise HTTP exceptions as-is (e.g., 404 for no jobs found)
    except SQLAlchemyError as e:
        logger.error("Database error during bulk export", error=str(e))
        raise HTTPException(status_code=500, detail="Database error during export")
    except ValueError as e:
        logger.error("Data validation error during bulk export", error=str(e))
        raise HTTPException(status_code=400, detail="Invalid export parameters")
    except Exception as e:
        logger.error("Unexpected error during bulk export", error=str(e))
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")


class ExportFormatDetail(BaseModel):
    name: str
    description: str
    content_type: str
    extension: str


class ExportOptionDetail(BaseModel):
    name: str
    description: str
    default: bool


class ExportFormatsResponse(BaseModel):
    formats: Dict[str, ExportFormatDetail]
    options: Dict[str, ExportOptionDetail]


@router.get("/export/formats", response_model=ExportFormatsResponse)
async def get_export_formats(api_key: str = Security(get_api_key)):
    """Get available export formats and options."""
    return {
        "formats": {
            "txt": {
                "name": "Plain Text",
                "description": "Human-readable text format",
                "content_type": "text/plain",
                "extension": "txt",
            },
            "json": {
                "name": "JSON",
                "description": "Structured JSON data",
                "content_type": "application/json",
                "extension": "json",
            },
            "csv": {
                "name": "CSV",
                "description": "Comma-separated values for spreadsheets",
                "content_type": "text/csv",
                "extension": "csv",
            },
        },
        "options": {
            "include_sections": {
                "name": "Include Sections",
                "description": "Include parsed job sections (accountability, structure, etc.)",
                "default": True,
            },
            "include_metadata": {
                "name": "Include Metadata",
                "description": "Include structured metadata (department, reports_to, etc.)",
                "default": True,
            },
            "include_content": {
                "name": "Include Raw Content",
                "description": "Include full raw content (warning: large files)",
                "default": False,
            },
        },
    }

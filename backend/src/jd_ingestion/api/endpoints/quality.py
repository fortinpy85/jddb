"""
API endpoints for data quality metrics and validation.
"""

from typing import Dict, List, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from ...database.connection import get_async_session
from ...services.quality_service import QualityService
from ...utils.logging import get_logger


async def get_quality_service(
    db: AsyncSession = Depends(get_async_session),
) -> QualityService:
    return QualityService(db)


logger = get_logger(__name__)
router = APIRouter(tags=["quality"])


class QualityMetricsRequest(BaseModel):
    """Request model for calculating quality metrics."""

    job_ids: Optional[List[int]] = None
    recalculate: bool = False


class QualityReportRequest(BaseModel):
    """Request model for quality reports."""

    job_id: Optional[int] = None
    include_details: bool = True


class CalculateQualityMetricsResponse(BaseModel):
    status: str
    message: str
    results: Dict[str, Any]


@router.post("/metrics/calculate", response_model=CalculateQualityMetricsResponse)
async def calculate_quality_metrics(
    request: QualityMetricsRequest,
    quality_service: QualityService = Depends(get_quality_service),
) -> Dict[str, Any]:
    """
    Calculate data quality metrics for jobs.

    Args:
        request: Calculation request parameters
        db: Database session

    Returns:
        Calculation results and statistics
    """
    try:
        logger.info("Starting quality metrics calculation", job_ids=request.job_ids)

        result = await quality_service.batch_calculate_quality_metrics(
            job_ids=request.job_ids
        )

        logger.info(
            "Quality metrics calculation completed",
            successful=result["successful"],
            failed=result["failed"],
        )

        return {
            "status": "completed",
            "message": f"Calculated metrics for {result['successful']} jobs",
            "results": result,
        }

    except Exception as e:
        logger.error("Quality metrics calculation failed", error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to calculate quality metrics: {str(e)}"
        )


class JobQualityMetricsResponse(BaseModel):
    job_id: int
    metrics: Dict[str, Any]
    status: str


@router.get("/metrics/{job_id}", response_model=JobQualityMetricsResponse)
async def get_job_quality_metrics(
    job_id: int,
    quality_service: QualityService = Depends(get_quality_service),
) -> Dict[str, Any]:
    """
    Get quality metrics for a specific job.

    Args:
        job_id: ID of the job
        db: Database session

    Returns:
        Quality metrics for the job
    """
    try:
        logger.info("Retrieving quality metrics for job", job_id=job_id)

        metrics = await quality_service.calculate_quality_metrics_for_job(job_id)

        return {"job_id": job_id, "metrics": metrics, "status": "success"}

    except ValueError as e:
        logger.warning("Job not found for quality metrics", job_id=job_id)
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error("Failed to retrieve quality metrics", job_id=job_id, error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve quality metrics: {str(e)}"
        )


class QualityReportResponse(BaseModel):
    status: str
    report: Dict[str, Any]


@router.post("/report", response_model=QualityReportResponse)
async def generate_quality_report(
    request: QualityReportRequest,
    quality_service: QualityService = Depends(get_quality_service),
) -> Dict[str, Any]:
    """
    Generate a comprehensive quality report.

    Args:
        request: Report request parameters
        db: Database session

    Returns:
        Quality report data
    """
    try:
        logger.info("Generating quality report", job_id=request.job_id)

        report = await quality_service.get_quality_report(job_id=request.job_id)

        return {"status": "success", "report": report}

    except ValueError as e:
        logger.warning("Invalid request for quality report", error=str(e))
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error("Failed to generate quality report", error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to generate quality report: {str(e)}"
        )


class QualityOverviewResponse(BaseModel):
    status: str
    overview: Dict[str, Any]


@router.get("/overview", response_model=QualityOverviewResponse)
async def get_quality_overview(
    quality_service: QualityService = Depends(get_quality_service),
) -> Dict[str, Any]:
    """
    Get system-wide quality overview.

    Args:
        db: Database session

    Returns:
        System quality overview
    """
    try:
        logger.info("Generating system quality overview")

        overview = await quality_service.get_quality_report(job_id=None)

        return {"status": "success", "overview": overview}

    except Exception as e:
        logger.error("Failed to generate quality overview", error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to generate quality overview: {str(e)}"
        )


class ValidateJobContentResponse(BaseModel):
    job_id: int
    validation_status: str
    validation_results: Dict[str, Any]
    quality_flags: Dict[str, Any]
    overall_score: float
    recommendations: List[str]


@router.get("/validation/{job_id}", response_model=ValidateJobContentResponse)
async def validate_job_content(
    job_id: int,
    quality_service: QualityService = Depends(get_quality_service),
) -> Dict[str, Any]:
    """
    Perform detailed content validation for a specific job.

    Args:
        job_id: ID of the job to validate
        db: Database session

    Returns:
        Detailed validation results
    """
    try:
        logger.info("Performing content validation for job", job_id=job_id)

        metrics = await quality_service.calculate_quality_metrics_for_job(job_id)

        return {
            "job_id": job_id,
            "validation_status": "completed",
            "validation_results": metrics.get("validation_results", {}),
            "quality_flags": metrics.get("quality_flags", {}),
            "overall_score": metrics.get("content_completeness_score", 0),
            "recommendations": metrics.get("quality_flags", {}).get(
                "recommendations", []
            ),
        }

    except ValueError as e:
        logger.warning("Job not found for validation", job_id=job_id)
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error("Content validation failed", job_id=job_id, error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Content validation failed: {str(e)}"
        )


class QualityDistributionResponse(BaseModel):
    status: str
    metric: str
    distribution: List[Dict[str, Any]]
    overview: Dict[str, Any]


@router.get("/stats/distribution", response_model=QualityDistributionResponse)
async def get_quality_distribution(
    metric: str = Query(
        "content_completeness_score", description="Metric to analyze distribution"
    ),
    quality_service: QualityService = Depends(get_quality_service),
) -> Dict[str, Any]:
    """
    Get quality metrics distribution statistics.

    Args:
        metric: The metric to analyze distribution for
        db: Database session

    Returns:
        Distribution statistics
    """
    try:
        logger.info("Generating quality distribution statistics", metric=metric)

        # Get system overview which includes distribution data
        overview = await quality_service.get_quality_report(job_id=None)

        return {
            "status": "success",
            "metric": metric,
            "distribution": overview.get("quality_distribution", []),
            "overview": overview.get("overview", {}),
        }

    except Exception as e:
        logger.error(
            "Failed to generate quality distribution", metric=metric, error=str(e)
        )
        raise HTTPException(
            status_code=500, detail=f"Failed to generate quality distribution: {str(e)}"
        )


class BatchValidationResponse(BaseModel):
    status: str
    validation_summary: Dict[str, Any]


@router.post("/batch/validate", response_model=BatchValidationResponse)
async def batch_validate_jobs(
    job_ids: Optional[List[int]] = None,
    quality_service: QualityService = Depends(get_quality_service),
) -> Dict[str, Any]:
    """
    Perform batch validation of multiple jobs.

    Args:
        job_ids: Optional list of specific job IDs to validate
        db: Database session

    Returns:
        Batch validation results
    """
    try:
        logger.info(
            "Starting batch job validation",
            job_count=len(job_ids) if job_ids else "all",
        )

        # Use the batch calculation which includes validation
        result = await quality_service.batch_calculate_quality_metrics(job_ids=job_ids)

        return {
            "status": "completed",
            "validation_summary": {
                "total_jobs": result["total_jobs"],
                "successful_validations": result["successful"],
                "failed_validations": result["failed"],
                "errors": result["errors"],
            },
        }

    except Exception as e:
        logger.error("Batch validation failed", error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Batch validation failed: {str(e)}"
        )


class QualityRecommendationsResponse(BaseModel):
    job_id: int
    high_quality: bool
    needs_review: bool
    processing_issues: bool
    content_issues: bool
    recommendations: List[str]
    priority: str


@router.get("/recommendations/{job_id}", response_model=QualityRecommendationsResponse)
async def get_quality_recommendations(
    job_id: int,
    quality_service: QualityService = Depends(get_quality_service),
) -> Dict[str, Any]:
    """
    Get quality improvement recommendations for a specific job.

    Args:
        job_id: ID of the job
        db: Database session

    Returns:
        Quality improvement recommendations
    """
    try:
        logger.info("Generating quality recommendations for job", job_id=job_id)

        # Get current metrics
        metrics = await quality_service.calculate_quality_metrics_for_job(job_id)
        quality_flags = metrics.get("quality_flags", {})

        return {
            "job_id": job_id,
            "high_quality": quality_flags.get("high_quality", False),
            "needs_review": quality_flags.get("needs_review", False),
            "processing_issues": quality_flags.get("processing_issues", False),
            "content_issues": quality_flags.get("content_issues", False),
            "recommendations": quality_flags.get("recommendations", []),
            "priority": (
                "high"
                if quality_flags.get("processing_issues")
                else "medium"
                if quality_flags.get("content_issues")
                else "low"
            ),
        }

    except ValueError as e:
        logger.warning("Job not found for recommendations", job_id=job_id)
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error("Failed to generate recommendations", job_id=job_id, error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to generate recommendations: {str(e)}"
        )

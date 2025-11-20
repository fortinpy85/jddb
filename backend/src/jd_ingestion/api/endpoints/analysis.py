"""
Job analysis and comparison API endpoints.

Provides advanced job comparison, skill gap analysis, and career path recommendations.
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

from ...database.connection import get_async_session
from ...services.job_analysis_service import JobAnalysisService
from ...utils.logging import get_logger


async def get_job_analysis_service() -> JobAnalysisService:
    return JobAnalysisService()


logger = get_logger(__name__)
router = APIRouter(tags=["analysis"])


class JobComparisonRequest(BaseModel):
    job_a_id: int = Field(..., description="ID of the first job")
    job_b_id: int = Field(..., description="ID of the second job")
    comparison_types: List[str] = Field(
        default=["similarity", "skill_gap", "requirements"],
        description="Types of analysis to perform",
    )
    include_details: bool = Field(
        default=True, description="Whether to include detailed breakdowns"
    )


class BatchComparisonRequest(BaseModel):
    base_job_id: int = Field(..., description="Base job to compare against")
    comparison_job_ids: List[int] = Field(
        ..., description="List of job IDs to compare with"
    )
    comparison_type: str = Field(default="similarity", description="Type of comparison")
    limit: int = Field(default=20, le=50, description="Maximum number of comparisons")


class SkillGapRequest(BaseModel):
    job_a_id: int = Field(..., description="Current job ID")
    job_b_id: int = Field(..., description="Target job ID")
    include_suggestions: bool = Field(
        default=True, description="Include development suggestions"
    )


class JobComparisonResponse(BaseModel):
    job_a: Dict[str, Any]
    job_b: Dict[str, Any]
    analyses: Dict[str, Any]
    overall_similarity_score: Optional[float] = None


@router.post("/compare", response_model=JobComparisonResponse)
async def compare_jobs(
    request: JobComparisonRequest,
    db: AsyncSession = Depends(get_async_session),
    job_analysis_service: JobAnalysisService = Depends(get_job_analysis_service),
):
    """
    Perform comprehensive comparison between two jobs.

    This endpoint provides multi-dimensional job analysis including:
    - Semantic similarity analysis
    - Skill gap identification
    - Requirements matching
    - Career transition feasibility
    """
    try:
        if request.job_a_id == request.job_b_id:
            raise HTTPException(
                status_code=400, detail="Cannot compare job with itself"
            )

        result = await job_analysis_service.compare_jobs(
            db=db,
            job_a_id=request.job_a_id,
            job_b_id=request.job_b_id,
            comparison_types=request.comparison_types,
            include_details=request.include_details,
        )

        logger.info(
            "Job comparison completed",
            job_a=request.job_a_id,
            job_b=request.job_b_id,
            types=request.comparison_types,
        )

        return result

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Job comparison failed", error=str(e))
        raise HTTPException(status_code=500, detail="Comparison analysis failed")


class BatchComparisonResult(BaseModel):
    job_id: int
    job_title: str
    classification: str
    score: float
    analysis: Dict[str, Any]


class BatchComparisonResponse(BaseModel):
    base_job_id: int
    comparison_type: str
    total_comparisons: int
    results: List[BatchComparisonResult]


@router.post("/batch-compare", response_model=BatchComparisonResponse)
async def batch_compare_jobs(
    request: BatchComparisonRequest,
    db: AsyncSession = Depends(get_async_session),
    job_analysis_service: JobAnalysisService = Depends(get_job_analysis_service),
):
    """
    Compare one job against multiple other jobs.

    Useful for finding similar positions or identifying career path options
    from a single starting position.
    """
    try:
        if request.base_job_id in request.comparison_job_ids:
            raise HTTPException(
                status_code=400, detail="Base job cannot be in comparison list"
            )

        # Limit the number of comparisons
        comparison_ids = request.comparison_job_ids[: request.limit]

        results = []
        for job_id in comparison_ids:
            try:
                comparison = await job_analysis_service.compare_jobs(
                    db=db,
                    job_a_id=request.base_job_id,
                    job_b_id=job_id,
                    comparison_types=[request.comparison_type],
                    include_details=False,  # Keep batch results lightweight
                )

                # Extract the main score for sorting
                analysis = comparison["analyses"][request.comparison_type]
                score = (
                    analysis.get("overall_similarity")
                    or analysis.get("gap_score")
                    or analysis.get("overall_match_score")
                    or 0
                )

                results.append(
                    {
                        "job_id": job_id,
                        "job_title": comparison["job_b"]["title"],
                        "classification": comparison["job_b"]["classification"],
                        "score": score,
                        "analysis": analysis,
                    }
                )

            except Exception as e:
                logger.warning(f"Failed to compare with job {job_id}: {str(e)}")
                continue

        # Sort by score descending
        results.sort(key=lambda x: x["score"], reverse=True)

        logger.info(
            "Batch comparison completed",
            base_job=request.base_job_id,
            comparisons=len(results),
        )

        return {
            "base_job_id": request.base_job_id,
            "comparison_type": request.comparison_type,
            "total_comparisons": len(results),
            "results": results,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Batch comparison failed", error=str(e))
        raise HTTPException(status_code=500, detail="Batch comparison failed")


class CareerPathResponse(BaseModel):
    job_id: int
    career_paths: List[Dict[str, Any]]
    total_paths: int


@router.get("/career-paths/{job_id}", response_model=CareerPathResponse)
async def get_career_paths(
    job_id: int,
    target_classifications: Optional[str] = Query(
        None, description="Comma-separated classifications"
    ),
    limit: int = Query(10, le=50, description="Maximum number of paths"),
    db: AsyncSession = Depends(get_async_session),
    job_analysis_service: JobAnalysisService = Depends(get_job_analysis_service),
):
    """
    Find potential career progression paths from a given job.

    Analyzes possible next steps based on classification levels,
    skill requirements, and typical career progressions.
    """
    try:
        # Parse target classifications
        target_classes = None
        if target_classifications:
            target_classes = [cls.strip() for cls in target_classifications.split(",")]

        result = await job_analysis_service.get_career_paths(
            db=db,
            job_id=job_id,
            target_classifications=target_classes,
            limit=limit,
        )

        logger.info(
            "Career path analysis completed",
            from_job_id=job_id,
            targets=target_classes,
        )

        return result

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Career path analysis failed", error=str(e))
        raise HTTPException(status_code=500, detail="Career path analysis failed")


@router.post("/skill-gap")
async def analyze_skill_gap(
    request: SkillGapRequest,
    db: AsyncSession = Depends(get_async_session),
    job_analysis_service: JobAnalysisService = Depends(get_job_analysis_service),
):
    """
    Detailed skill gap analysis between two positions.

    Identifies missing skills, skill level differences, and provides
    development recommendations for career transition.
    """
    try:
        comparison = await job_analysis_service.compare_jobs(
            db=db,
            job_a_id=request.job_a_id,
            job_b_id=request.job_b_id,
            comparison_types=["skill_gap"],
            include_details=request.include_suggestions,
        )

        return comparison["analyses"]["skill_gap"]

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Skill gap analysis failed", error=str(e))
        raise HTTPException(status_code=500, detail="Skill gap analysis failed")


class ClassificationBenchmarkResponse(BaseModel):
    classification: str
    average_salary_range: Optional[Dict[str, Any]]
    common_skills: List[Dict[str, Any]]
    typical_experience: Optional[str]
    education_requirements: Optional[str]
    department_breakdown: Optional[Dict[str, Any]]


@router.get(
    "/classification-benchmark/{classification}",
    response_model=ClassificationBenchmarkResponse,
)
async def get_classification_benchmark(
    classification: str,
    department: Optional[str] = Query(None, description="Filter by department"),
    db: AsyncSession = Depends(get_async_session),
    job_analysis_service: JobAnalysisService = Depends(get_job_analysis_service),
):
    """
    Get benchmark data for a specific job classification.

    Provides salary ranges, typical skills, and other metrics
    for positions within the classification level.
    """
    try:
        result = await job_analysis_service.get_classification_benchmark(
            db=db, classification=classification, department=department
        )

        logger.info(
            "Classification benchmark analysis completed",
            classification=classification,
            department=department,
        )

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Classification benchmark failed", error=str(e))
        raise HTTPException(status_code=500, detail="Benchmark analysis failed")


class SkillExtractionResponse(BaseModel):
    job_id: int
    total_skills: int
    skills_by_category: Dict[str, List[Dict[str, Any]]]
    all_skills: List[Dict[str, Any]]


@router.post("/extract-skills/{job_id}", response_model=SkillExtractionResponse)
async def extract_job_skills(
    job_id: int,
    refresh: bool = Query(False, description="Force re-extraction of skills"),
    db: AsyncSession = Depends(get_async_session),
    job_analysis_service: JobAnalysisService = Depends(get_job_analysis_service),
):
    """
    Extract and return skills from a job description.

    Uses NLP to identify required skills, qualifications, and competencies
    from job description text. Results are cached for performance.
    """
    try:
        skills = await job_analysis_service.extract_job_skills(
            db=db, job_id=job_id, refresh=refresh
        )

        # Group skills by category
        skills_by_category: Dict[str, List[Dict[str, Any]]] = {}
        for skill in skills:
            category = skill["category"]
            if category not in skills_by_category:
                skills_by_category[category] = []
            skills_by_category[category].append(skill)

        return {
            "job_id": job_id,
            "total_skills": len(skills),
            "skills_by_category": skills_by_category,
            "all_skills": skills,
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Skill extraction failed", job_id=job_id, error=str(e))
        raise HTTPException(status_code=500, detail="Skill extraction failed")


class SimilarSalaryRangeResponse(BaseModel):
    job_id: int
    similar_jobs: List[Dict[str, Any]]
    total_similar_jobs: int


@router.get("/similar-salary-range/{job_id}", response_model=SimilarSalaryRangeResponse)
async def get_similar_salary_range(
    job_id: int,
    tolerance: float = Query(
        0.15, ge=0.05, le=0.5, description="Salary range tolerance"
    ),
    db: AsyncSession = Depends(get_async_session),
    job_analysis_service: JobAnalysisService = Depends(get_job_analysis_service),
):
    """
    Find jobs with similar salary ranges.

    Identifies positions with comparable compensation to help with
    career planning and market analysis.
    """
    try:
        result = await job_analysis_service.get_similar_salary_range(
            db=db, job_id=job_id, tolerance=tolerance
        )

        logger.info(
            "Similar salary range analysis completed",
            job_id=job_id,
            tolerance=tolerance,
        )

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Salary range analysis failed", error=str(e))
        raise HTTPException(status_code=500, detail="Salary analysis failed")


class JobClustersResponse(BaseModel):
    classification: Optional[str]
    method: str
    n_clusters: int
    clusters: List[Dict[str, Any]]
    total_jobs_clustered: int


@router.get("/job-clusters", response_model=JobClustersResponse)
async def get_job_clusters(
    classification: Optional[str] = Query(None, description="Filter by classification"),
    method: str = Query("similarity", description="Clustering method"),
    n_clusters: int = Query(5, ge=2, le=20, description="Number of clusters"),
    db: AsyncSession = Depends(get_async_session),
    job_analysis_service: JobAnalysisService = Depends(get_job_analysis_service),
):
    """
    Discover job clusters based on similarity.

    Groups similar jobs together to identify career families,
    skill groups, and organizational patterns.
    """
    try:
        result = await job_analysis_service.get_job_clusters(
            db=db,
            classification=classification,
            method=method,
            n_clusters=n_clusters,
        )

        logger.info(
            "Job clustering analysis completed",
            classification=classification,
            method=method,
            n_clusters=n_clusters,
        )

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Job clustering failed", error=str(e))
        raise HTTPException(status_code=500, detail="Clustering analysis failed")


class CompensationAnalysisResponse(BaseModel):
    classification: Optional[str]
    department: Optional[str]
    salary_statistics: Dict[str, Any]
    benefit_comparisons: List[Dict[str, Any]]
    compensation_trends: List[Dict[str, Any]]


@router.get("/compensation-analysis", response_model=CompensationAnalysisResponse)
async def get_compensation_analysis(
    classification: Optional[str] = Query(None, description="Filter by classification"),
    department: Optional[str] = Query(None, description="Filter by department"),
    db: AsyncSession = Depends(get_async_session),
    job_analysis_service: JobAnalysisService = Depends(get_job_analysis_service),
):
    """
    Comprehensive compensation analysis across positions.

    Provides salary statistics, benefit comparisons, and compensation
    trends for similar positions.
    """
    try:
        result = await job_analysis_service.get_compensation_analysis(
            db=db, classification=classification, department=department
        )

        logger.info(
            "Compensation analysis completed",
            classification=classification,
            department=department,
        )

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Compensation analysis failed", error=str(e))
        raise HTTPException(status_code=500, detail="Compensation analysis failed")

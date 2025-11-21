"""
Content Generation API Endpoints for Phase 3.

This module provides GPT-4 powered content generation endpoints:
- Section auto-completion
- Content enhancement (clarity, active voice, conciseness)
- Inline writing suggestions
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

from ...database.connection import get_async_session
from ...services.ai_enhancement_service import AIEnhancementService
from ...utils.logging import get_logger


async def get_ai_enhancement_service(
    db: AsyncSession = Depends(get_async_session),
) -> AIEnhancementService:
    return AIEnhancementService(db)


logger = get_logger(__name__)

router = APIRouter(prefix="/ai/content", tags=["content-generation"])


# Request/Response Models


class SectionCompletionRequest(BaseModel):
    """Request model for section auto-completion."""

    section_type: str = Field(..., description="Type of section to complete")
    partial_content: str = Field(
        ..., description="Existing partial content to complete"
    )
    classification: str = Field(..., description="Job classification (e.g., EX-01)")
    language: str = Field(default="en", description="Language (en or fr)")
    context: Optional[Dict[str, Any]] = Field(
        None, description="Additional context (department, reporting_to, etc.)"
    )


class SectionCompletionResponse(BaseModel):
    """Response model for section completion."""

    completed_content: str
    completion_text: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    message: str


class ContentEnhancementRequest(BaseModel):
    """Request model for content enhancement."""

    text: str = Field(..., min_length=1, max_length=5000)
    enhancement_types: List[str] = Field(
        default=["clarity", "active_voice"],
        description="Types: clarity, active_voice, conciseness, formality, bias_free",
    )
    language: str = Field(default="en", description="Language")


class ContentEnhancementResponse(BaseModel):
    """Response model for content enhancement."""

    enhanced_text: str
    original_text: str
    changes: List[str]
    enhancement_types: List[str]
    message: str


class InlineSuggestionsRequest(BaseModel):
    """Request model for inline suggestions."""

    text: str = Field(..., min_length=1, max_length=5000)
    cursor_position: int = Field(..., ge=0)
    context: Optional[str] = Field(None, description="Additional context")


class InlineSuggestion(BaseModel):
    """Model for an inline suggestion."""

    text: str
    reason: str


class InlineSuggestionsResponse(BaseModel):
    """Response model for inline suggestions."""

    suggestions: List[InlineSuggestion]
    cursor_position: int
    message: str


# API Endpoints


@router.post("/complete-section", response_model=SectionCompletionResponse)
async def complete_section(
    request: SectionCompletionRequest,
    ai_enhancement_service: AIEnhancementService = Depends(get_ai_enhancement_service),
):
    """
    Auto-complete a job description section using GPT-4.

    Intelligently completes partial content while maintaining:
    - Consistent tone and style
    - Government/professional language
    - Treasury Board standards
    - Bilingual capability
    """
    try:
        result = await ai_enhancement_service.complete_section(
            section_type=request.section_type,
            partial_content=request.partial_content,
            classification=request.classification,
            language=request.language,
            context=request.context,
        )

        logger.info(
            f"Section completion: {request.section_type} for {request.classification}"
        )

        return SectionCompletionResponse(**result)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error completing section: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to complete section: {str(e)}"
        )


@router.post("/enhance-content", response_model=ContentEnhancementResponse)
async def enhance_content(
    request: ContentEnhancementRequest,
    ai_enhancement_service: AIEnhancementService = Depends(get_ai_enhancement_service),
):
    """
    Enhance job description content for clarity, active voice, and professionalism.

    Enhancement types available:
    - **clarity**: Simplify complex sentences
    - **active_voice**: Convert passive to active voice
    - **conciseness**: Remove redundancy and wordiness
    - **formality**: Adjust tone for government standards
    - **bias_free**: Remove biased or non-inclusive language
    """
    try:
        result = await ai_enhancement_service.enhance_content(
            text=request.text,
            enhancement_types=request.enhancement_types,
            language=request.language,
        )

        logger.info(
            f"Content enhanced with {len(result.get('changes', []))} changes ({request.enhancement_types})"
        )

        return ContentEnhancementResponse(**result)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error enhancing content: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to enhance content: {str(e)}"
        )


class SaveImprovedContentRequest(BaseModel):
    """Request model for saving improved content."""

    job_id: int = Field(..., description="The ID of the job to update.")
    improved_content: str = Field(
        ..., description="The new content of the job description."
    )


class SaveImprovedContentResponse(BaseModel):
    message: str


@router.post("/save-improved-content", response_model=SaveImprovedContentResponse)
async def save_improved_content(
    request: SaveImprovedContentRequest,
    ai_enhancement_service: AIEnhancementService = Depends(get_ai_enhancement_service),
):
    """
    Save the improved content of a job description.
    """
    try:
        await ai_enhancement_service.save_improved_content(
            job_id=request.job_id,
            improved_content=request.improved_content,
        )

        return {"message": "Content saved successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error saving improved content: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to save improved content: {str(e)}"
        )


class TranslateContentRequest(BaseModel):
    """Request model for translating content."""

    text: str = Field(..., description="The text to translate.")
    target_language: str = Field(
        ..., description="The language to translate the text to."
    )


class TranslateContentResponse(BaseModel):
    translated_text: str


@router.post("/translate-content", response_model=TranslateContentResponse)
async def translate_content(
    request: TranslateContentRequest,
    ai_enhancement_service: AIEnhancementService = Depends(get_ai_enhancement_service),
):
    """
    Translate text to the specified target language.
    """
    try:
        translated_text = await ai_enhancement_service.translate_content(
            text=request.text,
            target_language=request.target_language,
        )

        return {"translated_text": translated_text}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error translating content: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to translate content: {str(e)}"
        )


class GenerateJobPostingRequest(BaseModel):
    """Request model for generating a job posting."""

    job_id: int = Field(
        ..., description="The ID of the job to generate the posting from."
    )


class GenerateJobPostingResponse(BaseModel):
    job_posting: Dict[str, Any]


@router.post("/generate-job-posting", response_model=GenerateJobPostingResponse)
async def generate_job_posting(
    request: GenerateJobPostingRequest,
    ai_enhancement_service: AIEnhancementService = Depends(get_ai_enhancement_service),
):
    """
    Generate a job posting from a job description.
    """
    try:
        job_posting = await ai_enhancement_service.generate_job_posting(
            job_id=request.job_id,
        )

        return {"job_posting": job_posting}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating job posting: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to generate job posting: {str(e)}"
        )


class RunPredictiveAnalysisRequest(BaseModel):
    """Request model for running predictive analysis."""

    job_id: int = Field(..., description="The ID of the job to analyze.")


class PredictiveAnalysisResponse(BaseModel):
    job_id: int
    analysis_results: Dict[str, Any]
    recommendations: List[str]


@router.post("/run-predictive-analysis", response_model=PredictiveAnalysisResponse)
async def run_predictive_analysis(
    request: RunPredictiveAnalysisRequest,
    ai_enhancement_service: AIEnhancementService = Depends(get_ai_enhancement_service),
):
    """
    Run predictive analysis on a job description.
    """
    try:
        analysis = await ai_enhancement_service.run_predictive_analysis(
            job_id=request.job_id,
        )

        return analysis

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error running predictive analysis: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to run predictive analysis: {str(e)}"
        )


@router.post("/inline-suggestions", response_model=InlineSuggestionsResponse)
async def get_inline_suggestions(
    request: InlineSuggestionsRequest,
    ai_enhancement_service: AIEnhancementService = Depends(get_ai_enhancement_service),
):
    """
    Generate smart inline writing suggestions based on cursor position.

    Provides context-aware suggestions for:
    - Sentence completion
    - Common patterns in job descriptions
    - Professional phrasing
    - Government writing standards
    """
    try:
        result = await ai_enhancement_service.generate_inline_suggestions(
            text=request.text,
            cursor_position=request.cursor_position,
            context=request.context,
        )

        logger.info(
            f"Generated {len(result.get('suggestions', []))} inline suggestions"
        )

        return InlineSuggestionsResponse(**result)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating inline suggestions: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to generate suggestions: {str(e)}"
        )

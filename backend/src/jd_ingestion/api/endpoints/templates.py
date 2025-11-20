"""
Template API Endpoints

FastAPI endpoints for job description template generation and management.
"""

import logging
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field

from ...services.template_generation_service import TemplateGenerationService


async def get_template_generation_service() -> TemplateGenerationService:
    return TemplateGenerationService()


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/templates", tags=["templates"])


# Pydantic Models
class TemplateRequest(BaseModel):
    classification: str = Field(
        ..., description="Job classification (e.g., 'EX', 'EC')"
    )
    level: Optional[str] = Field(
        None, description="Classification level (e.g., '01', '02')"
    )
    language: str = Field("en", description="Template language (en or fr)")


class CustomizationRequest(BaseModel):
    template: Dict[str, Any] = Field(..., description="Base template")
    customizations: Dict[str, str] = Field(..., description="Placeholder replacements")


class VariationRequest(BaseModel):
    template: Dict[str, Any] = Field(..., description="Base template")
    count: int = Field(3, ge=1, le=5, description="Number of variations")


class ClassificationResponse(BaseModel):
    classification: str
    description: str


@router.get("/classifications", response_model=List[ClassificationResponse])
async def get_classifications(
    template_service: TemplateGenerationService = Depends(
        get_template_generation_service
    ),
):
    """Get list of available job classifications."""
    try:
        classifications = template_service.get_available_classifications()
        return classifications
    except Exception as e:
        logger.error(f"Error getting classifications: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to get classifications: {str(e)}"
        )


class GenerateTemplateResponse(BaseModel):
    success: bool
    template: Dict[str, Any]


@router.post("/generate", response_model=GenerateTemplateResponse)
async def generate_template(
    request: TemplateRequest,
    template_service: TemplateGenerationService = Depends(
        get_template_generation_service
    ),
):
    """
    Generate a job description template for a specific classification.

    Args:
        request: Template generation parameters

    Returns:
        Generated template with sections and placeholders
    """
    try:
        template = await template_service.get_template_by_classification(
            classification=request.classification,
            language=request.language,
            level=request.level,
        )

        return {
            "success": True,
            "template": template,
        }

    except Exception as e:
        logger.error(f"Error generating template: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to generate template: {str(e)}"
        )


class GenerateTemplateByClassificationResponse(BaseModel):
    success: bool
    template: Dict[str, Any]


@router.get(
    "/generate/{classification}",
    response_model=GenerateTemplateByClassificationResponse,
)
async def generate_template_by_classification(
    classification: str,
    level: Optional[str] = Query(None, description="Classification level"),
    language: str = Query("en", description="Template language (en or fr)"),
    template_service: TemplateGenerationService = Depends(
        get_template_generation_service
    ),
):
    """
    Generate a template using path parameter for classification.

    Args:
        classification: Job classification code
        level: Optional classification level
        language: Template language

    Returns:
        Generated template
    """
    try:
        template = await template_service.get_template_by_classification(
            classification=classification.upper(),
            language=language,
            level=level,
        )

        return {
            "success": True,
            "template": template,
        }

    except Exception as e:
        logger.error(f"Error generating template: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to generate template: {str(e)}"
        )


class CustomizeTemplateResponse(BaseModel):
    success: bool
    template: Dict[str, Any]
    customizations_applied: int


@router.post("/customize", response_model=CustomizeTemplateResponse)
async def customize_template(
    request: CustomizationRequest,
    template_service: TemplateGenerationService = Depends(
        get_template_generation_service
    ),
):
    """
    Customize a template by replacing placeholders with actual content.

    Args:
        request: Template and customization values

    Returns:
        Customized template
    """
    try:
        customized = await template_service.customize_template(
            template=request.template,
            customizations=request.customizations,
        )

        return {
            "success": True,
            "template": customized,
            "customizations_applied": len(request.customizations),
        }

    except Exception as e:
        logger.error(f"Error customizing template: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to customize template: {str(e)}"
        )


class GenerateVariationsResponse(BaseModel):
    success: bool
    variations: List[Dict[str, Any]]
    count: int


@router.post("/variations", response_model=GenerateVariationsResponse)
async def generate_variations(
    request: VariationRequest,
    template_service: TemplateGenerationService = Depends(
        get_template_generation_service
    ),
):
    """
    Generate multiple variations of a template.

    Args:
        request: Base template and variation count

    Returns:
        List of template variations
    """
    try:
        variations = await template_service.generate_template_variations(
            base_template=request.template,
            variation_count=request.count,
        )

        return {
            "success": True,
            "variations": variations,
            "count": len(variations),
        }

    except Exception as e:
        logger.error(f"Error generating variations: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to generate variations: {str(e)}"
        )


class ExtractPlaceholdersResponse(BaseModel):
    success: bool
    placeholders: List[str]
    count: int


@router.post("/placeholders", response_model=ExtractPlaceholdersResponse)
async def extract_placeholders(
    template: Dict[str, Any],
    template_service: TemplateGenerationService = Depends(
        get_template_generation_service
    ),
):
    """
    Extract all placeholders from a template.

    Args:
        template: Template to analyze

    Returns:
        List of placeholders
    """
    try:
        placeholders = await template_service.extract_placeholders(template)

        return {
            "success": True,
            "placeholders": placeholders,
            "count": len(placeholders),
        }

    except Exception as e:
        logger.error(f"Error extracting placeholders: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to extract placeholders: {str(e)}"
        )


class ValidateTemplateResponse(BaseModel):
    success: bool
    validation: Dict[str, Any]


@router.post("/validate", response_model=ValidateTemplateResponse)
async def validate_template(
    template: Dict[str, Any],
    template_service: TemplateGenerationService = Depends(
        get_template_generation_service
    ),
):
    """
    Validate template structure and content.

    Args:
        template: Template to validate

    Returns:
        Validation results
    """
    try:
        validation = await template_service.validate_template(template)

        return {
            "success": True,
            "validation": validation,
        }

    except Exception as e:
        logger.error(f"Error validating template: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to validate template: {str(e)}"
        )


class GetBilingualTemplateResponse(BaseModel):
    success: bool
    template: Dict[str, Any]


@router.get("/bilingual/{classification}", response_model=GetBilingualTemplateResponse)
async def get_bilingual_template(
    classification: str,
    level: Optional[str] = Query(None, description="Classification level"),
    template_service: TemplateGenerationService = Depends(
        get_template_generation_service
    ),
):
    """
    Get both English and French versions of a template.

    Args:
        classification: Job classification code
        level: Optional classification level

    Returns:
        Dictionary with both language versions
    """
    try:
        bilingual = await template_service.get_bilingual_template(
            classification=classification.upper(),
            level=level,
        )

        return {
            "success": True,
            "template": bilingual,
        }

    except Exception as e:
        logger.error(f"Error generating bilingual template: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to generate bilingual template: {str(e)}"
        )

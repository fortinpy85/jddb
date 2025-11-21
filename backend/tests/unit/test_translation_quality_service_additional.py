"""Additional comprehensive tests for Translation Quality Service to improve coverage."""

import pytest

from jd_ingestion.services.translation_quality_service import (
    TranslationQualityService,
)


@pytest.fixture
def tq_service():
    """Create TranslationQualityService instance."""
    return TranslationQualityService()


# Edge Cases: Empty and Missing Text
@pytest.mark.asyncio
async def test_assess_quality_empty_french_text(tq_service):
    """Test assessment with empty French text."""
    result = await tq_service.assess_translation_quality(
        english_text="Test text",
        french_text="",
    )

    assert result["overall_score"] == 0
    assert result["completeness_score"] == 0
    assert "Missing text" in result["issues"]


@pytest.mark.asyncio
async def test_assess_quality_empty_english_text(tq_service):
    """Test assessment with empty English text."""
    result = await tq_service.assess_translation_quality(
        english_text="",
        french_text="Texte de test",
    )

    assert result["overall_score"] == 0
    assert "Missing text" in result["issues"]


@pytest.mark.asyncio
async def test_completeness_with_untranslated_placeholders(tq_service):
    """Test detection of untranslated placeholders."""
    result = await tq_service.assess_translation_quality(
        english_text="Welcome to [COMPANY NAME]",
        french_text="Bienvenue à [COMPANY NAME]",
    )

    # Should detect bracketed placeholders
    assert result["completeness_score"] < 1.0


@pytest.mark.asyncio
async def test_completeness_with_curly_brace_placeholders(tq_service):
    """Test detection of curly brace placeholders."""
    result = await tq_service.assess_translation_quality(
        english_text="The total is {AMOUNT}",
        french_text="Le total est {AMOUNT}",
    )

    # Should detect curly brace placeholders
    assert result["completeness_score"] < 1.0


# Edge Cases: Length Ratios
@pytest.mark.asyncio
async def test_length_ratio_too_short(tq_service):
    """Test detection of translation that is too short."""
    result = await tq_service.assess_translation_quality(
        english_text="This is a very long sentence with many words and details",
        french_text="Court",  # Very short French
    )

    # Should have warnings about length
    assert len(result["warnings"]) > 0


@pytest.mark.asyncio
async def test_length_ratio_too_long(tq_service):
    """Test detection of translation that is too long."""
    result = await tq_service.assess_translation_quality(
        english_text="Hello",
        french_text="Bonjour et bienvenue dans notre système de gestion de traduction très complet",  # Very long French
    )

    # Should have warnings about length
    assert len(result["warnings"]) > 0


# Edge Cases: Formatting Issues
@pytest.mark.asyncio
async def test_formatting_bullet_point_mismatch(tq_service):
    """Test detection of bullet point count mismatch."""
    result = await tq_service.assess_translation_quality(
        english_text="Items:\n• First item\n• Second item\n• Third item",
        french_text="Articles:\n• Premier article\n• Deuxième article",  # Missing one bullet
    )

    # Should detect formatting issues
    assert len(result["warnings"]) > 0


@pytest.mark.asyncio
async def test_formatting_line_break_mismatch(tq_service):
    """Test detection of significant line break differences."""
    result = await tq_service.assess_translation_quality(
        english_text="Line 1\nLine 2\nLine 3\nLine 4\nLine 5\nLine 6",
        french_text="Ligne 1",  # Missing many line breaks
    )

    # Should detect formatting issues
    assert len(result["warnings"]) > 0


# Edge Cases: Low Quality Scores
@pytest.mark.asyncio
async def test_low_overall_score_suggestion(tq_service):
    """Test that low overall score triggers suggestions."""
    result = await tq_service.assess_translation_quality(
        english_text="The Deputy Minister discussed strategic planning and policy development with the Director and accountability framework",
        french_text="X",  # Extremely incomplete to ensure very low score
    )

    # Should have low overall score (< 0.7) and trigger suggestions
    assert result["overall_score"] < 0.7
    # Should suggest quality is below threshold or have completion/terminology suggestions
    assert len(result["suggestions"]) > 0


@pytest.mark.asyncio
async def test_low_completeness_score_suggestion(tq_service):
    """Test that low completeness triggers suggestions."""
    result = await tq_service.assess_translation_quality(
        english_text="Welcome [NAME], please complete [FORM]",
        french_text="Bienvenue [NAME], complétez [FORM]",  # Has placeholders
    )

    # Should have suggestions about completeness
    assert any("completeness" in s.lower() for s in result["suggestions"])


@pytest.mark.asyncio
async def test_low_terminology_score_suggestion(tq_service):
    """Test that low terminology score triggers suggestions."""
    result = await tq_service.assess_translation_quality(
        english_text="The Deputy Minister discussed strategic planning",
        french_text="Le ministre a discuté de planification",  # Wrong terminology
    )

    # Should have terminology suggestions
    assert any(
        "terminology" in s.lower() or "glossary" in s.lower()
        for s in result["suggestions"]
    )


# Document Consistency Tests
@pytest.mark.asyncio
async def test_check_consistency_with_terminology_usage(tq_service):
    """Test consistency checking with terminology usage tracking."""
    segments = [
        {
            "id": 1,
            "english": "The Deputy Minister approved",
            "french": "Le sous-ministre a approuvé",
        },
        {
            "id": 2,
            "english": "Deputy Minister Smith",
            "french": "Le ministre Smith",  # Inconsistent: should be sous-ministre
        },
    ]

    result = await tq_service.check_document_consistency(segments)

    # Should detect inconsistencies
    assert len(result["issues"]) > 0 or result["consistency_score"] < 100


@pytest.mark.asyncio
async def test_check_consistency_empty_segments(tq_service):
    """Test consistency checking with empty segments list."""
    result = await tq_service.check_consistency(segments=[])

    # Should handle empty list gracefully
    assert result["consistency_score"] == 100
    assert len(result["issues"]) == 0


# Validation Tests
@pytest.mark.asyncio
async def test_validate_translation_fails_validation(tq_service):
    """Test validation that fails quality threshold."""
    result = await tq_service.validate_translation(
        segment_id="seg-123",
        english_text="The Deputy Minister",
        french_text="Le ministre",  # Wrong term - should fail
    )

    # Should fail validation
    assert result["passed"] is False
    assert result["recommendation"] == "review_required"


@pytest.mark.asyncio
async def test_validate_translation_has_issues(tq_service):
    """Test validation fails when issues are present."""
    result = await tq_service.validate_translation(
        segment_id="seg-456",
        english_text="Welcome to [PLACEHOLDER]",
        french_text="Bienvenue à [PLACEHOLDER]",
    )

    # Should fail due to issues even if score is decent
    assert result["passed"] is False


# Suggest Improvements Tests
@pytest.mark.asyncio
async def test_suggest_improvements_missing_translation(tq_service):
    """Test suggestions when translation is missing."""
    result = await tq_service.suggest_improvements(
        source_text="Test text",
        target_text="",  # Empty translation
    )

    assert len(result["suggestions"]) > 0
    assert result["suggestions"][0]["type"] == "missing_translation"
    assert result["suggestions"][0]["priority"] == "high"


@pytest.mark.asyncio
async def test_suggest_improvements_short_translation(tq_service):
    """Test suggestions for too-short translation."""
    result = await tq_service.suggest_improvements(
        source_text="This is a very long and detailed description",
        target_text="Court",  # Too short
    )

    # Should suggest checking completeness
    assert any(s["type"] == "length" for s in result["suggestions"])


@pytest.mark.asyncio
async def test_suggest_improvements_long_translation(tq_service):
    """Test suggestions for too-long translation."""
    result = await tq_service.suggest_improvements(
        source_text="Hello",
        target_text="Bonjour et bienvenue dans notre système très complet",  # Too long
    )

    # Should suggest being more concise
    assert any(s["type"] == "length" for s in result["suggestions"])


@pytest.mark.asyncio
async def test_suggest_improvements_with_legacy_parameters(tq_service):
    """Test suggest_improvements with legacy parameter names."""
    result = await tq_service.suggest_improvements(
        english_text="Strategic planning",
        french_text="Plan stratégique",
    )

    # Should work with legacy parameter names
    assert "suggestions" in result
    assert "count" in result


# Similarity Calculation Tests
@pytest.mark.asyncio
async def test_calculate_similarity_empty_texts(tq_service):
    """Test similarity calculation with empty texts."""
    # Empty text1
    result = tq_service.calculate_similarity("", "test")
    assert result == 0.0

    # Empty text2
    result = tq_service.calculate_similarity("test", "")
    assert result == 0.0

    # Both empty
    result = tq_service.calculate_similarity("", "")
    assert result == 0.0


# Assess Quality Wrapper Tests
@pytest.mark.asyncio
async def test_assess_quality_en_to_fr(tq_service):
    """Test assess_quality with English to French."""
    result = await tq_service.assess_quality(
        source_text="Strategic planning",
        target_text="Planification stratégique",
        source_language="en",
        target_language="fr",
    )

    assert "overall_score" in result
    assert result["overall_score"] > 0


@pytest.mark.asyncio
async def test_assess_quality_fr_to_en(tq_service):
    """Test assess_quality with French to English (swapped)."""
    result = await tq_service.assess_quality(
        source_text="Planification stratégique",
        target_text="Strategic planning",
        source_language="fr",
        target_language="en",
    )

    assert "overall_score" in result


# Terminology Detection Tests
@pytest.mark.asyncio
async def test_detect_terminology_issues_in_government_domain(tq_service):
    """Test terminology detection for government domain."""
    result = await tq_service.detect_terminology_issues(
        source_text="The Deputy Minister approved the framework",
        target_text="Le ministre a approuvé le cadre",  # Wrong: should be sous-ministre
        domain="government",
    )

    # Should detect Deputy Minister terminology issue
    assert len(result["issues"]) > 0
    assert result["terminology_score"] < 1.0


# Formatting Validation Tests
@pytest.mark.asyncio
async def test_validate_formatting_bullet_mismatch(tq_service):
    """Test formatting validation with bullet point mismatch."""
    result = await tq_service.validate_formatting(
        source_text="Items:\n• First\n• Second",
        target_text="Articles:\n• Premier",  # Missing bullet
    )

    assert result["is_valid"] is False
    assert any(issue["type"] == "bullet_mismatch" for issue in result["issues"])


@pytest.mark.asyncio
async def test_validate_formatting_line_break_mismatch(tq_service):
    """Test formatting validation with line break mismatch."""
    result = await tq_service.validate_formatting(
        source_text="Line 1\nLine 2\nLine 3\nLine 4\nLine 5",
        target_text="Ligne 1",  # Missing many line breaks
    )

    assert result["is_valid"] is False
    assert any(issue["type"] == "line_break_mismatch" for issue in result["issues"])


@pytest.mark.asyncio
async def test_validate_formatting_special_char_mismatch(tq_service):
    """Test formatting validation with special character mismatch."""
    result = await tq_service.validate_formatting(
        source_text="Test (with parentheses) and [brackets]",
        target_text="Test avec parenthèses et crochets",  # Missing special chars
    )

    assert result["is_valid"] is False
    assert any(issue["type"] == "special_char_mismatch" for issue in result["issues"])


# Edit Distance Tests
@pytest.mark.asyncio
async def test_calculate_edit_distance_empty_text2(tq_service):
    """Test edit distance with empty second text."""
    result = await tq_service.calculate_edit_distance("test", "")

    assert result == 4  # Length of "test"


@pytest.mark.asyncio
async def test_calculate_edit_distance_swap_for_efficiency(tq_service):
    """Test edit distance swaps shorter text for efficiency."""
    result = await tq_service.calculate_edit_distance("ab", "longer text")

    # Should still calculate correctly
    assert result > 0


# Quality Report Tests
@pytest.mark.asyncio
async def test_generate_quality_report_with_document_id(tq_service):
    """Test quality report generation with document_id parameter."""
    result = await tq_service.generate_quality_report(
        document_id=42,
    )

    assert result["document_id"] == 42
    assert "overall_quality" in result


@pytest.mark.asyncio
async def test_generate_quality_report_no_id_defaults(tq_service):
    """Test quality report generation defaults to id=1 when no id provided."""
    result = await tq_service.generate_quality_report()

    assert result["translation_id"] == 1


# Batch Assessment Tests
@pytest.mark.asyncio
async def test_assess_batch_quality_with_error_handling(tq_service):
    """Test batch assessment handles individual translation errors."""
    from unittest.mock import patch

    translations = [
        {
            "id": 1,
            "source": "Strategic planning",
            "target": "Planification stratégique",
        },
        {
            "id": 2,
            "source": "Test",
            "target": "Test translation",
        },
    ]

    # Mock assess_quality to raise exception on second call
    original_assess_quality = tq_service.assess_quality
    call_count = [0]

    async def mock_assess_quality(*args, **kwargs):
        call_count[0] += 1
        if call_count[0] == 2:
            raise Exception("Simulated error")
        return await original_assess_quality(*args, **kwargs)

    with patch.object(tq_service, "assess_quality", side_effect=mock_assess_quality):
        results = await tq_service.assess_batch_quality(translations)

    # Should have results for both (one success, one error)
    assert len(results) == 2
    assert results[0]["status"] == "success"
    assert results[1]["status"] == "error"
    assert "error" in results[1]


# Quality Trends Tests
@pytest.mark.asyncio
async def test_get_quality_trends_with_time_period(tq_service):
    """Test quality trends with time_period parameter."""
    result = await tq_service.get_quality_trends(
        project_id=123,
        time_period="week",
    )

    assert result["project_id"] == 123
    assert result["period_days"] == 7
    assert "daily_scores" in result


@pytest.mark.asyncio
async def test_get_quality_trends_defaults_to_30_days(tq_service):
    """Test quality trends defaults to 30 days when no period specified."""
    result = await tq_service.get_quality_trends(
        project_id=456,
    )

    assert result["period_days"] == 30

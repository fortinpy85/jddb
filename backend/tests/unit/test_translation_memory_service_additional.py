"""Additional comprehensive tests for Translation Memory Service to improve coverage."""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.ext.asyncio import AsyncSession

from jd_ingestion.services.translation_memory_service import TranslationMemoryService
from jd_ingestion.database.models import (
    TranslationMemory,
)


@pytest.fixture
def tm_service():
    """Create TranslationMemoryService instance."""
    return TranslationMemoryService()


@pytest.fixture
def mock_db():
    """Create mock database session."""
    db = MagicMock(spec=AsyncSession)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.execute = AsyncMock()
    db.scalar = AsyncMock()
    db.flush = AsyncMock()
    db.rollback = AsyncMock()
    db.delete = AsyncMock()
    return db


@pytest.fixture
def sample_translation():
    """Create sample translation memory entry."""
    return TranslationMemory(
        id=1,
        project_id=1,
        source_text="Strategic planning",
        target_text="Planification stratégique",
        source_language="en",
        target_language="fr",
        domain="job_title",
        quality_score=0.95,
        confidence_score=0.90,
        usage_count=5,
        created_by=1,
        created_at=datetime.utcnow(),
        last_used=datetime.utcnow(),
        translation_metadata={"context": "management"},
    )


# Error Handling Tests
@pytest.mark.asyncio
async def test_create_project_no_db(tm_service):
    """Test creating project with no database session."""
    with pytest.raises(ValueError, match="Database session is required"):
        await tm_service.create_project(
            name="Test Project",
            source_language="en",
            target_language="fr",
            db=None,
        )


@pytest.mark.asyncio
async def test_add_translation_memory_no_db(tm_service):
    """Test adding translation with no database session."""
    with pytest.raises(ValueError, match="Database session is required"):
        await tm_service.add_translation_memory(
            project_id=1,
            source_text="test",
            target_text="test",
            source_language="en",
            target_language="fr",
            db=None,
        )


@pytest.mark.asyncio
async def test_search_similar_translations_no_db(tm_service):
    """Test searching translations with no database session."""
    with pytest.raises(ValueError, match="Database session is required"):
        await tm_service.search_similar_translations(
            query_text="test",
            source_language="en",
            target_language="fr",
            db=None,
        )


@pytest.mark.asyncio
async def test_search_similar_translations_embedding_error(tm_service, mock_db):
    """Test searching when embedding generation fails."""
    with patch.object(
        tm_service.embedding_service,
        "generate_embedding",
        side_effect=Exception("Embedding API error"),
    ):
        results = await tm_service.search_similar_translations(
            query_text="test",
            source_language="en",
            target_language="fr",
            db=mock_db,
        )
        # Should return empty list on error
        assert results == []


@pytest.mark.asyncio
async def test_search_with_project_filter(tm_service, mock_db, sample_translation):
    """Test searching translations with project_id filter."""
    mock_embedding = MagicMock()
    mock_embedding.embedding = [0.1] * 1536

    mock_result = MagicMock()
    mock_result.all.return_value = [(sample_translation, mock_embedding, 0.85)]
    mock_db.execute.return_value = mock_result

    with patch.object(
        tm_service.embedding_service, "generate_embedding", new_callable=AsyncMock
    ) as mock_embed:
        mock_embed.return_value = [0.1] * 1536

        results = await tm_service.search_similar_translations(
            query_text="strategic planning",
            source_language="en",
            target_language="fr",
            project_id=1,  # Filter by project
            similarity_threshold=0.7,
            db=mock_db,
        )

        assert len(results) > 0


@pytest.mark.asyncio
async def test_search_with_domain_filter(tm_service, mock_db, sample_translation):
    """Test searching translations with domain filter."""
    mock_embedding = MagicMock()
    mock_embedding.embedding = [0.1] * 1536

    mock_result = MagicMock()
    mock_result.all.return_value = [(sample_translation, mock_embedding, 0.85)]
    mock_db.execute.return_value = mock_result

    with patch.object(
        tm_service.embedding_service, "generate_embedding", new_callable=AsyncMock
    ) as mock_embed:
        mock_embed.return_value = [0.1] * 1536

        results = await tm_service.search_similar_translations(
            query_text="strategic planning",
            source_language="en",
            target_language="fr",
            domain="job_title",  # Filter by domain
            similarity_threshold=0.7,
            db=mock_db,
        )

        assert len(results) > 0


# Translation Suggestions Tests
@pytest.mark.asyncio
async def test_get_translation_suggestions(tm_service, mock_db, sample_translation):
    """Test getting translation suggestions."""
    mock_embedding = MagicMock()
    mock_embedding.embedding = [0.1] * 1536

    mock_result = MagicMock()
    mock_result.all.return_value = [(sample_translation, mock_embedding, 0.75)]
    mock_db.execute.return_value = mock_result

    with patch.object(
        tm_service.embedding_service, "generate_embedding", new_callable=AsyncMock
    ) as mock_embed:
        mock_embed.return_value = [0.1] * 1536

        suggestions = await tm_service.get_translation_suggestions(
            source_text="strategic planning",
            source_language="en",
            target_language="fr",
            limit=5,
            db=mock_db,
        )

        assert len(suggestions) > 0
        assert suggestions[0]["source_text"] == "Strategic planning"


# Project Statistics Tests
@pytest.mark.asyncio
async def test_get_project_statistics(tm_service, mock_db):
    """Test getting detailed project statistics."""
    # Mock total translations count
    mock_total = MagicMock()
    mock_total.scalar_one.return_value = 10

    # Mock unique sources count
    mock_unique = MagicMock()
    mock_unique.scalar_one.return_value = 8

    # Mock average quality score
    mock_quality = MagicMock()
    mock_quality.scalar_one.return_value = 0.85

    # Mock domains query
    mock_domains = MagicMock()
    mock_domains.all.return_value = [("job_title", 5), ("job_description", 5)]

    # Mock languages query
    mock_langs = MagicMock()
    mock_langs.all.return_value = [("en", "fr", 10)]

    # Set up execute to return different mocks for each query
    mock_db.execute.side_effect = [
        mock_total,
        mock_unique,
        mock_quality,
        mock_domains,
        mock_langs,
    ]

    stats = await tm_service.get_project_statistics(
        project_id=1,
        db=mock_db,
    )

    assert stats["total_translations"] == 10
    assert stats["unique_sources"] == 8
    assert stats["avg_quality_score"] == 0.85
    assert len(stats["domains"]) == 2
    assert "source" in stats["languages"]
    assert "target" in stats["languages"]


@pytest.mark.asyncio
async def test_get_project_statistics_no_db(tm_service):
    """Test getting statistics with no database session."""
    with pytest.raises(ValueError, match="Database session is required"):
        await tm_service.get_project_statistics(
            project_id=1,
            db=None,
        )


# Translation Quality Update Tests
@pytest.mark.asyncio
async def test_update_translation_quality_success(
    tm_service, mock_db, sample_translation
):
    """Test updating translation quality scores."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = sample_translation
    mock_db.execute.return_value = mock_result

    result = await tm_service.update_translation_quality(
        memory_id=1,
        quality_score=0.98,
        confidence_score=0.95,
        feedback="Excellent translation",
        updated_by=2,
        db=mock_db,
    )

    assert result is True
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_update_translation_quality_not_found(tm_service, mock_db):
    """Test updating quality for non-existent translation."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = mock_result

    result = await tm_service.update_translation_quality(
        memory_id=999,
        quality_score=0.98,
        db=mock_db,
    )

    assert result is False
    mock_db.commit.assert_not_called()


@pytest.mark.asyncio
async def test_update_translation_quality_no_db(tm_service):
    """Test updating quality with no database session."""
    with pytest.raises(ValueError, match="Database session is required"):
        await tm_service.update_translation_quality(
            memory_id=1,
            quality_score=0.98,
            db=None,
        )


# Delete Translation Memory Tests
@pytest.mark.asyncio
async def test_delete_translation_memory_success(
    tm_service, mock_db, sample_translation
):
    """Test deleting a translation memory entry."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = sample_translation
    mock_db.execute.return_value = mock_result

    result = await tm_service.delete_translation_memory(
        memory_id=1,
        db=mock_db,
    )

    assert result is True
    mock_db.delete.assert_called_once_with(sample_translation)
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_delete_translation_memory_not_found(tm_service, mock_db):
    """Test deleting non-existent translation."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = mock_result

    result = await tm_service.delete_translation_memory(
        memory_id=999,
        db=mock_db,
    )

    assert result is False
    mock_db.delete.assert_not_called()


@pytest.mark.asyncio
async def test_delete_translation_memory_no_db(tm_service):
    """Test deleting with no database session."""
    with pytest.raises(ValueError, match="Database session is required"):
        await tm_service.delete_translation_memory(
            memory_id=1,
            db=None,
        )


# Export Project Translations Tests
@pytest.mark.asyncio
async def test_export_project_translations_with_metadata(
    tm_service, mock_db, sample_translation
):
    """Test exporting project translations with metadata."""
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [sample_translation]
    mock_db.execute.return_value = mock_result

    exported = await tm_service.export_project_translations(
        project_id=1,
        format_type="json",
        include_metadata=True,
        db=mock_db,
    )

    assert exported["total"] == 1
    assert exported["format"] == "json"
    assert len(exported["translations"]) == 1
    assert "metadata" in exported["translations"][0]
    assert exported["translations"][0]["source_text"] == "Strategic planning"


@pytest.mark.asyncio
async def test_export_project_translations_without_metadata(
    tm_service, mock_db, sample_translation
):
    """Test exporting project translations without metadata."""
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [sample_translation]
    mock_db.execute.return_value = mock_result

    exported = await tm_service.export_project_translations(
        project_id=1,
        format_type="csv",
        include_metadata=False,
        db=mock_db,
    )

    assert exported["total"] == 1
    assert exported["format"] == "csv"
    assert "metadata" not in exported["translations"][0]


@pytest.mark.asyncio
async def test_export_project_translations_no_db(tm_service):
    """Test exporting with no database session."""
    with pytest.raises(ValueError, match="Database session is required"):
        await tm_service.export_project_translations(
            project_id=1,
            db=None,
        )


# Update Usage Stats Tests
@pytest.mark.asyncio
async def test_update_usage_stats_used(tm_service, mock_db, sample_translation):
    """Test updating usage statistics when translation is used."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = sample_translation
    mock_db.execute.return_value = mock_result

    result = await tm_service.update_usage_stats(
        tm_id=1,
        used_translation=True,
        db=mock_db,
    )

    assert result is True
    # Usage count should increment
    assert sample_translation.usage_count == 6
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_update_usage_stats_not_used(tm_service, mock_db, sample_translation):
    """Test updating stats when translation is not used."""
    original_usage = sample_translation.usage_count
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = sample_translation
    mock_db.execute.return_value = mock_result

    result = await tm_service.update_usage_stats(
        tm_id=1,
        used_translation=False,
        db=mock_db,
    )

    assert result is True
    # Usage count should not increment
    assert sample_translation.usage_count == original_usage
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_add_translation_memory_embedding_failure(tm_service, mock_db):
    """Test adding translation when embedding generation fails."""
    with patch.object(
        tm_service.embedding_service,
        "generate_embedding",
        side_effect=Exception("Embedding error"),
    ):
        with pytest.raises(Exception, match="Embedding error"):
            await tm_service.add_translation_memory(
                project_id=1,
                source_text="test",
                target_text="test_fr",
                source_language="en",
                target_language="fr",
                db=mock_db,
            )

        # Should rollback on error
        mock_db.rollback.assert_called_once()

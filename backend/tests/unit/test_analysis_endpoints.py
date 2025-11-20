"""
Tests for job analysis API endpoints.
"""

import pytest
from unittest.mock import Mock, AsyncMock
from httpx import AsyncClient, ASGITransport

from jd_ingestion.api.main import app


@pytest.fixture
def mock_job_analysis_service():
    """Mock job analysis service."""
    service = Mock()
    service.compare_jobs = AsyncMock()
    service.analyze_skill_gap = AsyncMock()
    service.get_career_recommendations = AsyncMock()
    service.batch_compare_jobs = AsyncMock()
    return service


class TestJobAnalysisEndpoints:
    """Test job analysis endpoints."""

    @pytest.mark.asyncio
    async def test_compare_jobs_success(self):
        """Test successful job comparison."""
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service

        mock_service = Mock()
        mock_service.compare_jobs = AsyncMock(
            return_value={
                "job_a": {"id": 1, "title": "Job A", "classification": "EX-01"},
                "job_b": {"id": 2, "title": "Job B", "classification": "EX-02"},
                "analyses": {
                    "similarity": {
                        "overall_similarity": 0.85,
                        "section_similarities": {
                            "general_accountability": 0.90,
                            "specific_accountabilities": 0.80,
                        },
                    }
                },
                "overall_similarity_score": 0.85,
            }
        )

        app.dependency_overrides[get_job_analysis_service] = lambda: mock_service

        comparison_data = {
            "job_a_id": 1,
            "job_b_id": 2,
            "comparison_types": ["similarity"],
            "include_details": True,
        }

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post("/api/analysis/compare", json=comparison_data)

            assert response.status_code == 200
            data = response.json()
            assert data["overall_similarity_score"] == 0.85
            assert "analyses" in data
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_compare_jobs_not_found(self):
        """Test job comparison with non-existent job."""
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service

        mock_service = Mock()
        mock_service.compare_jobs = AsyncMock(
            side_effect=ValueError("One or both jobs not found")
        )

        app.dependency_overrides[get_job_analysis_service] = lambda: mock_service

        comparison_data = {"job_a_id": 999, "job_b_id": 1000}

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post("/api/analysis/compare", json=comparison_data)

            assert response.status_code == 400
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_compare_jobs_invalid_data(self):
        """Test job comparison with invalid data."""
        comparison_data = {"job_a_id": "invalid", "job_b_id": 2}  # Should be int

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post("/api/analysis/compare", json=comparison_data)

            assert response.status_code == 422
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_analyze_skill_gap_success(self):
        """Test successful skill gap analysis."""
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service

        mock_service = Mock()
        # The skill-gap endpoint actually calls compare_jobs with skill_gap analysis type
        mock_service.compare_jobs = AsyncMock(
            return_value={
                "analyses": {
                    "skill_gap": {
                        "current_job_id": 1,
                        "target_job_id": 2,
                        "skill_gaps": [
                            {
                                "skill": "Python Programming",
                                "current_level": "intermediate",
                                "required_level": "advanced",
                                "gap_score": 0.3,
                            }
                        ],
                        "development_suggestions": [
                            "Complete advanced Python certification",
                            "Work on machine learning projects",
                        ],
                    }
                }
            }
        )

        app.dependency_overrides[get_job_analysis_service] = lambda: mock_service

        skill_gap_data = {"job_a_id": 1, "job_b_id": 2, "include_suggestions": True}

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post("/api/analysis/skill-gap", json=skill_gap_data)

            assert response.status_code == 200

            data = response.json()
            assert len(data["skill_gaps"]) == 1
            assert len(data["development_suggestions"]) == 2
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_get_career_recommendations_success(self):
        """Test successful career path recommendations."""
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service

        mock_service = Mock()
        # The endpoint is called career-paths, not career-recommendations
        mock_service.get_career_paths = AsyncMock(
            return_value={
                "job_id": 1,
                "career_paths": [
                    {
                        "target_job_id": 2,
                        "target_job_title": "Senior Data Scientist",
                        "feasibility_score": 0.85,
                        "progression_type": "vertical",
                        "timeline_months": 12,
                        "key_requirements": [
                            "Advanced statistics knowledge",
                            "Machine learning expertise",
                        ],
                    }
                ],
                "total_paths": 1,
            }
        )

        app.dependency_overrides[get_job_analysis_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/analysis/career-paths/1")

            assert response.status_code == 200

            data = response.json()
            assert len(data["career_paths"]) == 1
            assert data["career_paths"][0]["feasibility_score"] == 0.85
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_get_career_recommendations_with_filters(self):
        """Test career recommendations with query filters."""
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service

        mock_service = Mock()
        mock_service.get_career_paths = AsyncMock(
            return_value={
                "job_id": 1,
                "career_paths": [],
                "total_paths": 0,
            }
        )

        app.dependency_overrides[get_job_analysis_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/analysis/career-paths/1?limit=5")

            assert response.status_code == 200
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_batch_compare_jobs_success(self):
        """Test successful batch job comparison."""
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service

        mock_service = Mock()
        # Batch compare loops through job IDs and calls compare_jobs for each
        # It needs job_b with title and classification fields
        mock_service.compare_jobs = AsyncMock(
            return_value={
                "job_b": {"title": "Test Job Title", "classification": "EX-01"},
                "analyses": {
                    "similarity": {
                        "overall_similarity": 0.85,
                    }
                },
            }
        )

        app.dependency_overrides[get_job_analysis_service] = lambda: mock_service

        batch_data = {
            "base_job_id": 1,
            "comparison_job_ids": [2, 3],
            "comparison_type": "similarity",
            "limit": 10,
        }

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post("/api/analysis/batch-compare", json=batch_data)

            assert response.status_code == 200

            data = response.json()
            assert len(data["results"]) == 2
            assert data["base_job_id"] == 1
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_batch_compare_limit_validation(self):
        """Test batch comparison with limit validation."""
        batch_data = {
            "base_job_id": 1,
            "comparison_job_ids": list(range(2, 100)),  # Too many IDs
            "limit": 100,  # Exceeds max limit of 50
        }

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post("/api/analysis/batch-compare", json=batch_data)

            assert response.status_code == 422
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_compare_jobs_service_error(self):
        """Test handling service errors in job comparison."""
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service

        mock_service = Mock()
        mock_service.compare_jobs = AsyncMock(side_effect=Exception("Service error"))

        app.dependency_overrides[get_job_analysis_service] = lambda: mock_service

        comparison_data = {"job_a_id": 1, "job_b_id": 2}

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post("/api/analysis/compare", json=comparison_data)

            assert response.status_code == 500
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_skill_gap_analysis_no_suggestions(self):
        """Test skill gap analysis without development suggestions."""
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service

        mock_service = Mock()
        # The skill-gap endpoint actually calls compare_jobs with skill_gap analysis type
        mock_service.compare_jobs = AsyncMock(
            return_value={
                "analyses": {
                    "skill_gap": {
                        "current_job_id": 1,
                        "target_job_id": 2,
                        "skill_gaps": [],
                        "development_suggestions": [],
                    }
                }
            }
        )

        app.dependency_overrides[get_job_analysis_service] = lambda: mock_service

        skill_gap_data = {"job_a_id": 1, "job_b_id": 2, "include_suggestions": False}

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post("/api/analysis/skill-gap", json=skill_gap_data)

            assert response.status_code == 200

            data = response.json()
            assert len(data["skill_gaps"]) == 0
            assert len(data["development_suggestions"]) == 0
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_career_recommendations_not_found(self):
        """Test career recommendations for non-existent job."""
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service

        mock_service = Mock()
        # The endpoint raises 400 when ValueError is raised
        mock_service.get_career_paths = AsyncMock(
            side_effect=ValueError("Job not found")
        )

        app.dependency_overrides[get_job_analysis_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/analysis/career-paths/999")

            assert response.status_code == 400
        finally:
            app.dependency_overrides.clear()

    def test_job_comparison_request_validation(self):
        """Test JobComparisonRequest model validation."""
        from jd_ingestion.api.endpoints.analysis import JobComparisonRequest

        # Valid request
        valid_request = JobComparisonRequest(
            job_a_id=1,
            job_b_id=2,
            comparison_types=["similarity", "skill_gap"],
            include_details=True,
        )
        assert valid_request.job_a_id == 1
        assert len(valid_request.comparison_types) == 2

        # Default values
        minimal_request = JobComparisonRequest(job_a_id=1, job_b_id=2)
        assert minimal_request.comparison_types == [
            "similarity",
            "skill_gap",
            "requirements",
        ]
        assert minimal_request.include_details is True

    def test_batch_comparison_request_validation(self):
        """Test BatchComparisonRequest model validation."""
        from jd_ingestion.api.endpoints.analysis import BatchComparisonRequest

        # Valid request
        valid_request = BatchComparisonRequest(
            base_job_id=1,
            comparison_job_ids=[2, 3, 4],
            comparison_type="similarity",
            limit=10,
        )
        assert valid_request.base_job_id == 1
        assert len(valid_request.comparison_job_ids) == 3

        # Test limit validation (should be ≤ 50)
        with pytest.raises(ValueError):
            BatchComparisonRequest(base_job_id=1, comparison_job_ids=[2, 3], limit=100)

    def test_skill_gap_request_validation(self):
        """Test SkillGapRequest model validation."""
        from jd_ingestion.api.endpoints.analysis import SkillGapRequest

        # Valid request
        valid_request = SkillGapRequest(
            job_a_id=1, job_b_id=2, include_suggestions=True
        )
        assert valid_request.job_a_id == 1
        assert valid_request.include_suggestions is True

        # Default values
        minimal_request = SkillGapRequest(job_a_id=1, job_b_id=2)
        assert minimal_request.include_suggestions is True


class TestAnalysisEndpointsIntegration:
    """Integration tests for analysis endpoints."""

    @pytest.mark.asyncio
    async def test_compare_jobs_with_database(self):
        """Test job comparison with database session."""
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service

        mock_service = Mock()
        mock_service.compare_jobs = AsyncMock(
            return_value={
                "job_a": {"id": 1, "title": "Job A", "classification": "EX-01"},
                "job_b": {"id": 2, "title": "Job B", "classification": "EX-02"},
                "analyses": {"similarity": {"overall_similarity": 0.75}},
                "overall_similarity_score": 0.75,
            }
        )

        app.dependency_overrides[get_job_analysis_service] = lambda: mock_service

        comparison_data = {"job_a_id": 1, "job_b_id": 2}

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post("/api/analysis/compare", json=comparison_data)

            assert response.status_code == 200
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_multiple_comparison_types(self):
        """Test job comparison with multiple analysis types."""
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service

        mock_service = Mock()
        mock_service.compare_jobs = AsyncMock(
            return_value={
                "job_a": {"id": 1, "title": "Job A", "classification": "EX-01"},
                "job_b": {"id": 2, "title": "Job B", "classification": "EX-02"},
                "analyses": {
                    "similarity": {"overall_similarity": 0.85},
                    "skill_gap": {"gaps": 3},
                    "requirements": {"match_percentage": 0.78},
                },
                "overall_similarity_score": 0.85,
            }
        )

        app.dependency_overrides[get_job_analysis_service] = lambda: mock_service

        comparison_data = {
            "job_a_id": 1,
            "job_b_id": 2,
            "comparison_types": ["similarity", "skill_gap", "requirements"],
            "include_details": True,
        }

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post("/api/analysis/compare", json=comparison_data)

            assert response.status_code == 200

            data = response.json()
            assert "analyses" in data
            assert "similarity" in data["analyses"]
            assert "skill_gap" in data["analyses"]
            assert "requirements" in data["analyses"]
        finally:
            app.dependency_overrides.clear()

"""
Integration tests for Lightcast API Client.

These tests verify the Lightcast client's integration with the API,
including authentication, skills extraction, and job title standardization.
"""

import pytest
from unittest.mock import Mock, patch
from datetime import datetime

import httpx

from jd_ingestion.services.lightcast_client import (
    LightcastClient,
    LightcastAuthToken,
    ExtractedSkill,
    get_lightcast_client,
    close_lightcast_client,
)


@pytest.fixture
def mock_token():
    """Mock authentication token."""
    return {
        "access_token": "test_access_token_12345",
        "token_type": "Bearer",
        "expires_in": 3600,
    }


@pytest.fixture
def mock_skills_response():
    """Mock skills extraction API response."""
    return {
        "data": [
            {
                "skill": {
                    "id": "KS120076FGP5WGWYMP0F",
                    "name": "Python",
                    "type": "Hard Skill",
                },
                "confidence": 0.95,
            },
            {
                "skill": {
                    "id": "KS125LS6N7WP4S6SFTCK",
                    "name": "SQL",
                    "type": "Hard Skill",
                },
                "confidence": 0.88,
            },
            {
                "skill": {
                    "id": "KS126XS6CQCFGC3NG79J",
                    "name": "Communication",
                    "type": "Soft Skill",
                },
                "confidence": 0.75,
            },
        ]
    }


@pytest.fixture
def mock_titles_response():
    """Mock job titles API response."""
    return {
        "data": [
            {
                "id": "15-1252.00",
                "title": "Software Developer",
                "confidence": 0.92,
                "description": "Research, design, and develop computer and network software",
            },
            {
                "id": "15-1253.00",
                "title": "Software Quality Assurance Analyst",
                "confidence": 0.78,
                "description": "Develop and execute software tests",
            },
            {
                "id": "15-1254.00",
                "title": "Web Developer",
                "confidence": 0.65,
                "description": "Design and create websites",
            },
        ]
    }


class TestLightcastAuthToken:
    """Test LightcastAuthToken model."""

    def test_token_initialization(self, mock_token):
        """Test token initialization with expiration calculation."""
        token = LightcastAuthToken(**mock_token)

        assert token.access_token == "test_access_token_12345"
        assert token.token_type == "Bearer"
        assert token.expires_in == 3600
        assert token.expires_at is not None
        assert isinstance(token.expires_at, datetime)

    def test_token_is_not_expired(self, mock_token):
        """Test token expiration check for valid token."""
        token = LightcastAuthToken(**mock_token)
        assert not token.is_expired()

    def test_token_is_expired(self, mock_token):
        """Test token expiration check for expired token."""
        # Set expiration time in the past
        mock_token["expires_in"] = -3600
        token = LightcastAuthToken(**mock_token)
        assert token.is_expired()

    def test_token_expires_at_none(self, mock_token):
        """Test token expiration when expires_at is None."""
        token = LightcastAuthToken(**mock_token)
        token.expires_at = None
        assert token.is_expired()


class TestExtractedSkill:
    """Test ExtractedSkill model."""

    def test_skill_initialization(self):
        """Test skill model initialization."""
        skill = ExtractedSkill(
            id="KS120076FGP5WGWYMP0F",
            name="Python",
            confidence=0.95,
            type="Hard Skill",
        )

        assert skill.id == "KS120076FGP5WGWYMP0F"
        assert skill.name == "Python"
        assert skill.confidence == 0.95
        assert skill.type == "Hard Skill"

    def test_skill_without_type(self):
        """Test skill model without type field."""
        skill = ExtractedSkill(
            id="KS120076FGP5WGWYMP0F", name="Python", confidence=0.95
        )

        assert skill.id == "KS120076FGP5WGWYMP0F"
        assert skill.name == "Python"
        assert skill.confidence == 0.95
        assert skill.type is None


class TestLightcastClient:
    """Test LightcastClient integration."""

    @pytest.fixture
    def client(self):
        """Create a Lightcast client instance."""
        return LightcastClient()

    async def test_client_initialization(self, client):
        """Test client initialization."""
        assert client.client_id is not None
        assert client.client_secret is not None
        assert client.scope == "emsi_open"
        assert client._token is None
        assert client._http_client is None

    async def test_get_http_client(self, client):
        """Test HTTP client creation."""
        http_client = await client._get_http_client()

        assert http_client is not None
        assert isinstance(http_client, httpx.AsyncClient)
        assert client._http_client is not None

    async def test_close_http_client(self, client):
        """Test HTTP client cleanup."""
        await client._get_http_client()
        assert client._http_client is not None

        await client.close()
        assert client._http_client is None

    @patch("httpx.AsyncClient.post")
    async def test_authenticate_success(self, mock_post, client, mock_token):
        """Test successful authentication."""
        mock_response = Mock()
        mock_response.json.return_value = mock_token
        mock_response.raise_for_status = Mock()
        mock_post.return_value = mock_response

        token = await client._authenticate()

        assert token is not None
        assert token.access_token == "test_access_token_12345"
        assert not token.is_expired()
        mock_post.assert_called_once()

    @patch("httpx.AsyncClient.post")
    async def test_authenticate_failure(self, mock_post, client):
        """Test authentication failure."""
        mock_post.side_effect = httpx.HTTPError("Authentication failed")

        with pytest.raises(httpx.HTTPError):
            await client._authenticate()

    @patch("httpx.AsyncClient.post")
    async def test_get_valid_token_creates_new(self, mock_post, client, mock_token):
        """Test getting valid token creates new token when none exists."""
        mock_response = Mock()
        mock_response.json.return_value = mock_token
        mock_response.raise_for_status = Mock()
        mock_post.return_value = mock_response

        token = await client._get_valid_token()

        assert token == "test_access_token_12345"
        assert client._token is not None

    @patch("httpx.AsyncClient.post")
    async def test_get_valid_token_reuses_valid(self, mock_post, client, mock_token):
        """Test getting valid token reuses existing valid token."""
        # Set up an existing valid token
        client._token = LightcastAuthToken(**mock_token)

        token = await client._get_valid_token()

        assert token == "test_access_token_12345"
        mock_post.assert_not_called()  # Should not re-authenticate

    @patch("httpx.AsyncClient.post")
    async def test_get_valid_token_refreshes_expired(
        self, mock_post, client, mock_token
    ):
        """Test getting valid token refreshes expired token."""
        # Set up an expired token
        expired_token = mock_token.copy()
        expired_token["expires_in"] = -3600
        client._token = LightcastAuthToken(**expired_token)

        mock_response = Mock()
        mock_response.json.return_value = mock_token
        mock_response.raise_for_status = Mock()
        mock_post.return_value = mock_response

        token = await client._get_valid_token()

        assert token == "test_access_token_12345"
        mock_post.assert_called_once()  # Should re-authenticate

    @patch("httpx.AsyncClient.request")
    @patch("httpx.AsyncClient.post")
    async def test_make_request_success(
        self, mock_post, mock_request, client, mock_token
    ):
        """Test making a successful authenticated request."""
        # Setup authentication
        auth_response = Mock()
        auth_response.json.return_value = mock_token
        auth_response.raise_for_status = Mock()
        mock_post.return_value = auth_response

        # Setup API request
        api_response = Mock()
        api_response.json.return_value = {"data": "test_data"}
        api_response.raise_for_status = Mock()
        mock_request.return_value = api_response

        result = await client._make_request("GET", "https://api.test.com/endpoint")

        assert result == {"data": "test_data"}
        mock_request.assert_called_once()
        # Verify Authorization header was added
        call_kwargs = mock_request.call_args[1]
        assert "Authorization" in call_kwargs["headers"]
        assert (
            call_kwargs["headers"]["Authorization"] == "Bearer test_access_token_12345"
        )

    @patch("httpx.AsyncClient.request")
    @patch("httpx.AsyncClient.post")
    async def test_make_request_retries_on_401(
        self, mock_post, mock_request, client, mock_token
    ):
        """Test request retries on 401 Unauthorized."""
        # Setup authentication
        auth_response = Mock()
        auth_response.json.return_value = mock_token
        auth_response.raise_for_status = Mock()
        mock_post.return_value = auth_response

        # First request returns 401, second succeeds
        error_response = Mock()
        error_response.status_code = 401
        http_error = httpx.HTTPStatusError(
            "Unauthorized", request=Mock(), response=error_response
        )

        success_response = Mock()
        success_response.json.return_value = {"data": "success"}
        success_response.raise_for_status = Mock()

        mock_request.side_effect = [http_error, success_response]

        result = await client._make_request("GET", "https://api.test.com/endpoint")

        assert result == {"data": "success"}
        assert mock_request.call_count == 2  # Retried once

    @patch("httpx.AsyncClient.request")
    @patch("httpx.AsyncClient.post")
    async def test_extract_skills_success(
        self, mock_post, mock_request, client, mock_token, mock_skills_response
    ):
        """Test successful skills extraction."""
        # Setup authentication
        auth_response = Mock()
        auth_response.json.return_value = mock_token
        auth_response.raise_for_status = Mock()
        mock_post.return_value = auth_response

        # Setup API request
        api_response = Mock()
        api_response.json.return_value = mock_skills_response
        api_response.raise_for_status = Mock()
        mock_request.return_value = api_response

        skills = await client.extract_skills(
            "Python developer with SQL experience", confidence_threshold=0.7
        )

        assert len(skills) == 3
        assert all(isinstance(skill, ExtractedSkill) for skill in skills)
        assert skills[0].name == "Python"
        assert skills[0].confidence == 0.95
        assert skills[1].name == "SQL"
        assert skills[2].name == "Communication"

    @patch("httpx.AsyncClient.request")
    @patch("httpx.AsyncClient.post")
    async def test_extract_skills_with_trace_success(
        self, mock_post, mock_request, client, mock_token
    ):
        """Test successful skills extraction with trace."""
        # Setup authentication
        auth_response = Mock()
        auth_response.json.return_value = mock_token
        auth_response.raise_for_status = Mock()
        mock_post.return_value = auth_response

        # Setup API request
        trace_response = {
            "data": [{"skill": {"name": "Python"}, "trace": {"start": 0, "end": 6}}]
        }
        api_response = Mock()
        api_response.json.return_value = trace_response
        api_response.raise_for_status = Mock()
        mock_request.return_value = api_response

        result = await client.extract_skills_with_trace("Python developer")

        assert "data" in result
        assert len(result["data"]) == 1

    @patch("httpx.AsyncClient.request")
    @patch("httpx.AsyncClient.post")
    async def test_get_skill_info_success(
        self, mock_post, mock_request, client, mock_token
    ):
        """Test getting skill information."""
        # Setup authentication
        auth_response = Mock()
        auth_response.json.return_value = mock_token
        auth_response.raise_for_status = Mock()
        mock_post.return_value = auth_response

        # Setup API request
        skill_info = {
            "id": "KS120076FGP5WGWYMP0F",
            "name": "Python",
            "type": "Hard Skill",
            "description": "A high-level programming language",
        }
        api_response = Mock()
        api_response.json.return_value = skill_info
        api_response.raise_for_status = Mock()
        mock_request.return_value = api_response

        result = await client.get_skill_info("KS120076FGP5WGWYMP0F")

        assert result["id"] == "KS120076FGP5WGWYMP0F"
        assert result["name"] == "Python"
        assert result["type"] == "Hard Skill"

    @patch("httpx.AsyncClient.request")
    @patch("httpx.AsyncClient.post")
    async def test_standardize_title_success(
        self, mock_post, mock_request, client, mock_token, mock_titles_response
    ):
        """Test successful job title standardization."""
        # Setup authentication
        auth_response = Mock()
        auth_response.json.return_value = mock_token
        auth_response.raise_for_status = Mock()
        mock_post.return_value = auth_response

        # Setup API request
        api_response = Mock()
        api_response.json.return_value = mock_titles_response
        api_response.raise_for_status = Mock()
        mock_request.return_value = api_response

        job_description = """
        We are looking for a Python developer to build web applications.
        Responsibilities include writing clean code, testing, and deploying.
        """

        suggestions = await client.standardize_title(job_description, limit=3)

        assert len(suggestions) == 3
        assert suggestions[0]["id"] == "15-1252.00"
        assert suggestions[0]["title"] == "Software Developer"
        assert suggestions[0]["confidence"] == 0.92
        assert "description" in suggestions[0]
        assert suggestions[1]["title"] == "Software Quality Assurance Analyst"
        assert suggestions[2]["title"] == "Web Developer"

    @patch("httpx.AsyncClient.request")
    @patch("httpx.AsyncClient.post")
    async def test_standardize_title_with_limit(
        self, mock_post, mock_request, client, mock_token, mock_titles_response
    ):
        """Test job title standardization respects limit parameter."""
        # Setup authentication
        auth_response = Mock()
        auth_response.json.return_value = mock_token
        auth_response.raise_for_status = Mock()
        mock_post.return_value = auth_response

        # Setup API request
        api_response = Mock()
        api_response.json.return_value = mock_titles_response
        api_response.raise_for_status = Mock()
        mock_request.return_value = api_response

        suggestions = await client.standardize_title(
            "Software developer position", limit=2
        )

        assert len(suggestions) == 2  # Respects limit

    @patch("httpx.AsyncClient.request")
    @patch("httpx.AsyncClient.post")
    async def test_standardize_title_error(
        self, mock_post, mock_request, client, mock_token
    ):
        """Test job title standardization error handling."""
        # Setup authentication
        auth_response = Mock()
        auth_response.json.return_value = mock_token
        auth_response.raise_for_status = Mock()
        mock_post.return_value = auth_response

        # Setup API request to fail
        mock_request.side_effect = httpx.HTTPError("API Error")

        with pytest.raises(httpx.HTTPError):
            await client.standardize_title("Test job description")


class TestLightcastClientSingleton:
    """Test Lightcast client singleton pattern."""

    async def test_get_lightcast_client_creates_instance(self):
        """Test get_lightcast_client creates instance."""
        await close_lightcast_client()  # Ensure clean state

        client1 = await get_lightcast_client()
        assert client1 is not None

    async def test_get_lightcast_client_returns_singleton(self):
        """Test get_lightcast_client returns same instance."""
        await close_lightcast_client()  # Ensure clean state

        client1 = await get_lightcast_client()
        client2 = await get_lightcast_client()
        assert client1 is client2

    async def test_close_lightcast_client_cleanup(self):
        """Test close_lightcast_client cleans up resources."""
        client = await get_lightcast_client()
        await client._get_http_client()  # Create HTTP client

        await close_lightcast_client()

        # Get new client should be different instance
        new_client = await get_lightcast_client()
        assert new_client is not client

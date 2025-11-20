# Standard library imports
import os
import uvicorn
from contextlib import asynccontextmanager

# Third-party imports

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

# Local imports
from . import metadata
from ..config import settings
from ..database.connection import configure_mappers
from ..middleware.analytics_middleware import AnalyticsMiddleware
from ..utils.logging import configure_logging, get_logger
from .endpoints import (
    ai_suggestions,
    analysis,
    analytics,
    auth,
    bilingual_documents,
    content_generation,
    health,
    ingestion,
    jobs,
    performance,
    phase2_monitoring,
    preferences,
    quality,
    rate_limits,
    rlhf,
    saved_searches,
    search,
    # search_analytics consolidated into analytics.py
    tasks,
    templates,
    translation_memory,
    translation_quality,
    websocket,
)
from .v1 import v1_router

# Configure logging
configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan events."""
    # Startup
    logger.info("Starting JDDB - Government Job Description Database API")

    # Ensure SQLAlchemy mappers are configured
    configure_mappers()
    logger.info("Database mappers configured successfully")

    # Database health check
    try:
        from ..database.connection import async_engine
        from sqlalchemy import text

        async with async_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info("✓ Database connection verified")
    except Exception as e:
        logger.error("✗ Database connection failed!")
        logger.error(f"Error: {e}")
        logger.error("\n" + "=" * 70)
        logger.error("DATABASE SETUP REQUIRED")
        logger.error("=" * 70)
        logger.error("Run the database setup script:")
        logger.error("  cd backend && poetry run python scripts/setup_database.py")
        logger.error("\nOr manually:")
        logger.error("  1. Ensure PostgreSQL is running")
        logger.error(
            f"  2. Create database user: {settings.database_sync_url.split('@')[0].split(':')[1]}"
        )
        logger.error("  3. Run: cd backend && poetry run python scripts/init_db.py")
        logger.error("=" * 70 + "\n")
        # Don't exit - allow server to start for better error visibility
        logger.warning(
            "Server will start but API calls will fail until database is configured"
        )

    yield

    # Shutdown
    logger.info("Shutting down JDDB - Government Job Description Database API")


# Create FastAPI app
app = FastAPI(
    title=metadata.API_TITLE,
    description=metadata.API_DESCRIPTION,
    version=metadata.API_VERSION,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
    contact=metadata.API_CONTACT,
    license_info=metadata.API_LICENSE_INFO,
    servers=metadata.API_SERVERS,
)

# Configure CORS
if settings.is_development:
    allow_origins = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:3001",
        "http://localhost:3006",
        "http://localhost:3007",
        "http://localhost:3008",
    ]
    allow_credentials = True
    allow_methods = ["*"]
    allow_headers = ["*"]
    expose_headers = ["*"]
else:
    allow_origins = [
        origin.strip()
        for origin in settings.cors_allowed_origins.split(",")
        if origin.strip()
    ]
    allow_credentials = settings.cors_allow_credentials
    allow_methods = ["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"]
    allow_headers = ["Accept", "Content-Type", "X-API-Key", "X-Session-ID"]
    expose_headers = ["Content-Type", "X-API-Key", "X-Session-ID"]

# Add analytics middleware FIRST (middleware are applied in reverse order)
app.add_middleware(AnalyticsMiddleware, track_all_requests=True)

# Add CORS middleware LAST (so it's applied first in the chain)
# Enhanced for WebKit/Safari compatibility with preflight caching
app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=allow_credentials,
    allow_methods=allow_methods,
    allow_headers=allow_headers,
    expose_headers=expose_headers,
    max_age=600,  # Cache preflight requests for 10 minutes (helps WebKit)
)

# Include API routers
routers = [
    (ingestion.router, "/api/ingestion", ["ingestion"]),
    (jobs.router, "/api/jobs", ["jobs"]),
    (search.router, "/api/search", ["search"]),
    (tasks.router, "/api/tasks", ["tasks"]),
    (analysis.router, "/api/analysis", ["analysis"]),
    (quality.router, "/api/quality", ["quality"]),
    (analytics.router, "/api/analytics", ["analytics"]),
    (performance.router, "/api/performance", ["performance"]),
    (saved_searches.router, "/api/saved-searches", ["saved-searches"]),
    (preferences.router, "/api", ["preferences"]),
    (rate_limits.router, "/api/rate-limits", ["rate-limits"]),
    (health.router, "/api/health", ["health"]),
    (websocket.router, "/api", ["websocket"]),
    (auth.router, "/api", ["authentication"]),
    (phase2_monitoring.router, "/api", ["phase2-monitoring"]),
    (translation_memory.router, "/api", ["translation-memory"]),
    (ai_suggestions.router, "/api", ["ai-suggestions"]),
    (content_generation.router, "/api", ["content-generation"]),
    (templates.router, "/api", ["templates"]),
    (bilingual_documents.router, "/api", ["bilingual-documents"]),
    (translation_quality.router, "/api", ["translation-quality"]),
    (rlhf.router, "/api", ["rlhf"]),
]

for router, prefix, tags in routers:
    app.include_router(router, prefix=prefix, tags=tags)

# Include v1 versioned API (for future-proofing)
# Note: /api routes above are maintained for backward compatibility
# New clients should use /api/v1 endpoints
app.include_router(v1_router, prefix="/api")


def mount_static_files(app: FastAPI):
    """Mount static files for serving the frontend in production."""

    static_dir = os.path.join(
        os.path.dirname(
            os.path.dirname(
                os.path.dirname(
                    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                )
            )
        ),
        "dist",
    )
    if settings.is_production and os.path.exists(static_dir):
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
        logger.info(f"Serving frontend from {static_dir}")
    elif settings.is_production:
        logger.warning(f"Frontend build directory not found: {static_dir}")


# Mount static files
mount_static_files(app)


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler."""
    logger.error(
        "Unhandled exception",
        request_url=str(request.url),
        error=str(exc),
        exc_info=True,
    )

    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": "An unexpected error occurred",
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )

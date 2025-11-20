# backend/src/jd_ingestion/services/search_service.py

from typing import Any, Dict
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select, text

from ..database.models import JobDescription
from ..api.endpoints.search import SearchQuery
from ..api.endpoints.search_utils import get_matching_sections, extract_snippet


class SearchService:
    def __init__(self):
        """Initialize search service without database session.

        Database session is passed to methods per request for async safety.
        """
        pass

    async def fulltext_search(
        self, db: AsyncSession, search_query: SearchQuery
    ) -> Dict[str, Any]:
        """Perform traditional full-text search.

        Args:
            db: Database session (injected per request)
            search_query: Search query parameters

        Returns:
            Dictionary containing search results and metadata
        """
        # Build base query with text search
        base_query = select(
            JobDescription.id,
            JobDescription.job_number,
            JobDescription.title,
            JobDescription.classification,
            JobDescription.language,
            func.ts_rank(
                func.to_tsvector("english", JobDescription.raw_content),
                func.plainto_tsquery("english", search_query.query),
            ).label("rank"),
        ).where(
            func.to_tsvector("english", JobDescription.raw_content).op("@@")(
                func.plainto_tsquery("english", search_query.query)
            )
        )

        # Apply filters
        if search_query.classification:
            base_query = base_query.where(
                JobDescription.classification == search_query.classification
            )
        if search_query.language:
            base_query = base_query.where(
                JobDescription.language == search_query.language
            )

        # Order by relevance and limit results
        base_query = base_query.order_by(text("rank DESC")).limit(search_query.limit)

        # Execute search
        result = await db.execute(base_query)
        search_results = result.fetchall()

        # Get detailed information for each result
        detailed_results = []
        for row in search_results:
            # Get job details
            job_query = select(JobDescription).where(JobDescription.id == row.id)
            job_result = await db.execute(job_query)
            job = job_result.scalar_one()

            # Find matching sections
            matching_sections = await get_matching_sections(
                job_id=row.id, search_query=search_query, db=db
            )

            # Create search result
            detailed_results.append(
                {
                    "job_id": row.id,
                    "job_number": row.job_number,
                    "title": row.title,
                    "classification": row.classification,
                    "language": row.language,
                    "relevance_score": float(row.rank),
                    "matching_sections": matching_sections,
                    "snippet": extract_snippet(
                        str(job.raw_content) if job.raw_content else "",
                        search_query.query,
                    ),
                }
            )

        return {
            "query": search_query.query,
            "search_type": "fulltext",
            "total_results": len(detailed_results),
            "results": detailed_results,
        }

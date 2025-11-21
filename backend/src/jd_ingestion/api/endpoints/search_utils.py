# backend/src/jd_ingestion/api/endpoints/search_utils.py

from typing import Any, Dict, List, TYPE_CHECKING
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from ...database.models import JobSection

if TYPE_CHECKING:
    from .search import SearchQuery


async def get_matching_sections(
    job_id: int, search_query: "SearchQuery", db: AsyncSession
) -> List[Dict[str, Any]]:
    """Get sections that match the search query."""
    matching_sections = []

    if search_query.section_types:
        sections_query = select(JobSection).where(
            JobSection.job_id == job_id,
            JobSection.section_type.in_(search_query.section_types),
        )
    else:
        sections_query = select(JobSection).where(JobSection.job_id == job_id)

    sections_result = await db.execute(sections_query)
    sections = sections_result.scalars().all()

    for section in sections:
        # Simple keyword matching for sections
        section_content_str = (
            str(section.section_content) if section.section_content else ""
        )
        if any(
            word.lower() in section_content_str.lower()
            for word in search_query.query.split()
        ):
            matching_sections.append(
                {
                    "section_type": section.section_type,
                    "section_id": section.id,
                    "snippet": extract_snippet(section_content_str, search_query.query),
                }
            )

    return matching_sections


def extract_snippet(content: str, query: str, max_length: int = 200) -> str:
    """Extract a relevant snippet from content based on search query."""
    if not content or not query:
        return content[:max_length] + "..." if len(content) > max_length else content

    # Find the first occurrence of any query term
    query_terms = query.lower().split()
    content_lower = content.lower()

    best_position = len(content)
    for term in query_terms:
        position = content_lower.find(term)
        if position != -1 and position < best_position:
            best_position = position

    if best_position == len(content):
        # No terms found, return beginning
        return content[:max_length] + "..." if len(content) > max_length else content

    # Extract snippet around the found term
    start = max(0, best_position - max_length // 3)
    end = min(len(content), start + max_length)

    snippet = content[start:end]

    # Add ellipsis if truncated
    if start > 0:
        snippet = "..." + snippet
    if end < len(content):
        snippet = snippet + "..."

    return snippet

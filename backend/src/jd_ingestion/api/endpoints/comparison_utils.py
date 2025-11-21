# backend/src/jd_ingestion/api/endpoints/comparison_utils.py

from typing import Dict, List


def calculate_title_similarity(title1: str, title2: str) -> float:
    """Calculate similarity between two job titles."""
    if not title1 or not title2:
        return 0.0

    words1 = set(title1.lower().split())
    words2 = set(title2.lower().split())

    common = words1 & words2
    total = words1 | words2

    return len(common) / len(total) if total else 0.0


def get_similarity_level(similarity: float) -> str:
    """Get human-readable similarity level."""
    if similarity >= 0.85:
        return "Very High"
    elif similarity >= 0.7:
        return "High"
    elif similarity >= 0.5:
        return "Moderate"
    elif similarity >= 0.3:
        return "Low"
    else:
        return "Very Low"


def generate_comparison_recommendations(
    overall_similarity: float, metadata_comparison: Dict, section_comparison: List
) -> List[str]:
    """Generate recommendations based on comparison results."""
    recommendations = []

    if overall_similarity >= 0.8:
        recommendations.append(
            "These jobs are very similar and likely have significant overlap in responsibilities."
        )
    elif overall_similarity >= 0.6:
        recommendations.append(
            "These jobs have good similarity and may share common skill requirements."
        )
    elif overall_similarity < 0.8:
        recommendations.append(
            "These jobs are quite different and likely require distinct skill sets."
        )

    if not metadata_comparison["classification"]["match"]:
        recommendations.append(
            f"Different classifications ({metadata_comparison['classification']['job1']} vs {metadata_comparison['classification']['job2']}) may indicate different organizational levels."
        )

    missing_sections_job1 = [s for s in section_comparison if s["job2_only"]]
    missing_sections_job2 = [s for s in section_comparison if s["job1_only"]]

    if missing_sections_job1:
        recommendations.append(
            f"Job 1 is missing sections present in Job 2: {', '.join([s['section_type'] for s in missing_sections_job1])}"
        )

    if missing_sections_job2:
        recommendations.append(
            f"Job 2 is missing sections present in Job 1: {', '.join([s['section_type'] for s in missing_sections_job2])}"
        )

    return recommendations

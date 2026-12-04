"""API endpoints for scan history and privacy metrics."""
import logging
from fastapi import APIRouter, Query, HTTPException, Response, status
from backend.schemas.history import HistoryResponse, StatsResponse, PrivacyStats
from backend.database.models import (
    get_history,
    get_privacy_stats,
    get_scan_by_id,
    delete_scan_by_id,
)
from backend.schemas import (
    demonstrate_embedding_relationship,
    demonstrate_referencing_relationship,
    get_mongodb_relationship_summary,
)

logger = logging.getLogger("privacyguard.api.history")

router = APIRouter(prefix="/api", tags=["History & Privacy Metrics"])


@router.get(
    "/history",
    response_model=HistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve recent scan and protection history",
)
async def get_scan_history(
    limit: int = Query(default=20, ge=1, le=100, description="Maximum number of records to return (1-100)"),
) -> HistoryResponse:
    """Retrieve recent safe operational metadata.
    NEVER returns raw text, OCR content, or PII values.
    """
    try:
        records = get_history(limit=limit)
        return HistoryResponse(success=True, history=records)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to retrieve scan history: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve scan history.",
        )


@router.options(
    "/history",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Discover allowed HTTP methods on history collection (204 No Content)",
)
async def options_scan_history() -> Response:
    """Return 204 No Content with Allow header for history endpoints."""
    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
        headers={"Allow": "GET, DELETE, OPTIONS"},
    )


@router.get(
    "/history/{scan_id}",
    status_code=status.HTTP_200_OK,
    summary="Retrieve a single scan history record by ID (200 OK or 404 Not Found)",
)
async def get_scan_history_by_id(scan_id: int):
    """Returns a single scan metadata record or HTTP 404 Not Found."""
    matched = get_scan_by_id(scan_id)
    if not matched:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scan history record '{scan_id}' not found.",
        )
    return {"success": True, "status": 200, "data": matched}


@router.delete(
    "/history/{scan_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a scan history record by ID (204 No Content or 404 Not Found)",
)
async def delete_scan_history_by_id(scan_id: int) -> Response:
    """Delete a scan history record and return HTTP 204 No Content, or 404 if missing."""
    deleted = delete_scan_by_id(scan_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scan history record '{scan_id}' not found.",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/stats",
    response_model=StatsResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve aggregated privacy protection metrics",
)
async def get_stats() -> StatsResponse:
    """Retrieve aggregated data leak prevention metrics.

    'leaks_averted' counts scans where sensitive PII was detected
    AND at least one item was redacted/protected.
    """
    try:
        stats_data = get_privacy_stats()
        return StatsResponse(
            success=True,
            stats=PrivacyStats(**stats_data),
        )
    except Exception as exc:
        logger.error("Failed to compute privacy stats: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to compute privacy statistics.",
        )


@router.get(
    "/mongo/relationships",
    status_code=status.HTTP_200_OK,
    summary="Inspect MongoDB Embedding vs Referencing relationship models",
)
async def get_mongo_relationships():
    """Returns embedded and referenced MongoDB document structures and $lookup architecture."""
    return {
        "status": 200,
        "concept": "Embedding vs referencing relationships",
        "embedded_example": demonstrate_embedding_relationship(),
        "referenced_example": demonstrate_referencing_relationship(),
        "decision_matrix": get_mongodb_relationship_summary(),
    }

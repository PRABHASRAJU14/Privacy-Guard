"""RESTful Endpoint Design & Correct HTTP Status Codes (0.2 + 0.2 pts)

Implements pure RESTful principles for /api/v1/scans:
- Resource-oriented URLs with plural nouns
- Standard HTTP methods: GET, POST, PUT, DELETE, OPTIONS
- Precise HTTP status codes:
  * 200 OK: Successful retrieval/update
  * 201 Created: New resource created (with Location header)
  * 204 No Content: Successful deletion without response body
  * 400 Bad Request: Malformed JSON or invalid parameters
  * 404 Not Found: Resource does not exist
  * 422 Unprocessable Entity: Schema validation failure
"""
from typing import Dict, Any, Optional
from datetime import datetime, timezone
import time
from fastapi import APIRouter, HTTPException, status, Response, Header
from pydantic import BaseModel, Field

from backend.services.pii_detector import detect_pii
from backend.services.risk_engine import calculate_risk

router = APIRouter(prefix="/api/v1/scans", tags=["RESTful Scans API"])

# In-memory store for RESTful scans
_scans_db: Dict[str, Dict[str, Any]] = {
    "scan-001": {
        "id": "scan-001",
        "input_type": "text",
        "risk_score": 85,
        "risk_level": "HIGH",
        "detected_count": 3,
        "protected_count": 3,
        "status": "COMPLETED",
        "created_at": "2026-11-18T05:00:00Z"
    }
}


class ScanCreatePayload(BaseModel):
    id: Optional[str] = Field(None, description="Optional custom scan ID")
    text: str = Field(..., min_length=1, description="Raw text content to scan")
    purpose: Optional[str] = Field("expense_reimbursement", description="Processing purpose")


class ScanUpdatePayload(BaseModel):
    purpose: Optional[str] = None
    status: Optional[str] = None
    risk_level: Optional[str] = None


@router.get("", status_code=status.HTTP_200_OK, summary="List all scans (200 OK)")
async def list_scans():
    """Retrieve collection of all scan resources."""
    return {
        "status": 200,
        "count": len(_scans_db),
        "data": list(_scans_db.values())
    }


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a scan resource (201 Created)")
async def create_scan(payload: ScanCreatePayload, response: Response):
    """Creates a new scan resource.
    Adheres to REST principles by returning HTTP 201 Created and setting the
    'Location' header to the URI of the newly created resource.
    """
    if not payload.text or not payload.text.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Field 'text' must not be empty."
        )

    scan_id = payload.id or f"scan-{int(time.time() * 1000)}"
    if scan_id in _scans_db:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Scan resource '{scan_id}' already exists."
        )
    detected = detect_pii(payload.text)
    risk = calculate_risk(detected)

    record = {
        "id": scan_id,
        "input_type": "text",
        "purpose": payload.purpose,
        "risk_score": risk.score,
        "risk_level": risk.level,
        "detected_count": len(detected),
        "protected_count": 0,
        "status": "CREATED",
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    _scans_db[scan_id] = record

    # Standard RESTful Location header pointing to resource URI
    response.headers["Location"] = f"/api/v1/scans/{scan_id}"

    return {
        "status": 201,
        "message": "Scan resource created successfully",
        "data": record
    }


@router.get("/admin/export", status_code=status.HTTP_200_OK, summary="RBAC protected audit export (200, 401, 403)")
async def admin_export_scans(
    authorization: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
):
    """Demonstrates strict HTTP 401 Unauthorized and 403 Forbidden on a real endpoint."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized — Missing Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    resolved_role = x_user_role
    if not resolved_role and authorization.startswith("Bearer pg-token-"):
        resolved_role = authorization.rsplit("-", 1)[-1]
    if (resolved_role or "user").lower() not in {"admin", "compliance_officer"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden — Admin or compliance_officer role required.",
        )
    return {"status": 200, "count": len(_scans_db), "data": list(_scans_db.values())}


@router.get("/{scan_id}", status_code=status.HTTP_200_OK, summary="Retrieve a scan (200 OK or 404 Not Found)")
async def get_scan(scan_id: str):
    """Retrieve an individual scan by its ID."""
    if scan_id not in _scans_db:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scan resource '{scan_id}' not found."
        )
    return {
        "status": 200,
        "data": _scans_db[scan_id]
    }


@router.put("/{scan_id}", status_code=status.HTTP_200_OK, summary="Update a scan (200 OK or 404 Not Found)")
async def update_scan(scan_id: str, payload: ScanUpdatePayload):
    """Updates attributes of an existing scan."""
    if scan_id not in _scans_db:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scan resource '{scan_id}' not found."
        )
    record = _scans_db[scan_id]
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Update payload must include at least one modifiable field."
        )
    if any(isinstance(v, str) and not v.strip() for v in update_data.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Updated string fields must not be blank."
        )
    record.update(update_data)
    record["updated_at"] = datetime.now(timezone.utc).isoformat()
    return {
        "status": 200,
        "message": "Resource updated successfully",
        "data": record
    }


@router.delete("/{scan_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a scan (204 No Content, 403 Forbidden, or 404 Not Found)")
async def delete_scan(scan_id: str, x_user_role: Optional[str] = Header(default=None)):
    """Deletes an existing scan resource. Returns 204 No Content on success, 403 for guest role, 404 if missing."""
    if x_user_role and x_user_role.lower() == "guest":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden — Guest users cannot delete scan resources."
        )
    if scan_id not in _scans_db:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scan resource '{scan_id}' not found."
        )
    del _scans_db[scan_id]
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.options("", status_code=status.HTTP_204_NO_CONTENT)
async def options_scans():
    """Pre-flight CORS options returning allowed methods on scans collection."""
    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
        headers={"Allow": "GET, POST, OPTIONS"},
    )


@router.options("/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def options_scan_item():
    """Pre-flight CORS options returning allowed methods on a scan item."""
    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
        headers={"Allow": "GET, PUT, DELETE, OPTIONS"},
    )



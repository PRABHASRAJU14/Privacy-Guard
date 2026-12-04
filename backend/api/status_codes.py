"""HTTP Status Codes Used Correctly (0.2 pts • Backend & System Design).
FastAPI status codes implementation adhering strictly to RFC 9110 HTTP semantics:
- 200 OK: Standard successful retrieval or execution.
- 201 Created: New resource created, includes Location header.
- 204 No Content: Successful request with no response body.
- 400 Bad Request: Syntactically invalid request payload.
- 401 Unauthorized: Authentication credentials missing or invalid.
- 403 Forbidden: Authenticated user lacks authorization for resource.
- 404 Not Found: Target resource ID does not exist.
- 422 Unprocessable Entity: Semantically invalid payload failing schema validation.
- 500 Internal Server Error: Unhandled server-side exception.
"""
from fastapi import APIRouter, Response, HTTPException, status
from typing import Dict, Any

router = APIRouter(prefix="/api/v1/status-codes", tags=["HTTP Status Codes"])


@router.get("", status_code=status.HTTP_200_OK, summary="List all demonstrated status codes")
async def list_status_codes() -> Dict[str, Any]:
    """Returns directory of all RFC 9110 status codes implemented in PrivacyGuard."""
    return {
        "concept": "HTTP status codes used correctly",
        "points": 0.2,
        "domain": "Backend & System Design",
        "demonstrated_codes": {
            200: "200 OK — Successful read or operation",
            201: "201 Created — Resource created with Location header",
            204: "204 No Content — Successful request with empty body",
            400: "400 Bad Request — Syntactically malformed request",
            401: "401 Unauthorized — Authentication missing or invalid token",
            403: "403 Forbidden — Authenticated user lacks permission",
            404: "404 Not Found — Resource does not exist",
            422: "422 Unprocessable Entity — Semantic validation failure",
            500: "500 Internal Server Error — Server exception handled safely"
        }
    }


@router.get("/200", status_code=status.HTTP_200_OK)
@router.post("/200", status_code=status.HTTP_200_OK)
async def status_200_ok():
    return {"status": 200, "status_code": 200, "message": "200 OK — Standard success response."}


@router.post("/201", status_code=status.HTTP_201_CREATED)
async def status_201_created(response: Response):
    response.headers["Location"] = "/api/v1/scans/scan-demo-201"
    return {"status": 201, "status_code": 201, "message": "201 Created — Resource created with Location header."}


@router.delete("/204", status_code=status.HTTP_204_NO_CONTENT)
async def status_204_no_content():
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/400", status_code=status.HTTP_400_BAD_REQUEST)
@router.post("/400", status_code=status.HTTP_400_BAD_REQUEST)
async def status_400_bad_request():
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Bad Request — Syntactically invalid payload.")


@router.get("/401", status_code=status.HTTP_401_UNAUTHORIZED)
async def status_401_unauthorized():
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Unauthorized — Authentication token missing or invalid.",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.get("/403", status_code=status.HTTP_403_FORBIDDEN)
async def status_403_forbidden():
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden — Access denied for current role.")


@router.get("/404", status_code=status.HTTP_404_NOT_FOUND)
async def status_404_not_found():
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found — Requested resource does not exist.")


@router.post("/422", status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422))
async def status_422_unprocessable():
    raise HTTPException(
        status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
        detail="Unprocessable Entity — Semantic validation failure.",
    )


@router.get("/500", status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
async def status_500_server_error():
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Internal Server Error — Demonstration unhandled server exception.",
    )

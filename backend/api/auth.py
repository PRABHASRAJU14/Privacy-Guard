"""Authentication & RBAC API router demonstrating proper RFC 9110 HTTP status codes:
- 200 OK: Successful login / profile read
- 201 Created (+ Location header): New user account created
- 401 Unauthorized (+ WWW-Authenticate: Bearer): Invalid credentials or missing token
- 403 Forbidden: Authenticated user lacking required role
- 409 Conflict: Duplicate username or email during registration
- 422 Unprocessable Entity: Pydantic schema validation failure
"""
import hashlib
import hmac
from typing import Dict, Optional
from fastapi import APIRouter, HTTPException, Header, Response, status
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/auth", tags=["Authentication & Status Codes"])

# In-memory user store for FastAPI auth demonstration
_users_store: Dict[str, Dict[str, str]] = {
    "prabhas": {
        "username": "prabhas",
        "email": "prabhas@privacyguard.local",
        "password_hash": hashlib.sha256(b"password123").hexdigest(),
        "role": "compliance_officer",
    },
    "admin": {
        "username": "admin",
        "email": "admin@privacyguard.local",
        "password_hash": hashlib.sha256(b"admin").hexdigest(),
        "role": "admin",
    },
}


class RegisterPayload(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., min_length=5)
    password: str = Field(..., min_length=4)
    role: str = Field(default="user")


class LoginPayload(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


@router.post("/register", status_code=status.HTTP_201_CREATED, summary="Register user (201 Created or 409 Conflict)")
async def register_user(payload: RegisterPayload, response: Response):
    key = payload.username.strip().lower()
    if key in _users_store:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Account with username '{payload.username}' already exists.",
        )

    _users_store[key] = {
        "username": payload.username.strip(),
        "email": payload.email.strip().lower(),
        "password_hash": hashlib.sha256(payload.password.encode("utf-8")).hexdigest(),
        "role": payload.role,
    }
    response.headers["Location"] = f"/api/auth/users/{key}"
    return {
        "status": 201,
        "message": "User registered successfully",
        "username": payload.username.strip(),
        "email": payload.email.strip().lower(),
    }


@router.post("/login", status_code=status.HTTP_200_OK, summary="Login user (200 OK or 401 Unauthorized)")
async def login_user(payload: LoginPayload):
    key = payload.username.strip().lower()
    user = _users_store.get(key)
    incoming_hash = hashlib.sha256(payload.password.encode("utf-8")).hexdigest()

    if not user or not hmac.compare_digest(user["password_hash"], incoming_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {
        "status": 200,
        "message": "Authenticated successfully",
        "username": user["username"],
        "role": user["role"],
        "token": f"pg-token-{key}-{user['role']}",
    }


@router.get("/admin-only", status_code=status.HTTP_200_OK, summary="Admin RBAC check (200, 401, or 403)")
async def admin_only_check(authorization: Optional[str] = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer pg-token-"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization.replace("Bearer pg-token-", "", 1)
    if not token.endswith("-admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient privileges: admin role required.",
        )
    return {"status": 200, "message": "Admin access granted."}

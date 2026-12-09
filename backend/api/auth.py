"""Authentication, Password Hashing (PBKDF2), JWT Issuance/Verification, OAuth & RBAC API router."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode
from fastapi import APIRouter, HTTPException, Header, Query, Response, status
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/auth", tags=["Authentication & Status Codes"])

JWT_SECRET = os.getenv("APP_SECRET_KEY", "privacyguard_jwt_production_secret_key_2026")
PBKDF2_ITERATIONS = 100_000


def hash_password_pbkdf2(password: str, salt_hex: Optional[str] = None) -> Dict[str, Any]:
    """Hash password with salted PBKDF2-HMAC-SHA512 (100,000 iterations)."""
    salt = salt_hex or os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha512", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS, dklen=64)
    return {
        "salt": salt,
        "iterations": PBKDF2_ITERATIONS,
        "hash": dk.hex(),
    }


def verify_password_pbkdf2(password: str, salt: str, stored_hash: str) -> bool:
    """Verify password in constant time using hmac.compare_digest."""
    if not password or not salt or not stored_hash:
        return False
    dk = hashlib.pbkdf2_hmac("sha512", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS, dklen=64).hex()
    return hmac.compare_digest(dk, stored_hash)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def sign_jwt(payload: Dict[str, Any], expires_in_seconds: int = 3600, secret: str = JWT_SECRET) -> str:
    """Issue an RFC 7519 HS256 JWT."""
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    claims = {**payload, "iat": now, "exp": now + expires_in_seconds}
    signing_input = f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode())}.{_b64url_encode(json.dumps(claims, separators=(',', ':')).encode())}"
    sig = hmac.new(secret.encode("utf-8"), signing_input.encode("utf-8"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(sig)}"


def verify_jwt(token: str, secret: str = JWT_SECRET) -> Dict[str, Any]:
    """Verify HS256 JWT signature and expiration."""
    if not token or not isinstance(token, str) or token.count(".") != 2:
        return {"valid": False, "error": "Malformed JWT"}
    h_b64, p_b64, s_b64 = token.split(".")
    try:
        header = json.loads(_b64url_decode(h_b64).decode("utf-8"))
        if header.get("alg") != "HS256":
            return {"valid": False, "error": "Unsupported JWT algorithm"}
        expected_sig = _b64url_encode(
            hmac.new(secret.encode("utf-8"), f"{h_b64}.{p_b64}".encode("utf-8"), hashlib.sha256).digest()
        )
        if not hmac.compare_digest(s_b64, expected_sig):
            return {"valid": False, "error": "Invalid JWT signature"}
        claims = json.loads(_b64url_decode(p_b64).decode("utf-8"))
        if claims.get("exp") and int(claims["exp"]) < int(time.time()):
            return {"valid": False, "error": "JWT expired"}
        return {"valid": True, "payload": claims}
    except Exception:
        return {"valid": False, "error": "Invalid JWT payload"}


def _build_seed_user(username: str, email: str, password: str, role: str) -> Dict[str, Any]:
    hashed = hash_password_pbkdf2(password)
    return {
        "username": username,
        "email": email,
        "salt": hashed["salt"],
        "password_hash": hashed["hash"],
        "role": role,
    }


_users_store: Dict[str, Dict[str, Any]] = {
    "prabhas": _build_seed_user("prabhas", "prabhas@privacyguard.local", "password123", "compliance_officer"),
    "admin": _build_seed_user("admin", "admin@privacyguard.local", "admin", "admin"),
}

_oauth_states: Dict[str, float] = {}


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

    hashed = hash_password_pbkdf2(payload.password)
    _users_store[key] = {
        "username": payload.username.strip(),
        "email": payload.email.strip().lower(),
        "salt": hashed["salt"],
        "password_hash": hashed["hash"],
        "role": payload.role,
    }
    response.headers["Location"] = f"/api/auth/users/{key}"
    return {
        "status": 201,
        "message": "User registered successfully",
        "username": payload.username.strip(),
        "email": payload.email.strip().lower(),
        "token": sign_jwt({"sub": key, "username": payload.username.strip(), "role": payload.role}),
    }


@router.post("/login", status_code=status.HTTP_200_OK, summary="Login user (200 OK or 401 Unauthorized)")
async def login_user(payload: LoginPayload):
    key = payload.username.strip().lower()
    user = _users_store.get(key)
    if not user or not verify_password_pbkdf2(payload.password, user["salt"], user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = sign_jwt({"sub": key, "username": user["username"], "role": user["role"]})
    return {
        "status": 200,
        "message": "Authenticated successfully",
        "username": user["username"],
        "role": user["role"],
        "token": token,
    }


@router.get("/oauth/callback", status_code=status.HTTP_200_OK, summary="Validate OAuth anti-CSRF state and issue JWT")
async def oauth_callback(state: str = Query(...), code: str = Query(default="demo_code"), provider: str = Query(default="google")):
    created = _oauth_states.pop(state, None)
    if created is None or (time.time() - created) > 600:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OAuth anti-CSRF state token.")
    token = sign_jwt({"sub": f"oauth-{provider}", "username": f"oauth_{provider}_user", "role": "user"})
    return {"status": 200, "provider": provider, "code_received": bool(code), "token": token}


@router.get("/oauth/{provider}", status_code=status.HTTP_200_OK, summary="Initiate OAuth 2.0 flow with anti-CSRF state")
async def oauth_authorize(provider: str):
    prov = provider.lower()
    endpoints = {
        "google": "https://accounts.google.com/o/oauth2/v2/auth",
        "github": "https://github.com/login/oauth/authorize",
    }
    if prov not in endpoints:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported provider '{provider}'")
    state = secrets.token_hex(24)
    _oauth_states[state] = time.time()
    query = urlencode({
        "client_id": f"privacyguard-{prov}-client",
        "redirect_uri": "http://127.0.0.1:8000/api/auth/oauth/callback",
        "response_type": "code",
        "state": state,
    })
    return {"provider": prov, "state": state, "auth_url": f"{endpoints[prov]}?{query}"}


@router.get("/admin-only", status_code=status.HTTP_200_OK, summary="Admin RBAC check (200, 401, or 403)")
async def admin_only_check(authorization: Optional[str] = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization.replace("Bearer ", "", 1).strip()
    verified = verify_jwt(token)
    if not verified.get("valid"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=verified.get("error", "Invalid token."),
            headers={"WWW-Authenticate": "Bearer"},
        )
    role = verified["payload"].get("role")
    if role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient privileges: admin role required.",
        )
    return {"status": 200, "message": "Admin access granted.", "username": verified["payload"].get("username")}

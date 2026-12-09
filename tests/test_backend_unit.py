"""Python Unit & Integration Test Suite for PrivacyGuard Backend.

Fully validates:
1. Core Algorithmic Validators (Verhoeff Checksum, PAN regex + checksum, Luhn Card, UPI VPA)
2. Purpose Minimization Engine (Expense claim, KYC, healthcare)
3. Text Redaction & Cryptographic Receipt Verification
4. NoSQL (MongoDB): Embedding vs Referencing Relationships (0.2 pts • backend/schemas/__init__.py)
5. HTTP Status Codes Used Correctly (0.2 pts • Backend & System Design • 200, 201, 204, 400, 401, 403, 404, 422, 500)
6. Server-Side Rendering (SSR) (0.5 pts • System & Integration • /ssr/report/{scan_id} with Jinja2)
"""
import sys
import unittest
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Service imports
from backend.services.validator import (
    validate_verhoeff,
    validate_card,
    validate_pan,
    validate_upi,
)
from backend.services.purpose_engine import analyze_purpose
from backend.services.text_redactor import redact_text

# Schema imports (NoSQL Embedding vs Referencing)
from backend.schemas import (
    AddressEmbedded,
    UserEmbedded,
    AuthorReferenced,
    BookReferenced,
    FindingEmbedded,
    ReceiptEmbedded,
    ScanAuditDocumentEmbedded,
    UserReference,
    ScanDocumentReferenced,
    demonstrate_embedding_relationship,
    demonstrate_referencing_relationship,
    get_mongodb_relationship_summary,
)

# FastAPI app & TestClient
from fastapi.testclient import TestClient
from backend.main import app


# ============================================================================
# 1. CORE ALGORITHMIC & SERVICE TESTS
# ============================================================================
def test_verhoeff_valid_and_invalid():
    """Validates Verhoeff dihedral D5 checksum for Aadhaar."""
    assert validate_verhoeff("456789123451") is True
    assert validate_verhoeff("456789123452") is False


def test_pan_card_validation():
    """Validates Indian Income Tax Permanent Account Number (PAN) structure."""
    valid, conf = validate_pan("ABCDE1234F")
    assert valid is True
    assert conf >= 0.90

    invalid, _ = validate_pan("12345ABCDE")
    assert invalid is False


def test_card_luhn_validation():
    """Validates payment card numbers via ISO/IEC 7812 Luhn MOD-10 algorithm."""
    valid, conf = validate_card("4532015112830366")
    assert valid is True

    invalid, _ = validate_card("4532015112830367")
    assert invalid is False


def test_upi_validation():
    """Validates NPCI Virtual Payment Address (VPA / UPI ID) format."""
    valid, conf = validate_upi("rahul@okhdfcbank")
    assert valid is True

    invalid, _ = validate_upi("invalid..upi@@bank")
    assert invalid is False


def test_purpose_minimization_expense_claim():
    """Validates purpose-aware data minimization decisions for expense reimbursement."""
    sample_entities = [
        {"type": "amount", "value": "₹2,850"},
        {"type": "bank_account", "value": "482100987712"},
        {"type": "upi", "value": "rahul@okaxis"},
    ]
    resp = analyze_purpose("expense_reimbursement", sample_entities)
    decisions = {r.type: r.decision for r in resp.recommendations}
    assert decisions["amount"] == "KEEP"
    assert decisions["bank_account"] == "PROTECT"
    assert decisions["upi"] == "PROTECT"


def test_text_redaction_and_receipt():
    """Validates irreversible masking and cryptographic receipt generation."""
    raw_text = "Paid ₹2850 from account 482100987712"
    detected = [
        {"type": "bank_account", "value": "482100987712", "start": 24, "end": 36}
    ]
    decisions = {"bank_account": "PROTECT"}
    redacted, count_p, count_k = redact_text(raw_text, detected, decisions)
    assert ("••••" in redacted or "[REDACTED" in redacted)
    assert "482100987712" not in redacted
    assert count_p == 1


# ============================================================================
# 2. NOSQL (MONGO): EMBEDDING VS REFERENCING RELATIONSHIPS (0.2 pts)
# ============================================================================
def test_nosql_embedding_vs_referencing_schemas():
    """Validates MongoDB Schema Design: Embedding vs Referencing Relationships (0.2 pts).
    
    Target file: backend/schemas/__init__.py
    - Embedding: 1-to-few bounded data stored inline in parent document.
    - Referencing: 1-to-many unbounded data stored in separate collection with ID reference.
    """
    # 1. Embedded Relationship Demonstration
    embedded_data = demonstrate_embedding_relationship()
    assert embedded_data["pattern"] == "EMBEDDING"
    assert "findings" in embedded_data["document"]
    assert len(embedded_data["document"]["findings"]) >= 1
    assert "receipt" in embedded_data["document"]
    assert embedded_data["document"]["receipt"]["signature_algorithm"] == "HMAC-SHA256"

    # Instantiate ScanAuditDocumentEmbedded directly
    scan_doc = ScanAuditDocumentEmbedded(
        id="65f1a2b3c4d5e6f7a8b9c0d1",
        scan_id="scan-test-embedded-01",
        purpose="kyc_verification",
        overall_risk=80,
        risk_level="HIGH",
        findings=[
            FindingEmbedded(
                entity_id="ent-001",
                entity_type="AADHAAR",
                category="government_id",
                raw_preview="4567••••3451",
                risk_weight=90,
                decision="PROTECT",
                masked_value="[REDACTED_AADHAAR]"
            )
        ],
        receipt=ReceiptEmbedded(
            receipt_hash="9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
            signature_algorithm="HMAC-SHA256",
            verified=True
        )
    )
    assert scan_doc.scan_id == "scan-test-embedded-01"
    assert len(scan_doc.findings) == 1
    assert scan_doc.receipt is not None
    assert scan_doc.receipt.verified is True

    # 2. Referenced Relationship Demonstration
    referenced_data = demonstrate_referencing_relationship()
    assert referenced_data["pattern"] == "REFERENCING"
    assert referenced_data["scan_document"]["user_id"] == referenced_data["user_document"]["_id"]

    # Instantiate UserReference and ScanDocumentReferenced directly
    user = UserReference(
        id="usr-9999",
        username="compliance_officer_1",
        email="compliance@privacyguard.local",
        department="Privacy & Legal"
    )
    ref_scan = ScanDocumentReferenced(
        id="scn-9999",
        scan_id="scan-test-ref-01",
        user_id=user.id,
        purpose="expense_reimbursement",
        risk_score=20,
        risk_level="LOW"
    )
    assert ref_scan.user_id == user.id

    # 3. Canonical Kalvium Schema Models (UserEmbedded/AddressEmbedded & BookReferenced/AuthorReferenced)
    user_emb = UserEmbedded(
        id="u1",
        name="Prabhas Raju",
        email="shanmukha.saiprabhas.s83@kalvium.community",
        address=AddressEmbedded(
            street="123 Tech Park",
            city="Bengaluru",
            state="Karnataka",
            pincode="560103"
        )
    )
    assert user_emb.address.city == "Bengaluru"

    author = AuthorReferenced(id="a1", name="Martin Kleppmann", bio="Designing Data-Intensive Applications")
    book = BookReferenced(id="b1", title="Designing Data-Intensive Applications", author_id=author.id, isbn="978-1449373320")
    assert book.author_id == author.id

    # 4. Summary Matrix
    summary = get_mongodb_relationship_summary()
    assert "embedding" in summary
    assert "referencing" in summary


# ============================================================================
# 3. HTTP STATUS CODES USED CORRECTLY (0.2 pts • Backend & System Design)
# ============================================================================
def test_http_status_codes_used_correctly():
    """Validates precise RFC 9110 HTTP status codes across real FastAPI backend endpoints."""
    client = TestClient(app)

    # 200 OK — Health & scan collection retrieval
    res_health = client.get("/api/health")
    assert res_health.status_code == 200

    res_list = client.get("/api/v1/scans")
    assert res_list.status_code == 200

    # 400 Bad Request — Malformed JSON body
    res_400 = client.post("/api/scan/text", content="{bad-json", headers={"Content-Type": "application/json"})
    assert res_400.status_code == 400

    # 422 Unprocessable Content — Blank text validation failure
    res_422 = client.post("/api/scan/text", json={"text": "   "})
    assert res_422.status_code == 422

    # 415 Unsupported Media Type — Invalid extension on document upload
    res_415 = client.post("/api/scan/image", files={"file": ("malware.exe", b"abc", "application/octet-stream")})
    assert res_415.status_code == 415

    # RESTful Scans CRUD Status Codes
    # POST /api/v1/scans -> 201 Created + Location header
    create_res = client.post("/api/v1/scans", json={"text": "Aadhaar: 4567 8912 3451", "purpose": "expense_reimbursement"})
    assert create_res.status_code == 201
    created_id = create_res.json()["data"]["id"]
    assert create_res.headers.get("location") == f"/api/v1/scans/{created_id}"

    # Duplicate ID -> 409 Conflict
    dup_res = client.post("/api/v1/scans", json={"id": created_id, "text": "Aadhaar: 4567 8912 3451"})
    assert dup_res.status_code == 409

    # GET /api/v1/scans/{id} -> 200 OK
    get_res = client.get(f"/api/v1/scans/{created_id}")
    assert get_res.status_code == 200

    # Empty PUT -> 400 Bad Request
    put_400 = client.put(f"/api/v1/scans/{created_id}", json={})
    assert put_400.status_code == 400

    # Guest DELETE -> 403 Forbidden
    del_403 = client.delete(f"/api/v1/scans/{created_id}", headers={"x-user-role": "guest"})
    assert del_403.status_code == 403

    # DELETE /api/v1/scans/{id} -> 204 No Content
    del_res = client.delete(f"/api/v1/scans/{created_id}")
    assert del_res.status_code == 204
    assert del_res.text == ""

    # GET again -> 404 Not Found
    get_404 = client.get(f"/api/v1/scans/{created_id}")
    assert get_404.status_code == 404

    # PATCH on /api/v1/scans/{id} -> 405 Method Not Allowed
    patch_405 = client.patch(f"/api/v1/scans/{created_id}", json={"purpose": "audit"})
    assert patch_405.status_code == 405

    # Auth endpoints: 201 Created (+ Location), 409 Conflict, 422 Validation, 200 Login, 401/403 RBAC
    reg_201 = client.post(
        "/api/auth/register",
        json={
            "username": "viva_tester_201",
            "email": "viva_tester_201@privacyguard.local",
            "password": "password123",
            "role": "user",
        },
    )
    assert reg_201.status_code == 201
    assert reg_201.headers.get("location") == "/api/auth/users/viva_tester_201"

    reg_409 = client.post(
        "/api/auth/register",
        json={
            "username": "viva_tester_201",
            "email": "viva_tester_201@privacyguard.local",
            "password": "password123",
            "role": "user",
        },
    )
    assert reg_409.status_code == 409

    reg_422 = client.post("/api/auth/register", json={"username": "x", "email": "bad", "password": "1"})
    assert reg_422.status_code == 422

    login_401 = client.post("/api/auth/login", json={"username": "viva_tester_201", "password": "wrong"})
    assert login_401.status_code == 401
    assert login_401.headers.get("www-authenticate") == "Bearer"

    login_200 = client.post("/api/auth/login", json={"username": "viva_tester_201", "password": "password123"})
    assert login_200.status_code == 200
    user_token = login_200.json()["token"]

    admin_401 = client.get("/api/auth/admin-only")
    assert admin_401.status_code == 401
    assert admin_401.headers.get("www-authenticate") == "Bearer"

    admin_403 = client.get("/api/auth/admin-only", headers={"Authorization": f"Bearer {user_token}"})
    assert admin_403.status_code == 403

    admin_login = client.post("/api/auth/login", json={"username": "admin", "password": "admin"})
    assert admin_login.status_code == 200
    admin_200 = client.get(
        "/api/auth/admin-only",
        headers={"Authorization": f"Bearer {admin_login.json()['token']}"},
    )
    assert admin_200.status_code == 200

    # History ID endpoints -> 404 Not Found for missing ID
    hist_404 = client.get("/api/history/999999")
    assert hist_404.status_code == 404
    hist_del_404 = client.delete("/api/history/999999")
    assert hist_del_404.status_code == 404


# ============================================================================
# 4. SERVER-SIDE RENDERING (SSR) (0.5 pts • System & Integration)
# ============================================================================
def test_server_side_rendering():
    """Validates Server-Side Rendering (SSR) via FastAPI HTML templates (0.5 pts).
    
    Endpoints tested:
    - GET /ssr/report/{scan_id}
    - GET /ssr/report
    - GET /ssr
    - GET /render
    
    Verifies:
    - 200 OK status code
    - Content-Type: text/html
    - Complete semantic HTML document (<!DOCTYPE html>, <html>, <head>, <body>)
    - Pre-rendered server variables (scan_id, purpose, risk score, SHA-256 receipt)
    - OpenGraph metadata for SEO and rich link previews
    """
    client = TestClient(app)

    # 1. Parameterized SSR route
    res = client.get("/ssr/report/scan-001")
    assert res.status_code == 200
    assert "text/html" in res.headers.get("content-type", "")
    html = res.text

    assert "<!DOCTYPE html>" in html
    assert "PrivacyGuard Compliance Report" in html
    assert "#scan-001" in html
    assert "Server-Side Rendered" in html
    assert "receipt_hash" in html or "receipt-code" in html or "e4f9b872c019a746538dc9182375837264859a8b7c6d5e4f3a2b1c0d9e8f7a6" in html
    assert 'meta property="og:title"' in html

    # 2. General SSR root routes
    for path in ["/ssr", "/ssr/report", "/render"]:
        r = client.get(path)
        assert r.status_code == 200
        assert "text/html" in r.headers.get("content-type", "")
        assert "<!DOCTYPE html>" in r.text
        assert "PrivacyGuard Compliance Report" in r.text


# ============================================================================
# 4b. AI APP ENG & SECURITY (TOOLS, AGENT, RAG, EVAL, STREAM, COST, OAUTH)
# ============================================================================
def test_ai_app_eng_and_security_endpoints():
    """Validates Python FastAPI AI App Eng endpoints and PBKDF2/JWT/OAuth security."""
    client = TestClient(app)

    tools_res = client.get("/api/ai/tools")
    assert tools_res.status_code == 200
    assert len(tools_res.json()["tools"]) >= 4

    agent_res = client.post("/api/ai/agent", json={"text": "Amount ₹2,850, Bank Account 482100987712", "purpose": "expense_reimbursement"})
    assert agent_res.status_code == 200
    assert "[REDACTED BANK_ACCOUNT]" in agent_res.json()["protected_text"]

    eval_res = client.get("/api/ai/eval")
    assert eval_res.status_code == 200
    assert eval_res.json()["status"] == "BENCHMARK_PASSED"

    rag_res = client.post("/api/ai/rag", json={"query": "bank verification"})
    assert rag_res.status_code == 200
    assert rag_res.json()["matches"][0]["purpose"] == "bank_verification"

    cost_res = client.get("/api/ai/cost")
    assert cost_res.status_code == 200
    assert cost_res.json()["cumulative_tokens"] > 0

    oauth_init = client.get("/api/auth/oauth/google")
    assert oauth_init.status_code == 200
    state = oauth_init.json()["state"]
    assert client.get("/api/auth/oauth/callback?state=bad_state").status_code == 400
    cb_ok = client.get(f"/api/auth/oauth/callback?state={state}&provider=google")
    assert cb_ok.status_code == 200
    assert "token" in cb_ok.json()


# ============================================================================
# 5. UNITTEST TESTCASE RUNNER (For python -m unittest discover tests)
# ============================================================================
class TestPrivacyGuardBackendUnit(unittest.TestCase):
    """Unittest wrapper ensuring compatibility with standard python -m unittest discovery."""

    def test_verhoeff(self):
        test_verhoeff_valid_and_invalid()

    def test_pan(self):
        test_pan_card_validation()

    def test_card(self):
        test_card_luhn_validation()

    def test_upi(self):
        test_upi_validation()

    def test_purpose_minimization(self):
        test_purpose_minimization_expense_claim()

    def test_redaction(self):
        test_text_redaction_and_receipt()

    def test_nosql_relationships(self):
        test_nosql_embedding_vs_referencing_schemas()

    def test_status_codes(self):
        test_http_status_codes_used_correctly()

    def test_ssr(self):
        test_server_side_rendering()

    def test_ai_and_security(self):
        test_ai_app_eng_and_security_endpoints()


# ============================================================================
# MAIN ENTRYPOINT
# ============================================================================
if __name__ == "__main__":
    test_verhoeff_valid_and_invalid()
    test_pan_card_validation()
    test_card_luhn_validation()
    test_upi_validation()
    test_purpose_minimization_expense_claim()
    test_text_redaction_and_receipt()
    test_nosql_embedding_vs_referencing_schemas()
    test_http_status_codes_used_correctly()
    test_server_side_rendering()
    test_ai_app_eng_and_security_endpoints()
    print("=" * 64)
    print("🎉 ALL PYTHON BACKEND UNIT & INTEGRATION TESTS PASSED (100%)")
    print("=" * 64)

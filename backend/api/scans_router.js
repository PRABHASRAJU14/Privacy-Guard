/**
 * PrivacyGuard — Express REST Router & RFC 9110 HTTP Status Code Enforcement
 * ===========================================================================
 * Implements idiomatic Express routes using explicit `res.status(code)` codes:
 * - 200 OK, 201 Created (+ Location), 204 No Content
 * - 400 Bad Request, 401 Unauthorized (+ WWW-Authenticate), 403 Forbidden
 * - 404 Not Found, 405 Method Not Allowed (+ Allow), 409 Conflict
 * - 413 Content Too Large, 415 Unsupported Media Type, 422 Unprocessable Content
 * - 429 Too Many Requests (+ Retry-After), 500 Internal Server Error
 */

let express = null;
try {
    express = require("express");
} catch (err) {
    express = null;
}

function createScansExpressRouter({ scansStore, detectPII, calculateRisk, jwtVerify, rbacGuard }) {
    if (!express) return null;

    const router = express.Router();

    // GET /api/v1/scans -> 200 OK
    router.get("/scans", (req, res) => {
        const items = Array.from(scansStore.values());
        return res.status(200).json({ status: 200, count: items.length, data: items });
    });

    // POST /api/v1/scans -> 201 Created (+ Location), 409 Conflict, or 422 Unprocessable Content
    router.post("/scans", (req, res) => {
        const body = req.body || {};
        if (typeof body.text !== "string" || !body.text.trim()) {
            return res.status(422).json({
                success: false,
                status: 422,
                error: "Unprocessable Content",
                message: "Field 'text' is required and must be a non-empty string.",
            });
        }

        const scanId = body.id ? String(body.id) : `scan-${Date.now()}`;
        if (scansStore.has(scanId)) {
            return res.status(409).json({
                success: false,
                status: 409,
                error: "Conflict",
                message: `Scan resource '${scanId}' already exists.`,
            });
        }

        const detected = detectPII(body.text);
        const risk = calculateRisk(detected);
        const record = {
            id: scanId,
            input_type: "text",
            risk_score: risk.score,
            risk_level: risk.level,
            detected_count: detected.length,
            protected_count: 0,
            status: "CREATED",
            created_at: new Date().toISOString(),
        };
        scansStore.set(scanId, record);

        return res
            .status(201)
            .location(`/api/v1/scans/${scanId}`)
            .json({ status: 201, message: "Scan resource created successfully", data: record });
    });

    // GET /api/v1/admin/audit-export -> 401 Unauthorized, 403 Forbidden, or 200 OK
    router.get("/admin/audit-export", (req, res) => {
        const authHeader = req.headers.authorization || "";
        const token = authHeader.startsWith("Bearer ") ? authHeader.slice(7) : "";
        const verification = jwtVerify(token);
        if (!verification.valid) {
            return res
                .status(401)
                .set("WWW-Authenticate", "Bearer")
                .json({ success: false, status: 401, error: "Unauthorized", message: verification.error });
        }

        const guard = rbacGuard(["admin", "compliance_officer"])(verification.payload);
        if (!guard.authorized) {
            return res
                .status(403)
                .json({ success: false, status: 403, error: "Forbidden", message: guard.error });
        }

        return res.status(200).json({
            status: 200,
            exportedBy: verification.payload.username,
            scans: Array.from(scansStore.values()),
        });
    });

    // GET /api/v1/scans/:id -> 200 OK or 404 Not Found
    router.get("/scans/:id", (req, res) => {
        const record = scansStore.get(req.params.id);
        if (!record) {
            return res.status(404).json({
                success: false,
                status: 404,
                error: "Not Found",
                message: `Scan '${req.params.id}' does not exist.`,
            });
        }
        return res.status(200).json({ status: 200, data: record });
    });

    // PUT /api/v1/scans/:id -> 200 OK, 400 Bad Request, 422 Unprocessable Content, or 404 Not Found
    router.put("/scans/:id", (req, res) => {
        const existing = scansStore.get(req.params.id);
        if (!existing) {
            return res.status(404).json({ success: false, status: 404, error: "Not Found" });
        }
        const body = req.body;
        if (!body || typeof body !== "object" || Object.keys(body).length === 0) {
            return res.status(400).json({
                success: false,
                status: 400,
                error: "Bad Request",
                message: "Update payload cannot be empty.",
            });
        }
        if (body.risk_score !== undefined && (typeof body.risk_score !== "number" || body.risk_score < 0 || body.risk_score > 100)) {
            return res.status(422).json({
                success: false,
                status: 422,
                error: "Unprocessable Content",
                message: "risk_score must be a number between 0 and 100.",
            });
        }

        const updated = { ...existing, ...body, id: existing.id, updated_at: new Date().toISOString() };
        scansStore.set(req.params.id, updated);
        return res.status(200).json({ status: 200, message: "Resource updated", data: updated });
    });

    // DELETE /api/v1/scans/:id -> 204 No Content, 403 Forbidden, or 404 Not Found
    router.delete("/scans/:id", (req, res) => {
        const roleHeader = (req.headers["x-user-role"] || "").toLowerCase();
        if (roleHeader === "guest") {
            return res.status(403).json({
                success: false,
                status: 403,
                error: "Forbidden",
                message: "Guests cannot delete scan records.",
            });
        }
        if (!scansStore.has(req.params.id)) {
            return res.status(404).json({ success: false, status: 404, error: "Not Found" });
        }
        scansStore.delete(req.params.id);
        return res.status(204).end();
    });

    // 405 Method Not Allowed fallback on /scans and /scans/:id
    router.all("/scans", (req, res) => {
        return res
            .status(405)
            .set("Allow", "GET, POST, OPTIONS")
            .json({ success: false, status: 405, error: "Method Not Allowed" });
    });

    router.all("/scans/:id", (req, res) => {
        return res
            .status(405)
            .set("Allow", "GET, PUT, DELETE")
            .json({ success: false, status: 405, error: "Method Not Allowed" });
    });

    return router;
}

function expressErrorMiddleware(err, req, res, next) {
    if (err instanceof SyntaxError && err.status === 400 && "body" in err) {
        return res.status(400).json({
            success: false,
            status: 400,
            error: "Bad Request",
            message: "Malformed JSON payload.",
        });
    }
    const statusCode = err && err.status ? err.status : 500;
    return res.status(statusCode).json({
        success: false,
        status: statusCode,
        error: statusCode >= 500 ? "Internal Server Error" : err.message || "Request Error",
    });
}

module.exports = {
    createScansExpressRouter,
    expressErrorMiddleware,
};

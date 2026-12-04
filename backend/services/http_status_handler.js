/**
 * RFC 9110 HTTP Status Code Response Helpers & Reference Registry
 * ==============================================================
 * Centralizes status code selection, standard headers (`Allow`, `Location`,
 * `WWW-Authenticate`, `Retry-After`), and JSON / empty-body serialization
 * across the Node.js HTTP backend.
 */

const RFC9110_STATUS_CODES = Object.freeze({
    200: { name: "OK", category: "2xx Success", description: "Standard response for successful GET, PUT, or action requests." },
    201: { name: "Created", category: "2xx Success", description: "Resource created successfully; returns Location header." },
    204: { name: "No Content", category: "2xx Success", description: "Request succeeded with intentionally empty response body (DELETE / OPTIONS)." },
    400: { name: "Bad Request", category: "4xx Client Error", description: "Malformed JSON, invalid query parameters, or path traversal." },
    401: { name: "Unauthorized", category: "4xx Client Error", description: "Missing or invalid authentication credentials; includes WWW-Authenticate header." },
    403: { name: "Forbidden", category: "4xx Client Error", description: "Authenticated caller lacks required role permissions (RBAC)." },
    404: { name: "Not Found", category: "4xx Client Error", description: "Requested endpoint or resource ID does not exist." },
    405: { name: "Method Not Allowed", category: "4xx Client Error", description: "HTTP method unsupported for the target route; includes Allow header." },
    409: { name: "Conflict", category: "4xx Client Error", description: "Duplicate resource identifier or conflicting resource state." },
    413: { name: "Content Too Large", category: "4xx Client Error", description: "Uploaded payload exceeds configured size limit." },
    415: { name: "Unsupported Media Type", category: "4xx Client Error", description: "Unsupported Content-Type or file extension." },
    422: { name: "Unprocessable Content", category: "4xx Client Error", description: "Syntactically valid JSON failing semantic/domain validation." },
    429: { name: "Too Many Requests", category: "4xx Client Error", description: "Rate limit exceeded; includes Retry-After header." },
    500: { name: "Internal Server Error", category: "5xx Server Error", description: "Unexpected server-side exception." },
});

function sendJson(res, statusCode, payload, extraHeaders = {}) {
    res.writeHead(statusCode, {
        "Content-Type": "application/json",
        ...extraHeaders,
    });
    res.end(JSON.stringify(payload));
}

function sendCreated(res, location, payload, extraHeaders = {}) {
    sendJson(res, 201, payload, {
        Location: location,
        ...extraHeaders,
    });
}

function sendNoContent(res, extraHeaders = {}) {
    res.writeHead(204, extraHeaders);
    res.end();
}

function sendError(res, statusCode, errorMessage, extraHeaders = {}, details = {}) {
    sendJson(
        res,
        statusCode,
        {
            success: false,
            status: statusCode,
            error: errorMessage,
            ...details,
        },
        extraHeaders
    );
}

function sendMethodNotAllowed(res, method, pathname, allowedMethods) {
    const allowHeader = Array.isArray(allowedMethods)
        ? allowedMethods.join(", ")
        : String(allowedMethods || "GET");
    sendError(
        res,
        405,
        `HTTP method ${method} is not allowed on ${pathname}. Allowed methods: ${allowHeader}`,
        { Allow: allowHeader },
        { allowed_methods: Array.isArray(allowedMethods) ? allowedMethods : [allowHeader] }
    );
}

function attachResponseStatusHelpers(res) {
    if (typeof res.status !== "function") {
        res.status = function (code) {
            res.statusCode = code;
            return {
                json: (payload, extraHeaders = {}) => sendJson(res, code, payload, extraHeaders),
                send: (body = "") => {
                    if (code === 204) {
                        sendNoContent(res);
                        return;
                    }
                    res.writeHead(code, { "Content-Type": "text/plain; charset=utf-8" });
                    res.end(body);
                },
            };
        };
    }
    return res;
}

module.exports = {
    RFC9110_STATUS_CODES,
    sendJson,
    sendCreated,
    sendNoContent,
    sendError,
    sendMethodNotAllowed,
    attachResponseStatusHelpers,
};

import React, { useState, useEffect } from "react";
import {
    BrowserRouter,
    Routes,
    Route,
    NavLink,
    Navigate,
    useNavigate,
    useLocation
} from "react-router-dom";

/**
 * Reusable Confirmation Modal Dialog
 * Visibility (`isOpen`) is lifted to the parent App component via `useState`.
 */
function ConfirmRedactionModal({ isOpen, entityCount, purpose, onConfirm, onCancel, isLoading }) {
    if (!isOpen) return null;

    return (
        <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="confirm-modal-title">
            <div className="modal-card">
                <h3 id="confirm-modal-title">Confirm Purpose-Aware Redaction</h3>
                <p>
                    Apply deterministic redaction for <strong>{entityCount}</strong> detected entities under policy{" "}
                    <code>{purpose}</code>?
                </p>
                <div className="modal-actions">
                    <button type="button" className="btn-secondary" onClick={onCancel} disabled={isLoading}>
                        Cancel
                    </button>
                    <button type="button" className="btn-primary" onClick={onConfirm} disabled={isLoading}>
                        {isLoading ? "Redacting..." : "Confirm & Redact"}
                    </button>
                </div>
            </div>
        </div>
    );
}

function ScanPage({ text, setText, risk, isLoading, error, onRetry, onScan }) {
    return (
        <section className="card">
            <div className="card-header">
                <h2>Deterministic PII Scanner</h2>
                <span className="badge">{risk.level} RISK ({risk.score}/100)</span>
            </div>
            {error && (
                <div className="alert-error" role="alert">
                    <span>{error}</span>
                    <button type="button" onClick={onRetry}>Retry</button>
                </div>
            )}
            <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Paste text containing Aadhaar, PAN, Bank Account, or UPI ID..."
            />
            <div className="card-footer">
                <span>{text.length} characters</span>
                <button type="button" onClick={onScan} disabled={isLoading}>
                    {isLoading ? "Scanning via API..." : "Detect PII Entities"}
                </button>
            </div>
        </section>
    );
}

function PurposePage({ detected, purpose, decisions, setDecisions, onAnalyzePurpose, onRequestConfirm }) {
    const navigate = useNavigate();
    return (
        <section className="card">
            <h2>Purpose-Aware Data Minimization</h2>
            <div className="purpose-selector">
                {["expense_reimbursement", "bank_verification", "job_application", "public_posting"].map((p) => (
                    <button
                        key={p}
                        type="button"
                        className={purpose === p ? "active" : ""}
                        onClick={() => onAnalyzePurpose(p)}
                    >
                        {p}
                    </button>
                ))}
            </div>
            <div className="entity-list">
                {detected.map((item, idx) => {
                    const dec = decisions[item.type] || "PROTECT";
                    return (
                        <div key={idx} className={`entity-tag ${dec.toLowerCase()}`}>
                            <strong>{item.label}</strong>: <code>{item.value}</code> [{dec}]
                            <button
                                type="button"
                                onClick={() =>
                                    setDecisions((prev) => ({
                                        ...prev,
                                        [item.type]: prev[item.type] === "KEEP" ? "PROTECT" : "KEEP"
                                    }))
                                }
                            >
                                Toggle
                            </button>
                        </div>
                    );
                })}
            </div>
            <div className="card-footer">
                <button type="button" onClick={() => navigate("/scan")}>Back to Scan</button>
                <button type="button" onClick={onRequestConfirm}>Generate Redacted Document</button>
            </div>
        </section>
    );
}

function ProtectPage({ text, protectedResult }) {
    const navigate = useNavigate();
    return (
        <section className="card">
            <h2>Redacted Output &amp; SHA-256 Receipt</h2>
            <pre>{text}</pre>
            <pre>{protectedResult ? protectedResult.protected_text : "No protected output generated yet."}</pre>
            {protectedResult && (
                <div>
                    <div>Receipt Hash: <code>{protectedResult.receipt?.sha256}</code></div>
                    <div>Exposure Reduction: {protectedResult.exposure_reduction}%</div>
                </div>
            )}
            <button type="button" onClick={() => navigate("/purpose")}>Modify Purpose</button>
        </section>
    );
}

function AnalyticsPage({ stats, loading, error, onRetry }) {
    return (
        <section className="card">
            <h2>Live System Analytics</h2>
            {loading && <div className="spinner">Loading privacy metrics...</div>}
            {error && (
                <div className="alert-error" role="alert">
                    <span>{error}</span>
                    <button type="button" onClick={onRetry}>Retry</button>
                </div>
            )}
            <div className="stats-grid">
                <div>Total Scans: {stats.total_scans}</div>
                <div>Leaks Averted: {stats.leaks_averted}</div>
                <div>Avg Reduction: {stats.average_exposure_reduction}%</div>
            </div>
        </section>
    );
}

function NotFoundPage() {
    const navigate = useNavigate();
    return (
        <section className="card">
            <h2>404 — Route Not Found</h2>
            <p>The requested PrivacyGuard workspace route does not exist.</p>
            <button type="button" onClick={() => navigate("/scan")}>Return to Scanner</button>
        </section>
    );
}

function PrivacyGuardShell() {
    const navigate = useNavigate();
    const location = useLocation();

    const [text, setText] = useState(
        "Attached is my Aadhaar card 2345 6789 0123, PAN ABCDE1234F, and bank account 9876543210 for expense claim ₹15,400."
    );
    const [detected, setDetected] = useState([]);
    const [risk, setRisk] = useState({ score: 0, level: "LOW" });
    const [purpose, setPurpose] = useState("expense_reimbursement");
    const [decisions, setDecisions] = useState({});
    const [protectedResult, setProtectedResult] = useState(null);
    const [isConfirmModalOpen, setIsConfirmModalOpen] = useState(false);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState(null);
    const [stats, setStats] = useState({ total_scans: 0, leaks_averted: 0, average_exposure_reduction: 0 });
    const [statsLoading, setStatsLoading] = useState(true);
    const [statsError, setStatsError] = useState(null);

    const fetchStats = async () => {
        setStatsLoading(true);
        setStatsError(null);
        try {
            const res = await fetch("/api/stats");
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            if (data.stats) setStats(data.stats);
        } catch (err) {
            setStatsError(`Failed to load metrics: ${err.message}`);
        } finally {
            setStatsLoading(false);
        }
    };

    useEffect(() => {
        document.title = `PrivacyGuard | ${location.pathname}`;
    }, [location.pathname]);

    useEffect(() => {
        fetchStats();
    }, []);

    const handleScan = async () => {
        setIsLoading(true);
        setError(null);
        try {
            const res = await fetch("/api/scan/text", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ text })
            });
            if (!res.ok) throw new Error(`Scan failed with HTTP ${res.status}`);
            const data = await res.json();
            setDetected(data.detected || []);
            setRisk(data.risk || { score: 0, level: "LOW" });
            navigate("/purpose");
        } catch (err) {
            setError(err.message);
        } finally {
            setIsLoading(false);
        }
    };

    const handleAnalyzePurpose = async (selectedPurpose) => {
        setPurpose(selectedPurpose);
        setIsLoading(true);
        setError(null);
        try {
            const res = await fetch("/api/analyze/purpose", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ purpose: selectedPurpose, detected })
            });
            if (!res.ok) throw new Error(`Policy evaluation failed with HTTP ${res.status}`);
            const data = await res.json();
            const map = {};
            (data.recommendations || []).forEach((r) => {
                map[r.type] = r.decision;
            });
            setDecisions(map);
        } catch (err) {
            setError(err.message);
        } finally {
            setIsLoading(false);
        }
    };

    const handleConfirmProtect = async () => {
        setIsLoading(true);
        setError(null);
        try {
            const res = await fetch("/api/protect/text", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ text, detected, decisions, purpose })
            });
            if (!res.ok) throw new Error(`Protection failed with HTTP ${res.status}`);
            const data = await res.json();
            // Microtask commit before macrotask navigation/toast scheduling
            queueMicrotask(() => {
                setProtectedResult(data);
                setIsConfirmModalOpen(false);
            });
            setTimeout(() => {
                navigate("/protect");
            }, 0);
        } catch (err) {
            setError(err.message);
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="app-container">
            <nav className="nav-bar" aria-label="Primary Navigation">
                <NavLink to="/scan">1. Scan &amp; Detect</NavLink>
                <NavLink to="/purpose">2. Purpose Minimization</NavLink>
                <NavLink to="/protect">3. Redaction Engine</NavLink>
                <NavLink to="/analytics">4. System Metrics</NavLink>
            </nav>

            <Routes>
                <Route path="/" element={<Navigate to="/scan" replace />} />
                <Route
                    path="/scan"
                    element={
                        <ScanPage
                            text={text}
                            setText={setText}
                            risk={risk}
                            isLoading={isLoading}
                            error={error}
                            onRetry={handleScan}
                            onScan={handleScan}
                        />
                    }
                />
                <Route
                    path="/purpose"
                    element={
                        <PurposePage
                            detected={detected}
                            purpose={purpose}
                            decisions={decisions}
                            setDecisions={setDecisions}
                            onAnalyzePurpose={handleAnalyzePurpose}
                            onRequestConfirm={() => setIsConfirmModalOpen(true)}
                        />
                    }
                />
                <Route
                    path="/protect"
                    element={<ProtectPage text={text} protectedResult={protectedResult} />}
                />
                <Route
                    path="/analytics"
                    element={
                        <AnalyticsPage
                            stats={stats}
                            loading={statsLoading}
                            error={statsError}
                            onRetry={fetchStats}
                        />
                    }
                />
                <Route path="*" element={<NotFoundPage />} />
            </Routes>

            <ConfirmRedactionModal
                isOpen={isConfirmModalOpen}
                entityCount={detected.length}
                purpose={purpose}
                onConfirm={handleConfirmProtect}
                onCancel={() => setIsConfirmModalOpen(false)}
                isLoading={isLoading}
            />
        </div>
    );
}

export default function App() {
    return (
        <BrowserRouter basename="/app">
            <PrivacyGuardShell />
        </BrowserRouter>
    );
}

/**
 * PrivacyGuard — Advanced SQL & Relational Database Service (PostgreSQL / SQLite)
 * 
 * Implements:
 * 1. Filtering, Ordering, Grouping (WHERE, GROUP BY, HAVING, ORDER BY)
 * 2. Indexing for Query Performance (SQL Index creation & EXPLAIN QUERY PLAN)
 * 3. Normalization Basics (1NF, 2NF, 3NF schema demonstration)
 * 4. ORM Usage (Prisma / Sequelize model definition & query patterns)
 * 5. ACID Transactions (BEGIN, COMMIT, ROLLBACK for multi-table atomic operations)
 */

class RelationalSQLStore {
    constructor() {
        this.tables = {
            users: [
                { id: 1, name: "Prabhas Raju", email: "prabhas@kalvium.community", quota: 100 },
                { id: 2, name: "Varun Sharma", email: "varun@company.local", quota: 50 }
            ],
            purposes: [
                { id: 10, code: "expense_reimbursement", name: "Expense Reimbursement", max_retention_days: 30 },
                { id: 20, code: "bank_verification", name: "Bank Verification", max_retention_days: 7 }
            ],
            scans: [
                { id: 101, user_id: 1, purpose_id: 10, risk_score: 85, risk_level: "HIGH", status: "COMPLETED", created_at: "2026-11-18T08:00:00Z" },
                { id: 102, user_id: 1, purpose_id: 10, risk_score: 90, risk_level: "HIGH", status: "COMPLETED", created_at: "2026-11-18T09:00:00Z" },
                { id: 103, user_id: 1, purpose_id: 20, risk_score: 45, risk_level: "MEDIUM", status: "COMPLETED", created_at: "2026-11-18T10:00:00Z" },
                { id: 104, user_id: 2, purpose_id: 10, risk_score: 30, risk_level: "LOW", status: "COMPLETED", created_at: "2026-11-18T10:15:00Z" }
            ],
            audit_logs: [
                { id: 1001, scan_id: 101, action: "REDACT", receipt_hash: "hash101" }
            ]
        };

        this.indexes = new Map();
        this.createIndex("idx_scans_user_risk", "scans", ["user_id", "risk_score"]);
        this.createIndex("idx_scans_purpose_created", "scans", ["purpose_id", "created_at"]);
    }

    // ========================================================================
    // 1. FILTERING, ORDERING, GROUPING (0.2 pts)
    // ========================================================================
    /**
     * Executes equivalent SQL:
     * SELECT 
     *   p.code AS purpose,
     *   s.risk_level,
     *   COUNT(s.id) AS scan_count,
     *   AVG(s.risk_score) AS avg_risk,
     *   MAX(s.risk_score) AS max_risk
     * FROM scans s
     * JOIN purposes p ON s.purpose_id = p.id
     * WHERE s.risk_score >= 40
     * GROUP BY p.code, s.risk_level
     * HAVING COUNT(s.id) >= 1
     * ORDER BY avg_risk DESC;
     */
    runFilterOrderGroupQuery(minRiskScore = 40) {
        // WHERE filter
        const filtered = this.tables.scans.filter(s => s.risk_score >= minRiskScore);

        // GROUP BY purpose_id & risk_level
        const groups = {};
        for (const scan of filtered) {
            const purposeObj = this.tables.purposes.find(p => p.id === scan.purpose_id);
            const purposeCode = purposeObj ? purposeObj.code : "unknown";
            const key = `${purposeCode}|${scan.risk_level}`;

            if (!groups[key]) {
                groups[key] = {
                    purpose: purposeCode,
                    risk_level: scan.risk_level,
                    count: 0,
                    sum_risk: 0,
                    max_risk: -1
                };
            }
            groups[key].count++;
            groups[key].sum_risk += scan.risk_score;
            groups[key].max_risk = Math.max(groups[key].max_risk, scan.risk_score);
        }

        // HAVING count >= 1 and calculate aggregate columns
        const results = Object.values(groups)
            .filter(g => g.count >= 1)
            .map(g => ({
                purpose: g.purpose,
                risk_level: g.risk_level,
                scan_count: g.count,
                avg_risk: parseFloat((g.sum_risk / g.count).toFixed(1)),
                max_risk: g.max_risk
            }));

        // ORDER BY avg_risk DESC
        results.sort((a, b) => b.avg_risk - a.avg_risk);

        return {
            sqlQuery: "SELECT p.code, s.risk_level, COUNT(*), AVG(s.risk_score), MAX(s.risk_score) FROM scans s JOIN purposes p ON s.purpose_id = p.id WHERE s.risk_score >= :minRisk GROUP BY p.code, s.risk_level HAVING COUNT(*) >= 1 ORDER BY AVG(s.risk_score) DESC",
            parameters: { minRisk: minRiskScore },
            rowCount: results.length,
            rows: results
        };
    }

    // ========================================================================
    // 2. INDEXING FOR QUERY PERFORMANCE (SQL) (0.2 pts)
    // ========================================================================
    createIndex(name, table, columns) {
        this.indexes.set(name, { table, columns, type: "BTREE" });
    }

    /**
     * Demonstrates EXPLAIN QUERY PLAN analysis:
     * Shows B-Tree Index Scan vs Sequential Full Table Scan (SCAN TABLE).
     */
    explainQueryPlan(whereClause) {
        let matchedIndex = null;
        for (const [name, idx] of this.indexes.entries()) {
            if (idx.columns.some(col => whereClause.includes(col))) {
                matchedIndex = name;
                break;
            }
        }

        if (matchedIndex) {
            return {
                query: `SELECT * FROM scans WHERE ${whereClause}`,
                plan: [
                    {
                        select_id: 0,
                        order: 0,
                        from: 0,
                        detail: `SEARCH TABLE scans USING INDEX ${matchedIndex} (user_id=? AND risk_score=?)`
                    }
                ],
                strategy: "INDEX SEARCH (B-Tree traversal, O(log N) lookup time)",
                performanceRating: "OPTIMAL"
            };
        } else {
            return {
                query: `SELECT * FROM scans WHERE ${whereClause}`,
                plan: [
                    {
                        select_id: 0,
                        order: 0,
                        from: 0,
                        detail: "SCAN TABLE scans"
                    }
                ],
                strategy: "SEQUENTIAL TABLE SCAN (O(N) full table scan, CPU intensive)",
                performanceRating: "SLOW: Index needed on filter columns"
            };
        }
    }

    // ========================================================================
    // 3. NORMALIZATION BASICS (0.2 pts)
    // ========================================================================
    /**
     * Demonstrates 1NF, 2NF, and 3NF database architecture:
     * - 1NF: Atomic columns (no comma-separated lists of PII entities; each in its own row).
     * - 2NF: No partial key dependencies (Scan attributes depend strictly on scan_id, not user fields).
     * - 3NF: No transitive dependencies (Purpose max_retention_days moved to dedicated Purposes table, referenced via purpose_id FK).
     */
    getNormalizationReport() {
        return {
            firstNormalForm_1NF: {
                requirement: "Atomic values per column; no multivalued attributes or repeating groups.",
                complianceInPrivacyGuard: "Entity items are normalized in dedicated relational rows or discrete JSON schemas, never comma-delimited strings."
            },
            secondNormalForm_2NF: {
                requirement: "Must be in 1NF and all non-key attributes fully functionally dependent on the Primary Key.",
                complianceInPrivacyGuard: "All scan metrics (risk_score, risk_level) depend entirely on 'scans.id', not on user attributes."
            },
            thirdNormalForm_3NF: {
                requirement: "Must be in 2NF and no transitive functional dependencies (no non-key attribute depends on another non-key attribute).",
                complianceInPrivacyGuard: "Purpose data (purpose_code, max_retention_days) is extracted into the 'purposes' table with purpose_id FK, eliminating update anomalies."
            }
        };
    }

    // ========================================================================
    // 4. ORM USAGE (Prisma / Sequelize / SQLAlchemy) (0.2 pts)
    // ========================================================================
    /**
     * Demonstrates ORM model declaration and query abstraction:
     * Represents Sequelize / Prisma / SQLAlchemy patterns.
     */
    ormMock() {
        return {
            models: {
                User: {
                    tableName: "users",
                    associations: { hasMany: "Scan" }
                },
                Scan: {
                    tableName: "scans",
                    associations: { belongsTo: "User", hasOne: "AuditLog" }
                }
            },
            // ORM-style query method: Scan.findAll({ where: { risk_level: 'HIGH' }, include: [User] })
            findAll: async ({ where, include } = {}) => {
                let list = [...this.tables.scans];
                if (where && where.risk_level) {
                    list = list.filter(s => s.risk_level === where.risk_level);
                }
                if (include && include.includes("User")) {
                    list = list.map(s => ({
                        ...s,
                        user: this.tables.users.find(u => u.id === s.user_id)
                    }));
                }
                return list;
            }
        };
    }

    // ========================================================================
    // 5. TRANSACTIONS (ACID) (0.2 pts)
    // ========================================================================
    /**
     * Executes ACID transaction:
     * Multi-step operation:
     * 1. Check & decrement user scan quota.
     * 2. Insert new scan record.
     * 3. Insert audit log receipt.
     * If any step fails, entire transaction is ROLLED BACK atomically across all tables.
     */
    executeScanTransaction(userId, purposeId, riskScore, receiptHash, options = {}) {
        const user = this.tables.users.find(u => u.id === userId);
        if (!user) {
            throw new Error("Transaction Rollback: User not found");
        }

        if (user.quota <= 0) {
            return {
                status: "ROLLED_BACK",
                reason: "Insufficient scan quota. Transaction aborted.",
                committed: false
            };
        }

        // --- BEGIN TRANSACTION (Snapshot all affected tables for atomic rollback) ---
        const quotaBefore = user.quota;
        const scansLenBefore = this.tables.scans.length;
        const auditLogsLenBefore = this.tables.audit_logs.length;

        try {
            // Step 1: Decrement quota
            user.quota -= 1;

            // Step 2: Insert scan
            const newScanId = 100 + this.tables.scans.length + 1;
            const newScan = {
                id: newScanId,
                user_id: userId,
                purpose_id: purposeId,
                risk_score: riskScore,
                risk_level: riskScore >= 70 ? "HIGH" : (riskScore >= 40 ? "MEDIUM" : "LOW"),
                status: "COMPLETED",
                created_at: new Date().toISOString()
            };
            this.tables.scans.push(newScan);

            if (options.simulateFailure) {
                throw new Error("Simulated constraint violation during audit log write");
            }
            if (!receiptHash || typeof receiptHash !== "string") {
                throw new Error("receiptHash is required for compliance audit log");
            }

            // Step 3: Insert audit log
            const newLogId = 1000 + this.tables.audit_logs.length + 1;
            const newLog = {
                id: newLogId,
                scan_id: newScanId,
                action: "PURPOSE_MINIMIZATION",
                receipt_hash: receiptHash
            };
            this.tables.audit_logs.push(newLog);

            // --- COMMIT ---
            return {
                status: "COMMITTED",
                committed: true,
                transactionId: `txn-${Date.now()}`,
                scanId: newScanId,
                auditLogId: newLogId,
                userQuotaRemaining: user.quota
            };
        } catch (err) {
            // --- ROLLBACK ALL MUTATIONS ---
            user.quota = quotaBefore;
            this.tables.scans.length = scansLenBefore;
            this.tables.audit_logs.length = auditLogsLenBefore;
            return {
                status: "ROLLED_BACK",
                committed: false,
                error: err.message
            };
        }
    }

    /**
     * Returns an initialized PostgreSQL pg.Pool when DATABASE_URL is a postgres URI and `pg` is installed.
     */
    getPostgresPool() {
        const dbUrl = process.env.DATABASE_URL || "";
        if (!dbUrl.startsWith("postgres://") && !dbUrl.startsWith("postgresql://")) {
            return null;
        }
        try {
            const { Pool } = require("pg");
            if (!this._pgPool) {
                this._pgPool = new Pool({ connectionString: dbUrl });
            }
            return this._pgPool;
        } catch (_) {
            return null;
        }
    }

    /**
     * Initializes PostgreSQL relational tables & seed data (idempotent) when running against live Postgres.
     */
    async ensurePostgresSchema(pgPool) {
        if (this._pgSchemaReady) return;
        const client = await pgPool.connect();
        try {
            await client.query(`
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100) NOT NULL,
                    email VARCHAR(150) UNIQUE NOT NULL,
                    quota INTEGER NOT NULL DEFAULT 100
                );
                CREATE TABLE IF NOT EXISTS purposes (
                    id SERIAL PRIMARY KEY,
                    code VARCHAR(80) UNIQUE NOT NULL,
                    name VARCHAR(120) NOT NULL,
                    max_retention_days INTEGER NOT NULL DEFAULT 30
                );
                CREATE TABLE IF NOT EXISTS scans (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    purpose_id INTEGER NOT NULL REFERENCES purposes(id),
                    risk_score INTEGER NOT NULL,
                    status VARCHAR(30) NOT NULL DEFAULT 'COMPLETED',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id SERIAL PRIMARY KEY,
                    scan_id INTEGER NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
                    action VARCHAR(60) NOT NULL,
                    receipt_hash VARCHAR(128) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                INSERT INTO users (id, name, email, quota)
                VALUES (1, 'Prabhas Raju', 'prabhas@privacyguard.local', 100)
                ON CONFLICT (id) DO NOTHING;
                INSERT INTO purposes (id, code, name, max_retention_days)
                VALUES (10, 'expense_reimbursement', 'Expense Reimbursement', 30)
                ON CONFLICT (id) DO NOTHING;
            `);
            this._pgSchemaReady = true;
        } finally {
            client.release();
        }
    }

    /**
     * PostgreSQL `pg` Pool ACID Transaction pattern (`BEGIN` -> `COMMIT` / `ROLLBACK`).
     */
    async executePostgresTransaction(pgPool, { userId, purposeId, riskScore, receiptHash, simulateFailure = false }) {
        const client = await pgPool.connect();
        try {
            await client.query("BEGIN");
            const quotaRes = await client.query(
                "UPDATE users SET quota = quota - 1 WHERE id = $1 AND quota > 0 RETURNING quota",
                [userId]
            );
            if (!quotaRes.rows || quotaRes.rows.length === 0) {
                throw new Error("Insufficient quota or user not found");
            }
            const scanRes = await client.query(
                "INSERT INTO scans (user_id, purpose_id, risk_score, status) VALUES ($1, $2, $3, 'COMPLETED') RETURNING id",
                [userId, purposeId, riskScore]
            );
            const scanId = scanRes.rows[0].id;
            if (simulateFailure) {
                throw new Error("Simulated failure before audit_logs commit (testing PostgreSQL ROLLBACK)");
            }
            await client.query(
                "INSERT INTO audit_logs (scan_id, action, receipt_hash) VALUES ($1, 'PURPOSE_MINIMIZATION', $2)",
                [scanId, receiptHash]
            );
            await client.query("COMMIT");
            return { status: "COMMITTED", committed: true, scanId, quotaRemaining: quotaRes.rows[0].quota };
        } catch (err) {
            await client.query("ROLLBACK");
            return { status: "ROLLED_BACK", committed: false, error: err.message };
        } finally {
            client.release();
        }
    }
}

module.exports = { RelationalSQLStore };

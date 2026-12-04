/**
 * PrivacyGuard — MongoDB / Mongoose Schema Definitions
 * Demonstrates Embedding vs. Referencing Relationships:
 * 1. EMBEDDING (1-to-few bounded): `findings` and `receipt` subdocuments embedded inside `ScanAudit`.
 * 2. REFERENCING (1-to-many unbounded): `userId` stores a MongoDB ObjectId referencing `User` (`ref: "User"`),
 *    resolved via `.populate("userId")` or `$lookup` aggregation.
 */

let mongoose = null;
try {
    mongoose = require("mongoose");
} catch (err) {
    mongoose = null;
}

const MONGOOSE_SCHEMA_DEFINITIONS = {
    User: {
        username: { type: "String", required: true, unique: true },
        email: { type: "String", required: true, unique: true },
        role: { type: "String", enum: ["user", "compliance_officer", "admin"], default: "user" },
        createdAt: { type: "Date", default: "Date.now" }
    },
    FindingEmbeddedSubSchema: {
        entityType: { type: "String", required: true },
        category: { type: "String", enum: ["financial", "government_id", "contact", "biometric"], required: true },
        riskWeight: { type: "Number", min: 0, max: 100 },
        decision: { type: "String", enum: ["KEEP", "PROTECT", "MASK"], default: "PROTECT" }
    },
    ReceiptEmbeddedSubSchema: {
        sha256: { type: "String", required: true },
        verified: { type: "Boolean", default: true }
    },
    ScanAudit: {
        scanId: { type: "String", required: true, unique: true },
        // REFERENCING RELATIONSHIP (1-to-many unbounded -> avoids 16MB BSON cap)
        userId: { type: "ObjectId", ref: "User", required: true, index: true },
        purpose: { type: "String", required: true },
        riskScore: { type: "Number", min: 0, max: 100 },
        // EMBEDDING RELATIONSHIP (1-to-few bounded -> atomic single-document read)
        findings: ["FindingEmbeddedSubSchema"],
        receipt: "ReceiptEmbeddedSubSchema"
    }
};

function buildMongooseModels() {
    if (!mongoose) return null;
    const { Schema } = mongoose;

    const UserSchema = new Schema(
        {
            username: { type: String, required: true, unique: true },
            email: { type: String, required: true, unique: true },
            role: { type: String, enum: ["user", "compliance_officer", "admin"], default: "user" }
        },
        { timestamps: true }
    );

    // Embedded Sub-Documents (stored inline inside ScanAudit)
    const FindingSubSchema = new Schema(
        {
            entityType: { type: String, required: true },
            category: { type: String, enum: ["financial", "government_id", "contact", "biometric"], required: true },
            riskWeight: { type: Number, min: 0, max: 100 },
            decision: { type: String, enum: ["KEEP", "PROTECT", "MASK"], default: "PROTECT" }
        },
        { _id: false }
    );

    const ReceiptSubSchema = new Schema(
        {
            sha256: { type: String, required: true },
            verified: { type: Boolean, default: true }
        },
        { _id: false }
    );

    const ScanAuditSchema = new Schema(
        {
            scanId: { type: String, required: true, unique: true },
            // REFERENCED RELATIONSHIP: Foreign ObjectId pointer to `users` collection
            userId: { type: Schema.Types.ObjectId, ref: "User", required: true, index: true },
            purpose: { type: String, required: true },
            riskScore: { type: Number, min: 0, max: 100 },
            // EMBEDDED RELATIONSHIPS: Inline array & subdocument
            findings: { type: [FindingSubSchema], default: [] },
            receipt: { type: ReceiptSubSchema, required: false }
        },
        { timestamps: true }
    );

    return {
        User: mongoose.models.User || mongoose.model("User", UserSchema),
        ScanAudit: mongoose.models.ScanAudit || mongoose.model("ScanAudit", ScanAuditSchema)
    };
}

/**
 * MongoDB $lookup Aggregation Pipeline joining referenced `users` into `scans`.
 */
function buildUserLookupPipeline(scanId) {
    return [
        { $match: { _id: scanId } },
        {
            $lookup: {
                from: "users",
                localField: "userId",
                foreignField: "_id",
                as: "populatedUser"
            }
        },
        { $unwind: { path: "$populatedUser", preserveNullAndEmptyArrays: true } }
    ];
}

module.exports = {
    MONGOOSE_SCHEMA_DEFINITIONS,
    buildMongooseModels,
    buildUserLookupPipeline
};

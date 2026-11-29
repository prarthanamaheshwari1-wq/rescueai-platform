const express = require("express");
const router = express.Router();
const { sql } = require("../config/db");
const { authenticateToken, authorizeRoles } = require("../middleware/auth");
const { syncAllSources } = require("../services/alerts/alertIngestionService");

const TRUST_LABELS = {
    OFFICIAL_GOV: "Official Government Warning",
    VERIFIED_INTL: "Verified International Warning",
    PRELIMINARY_SENSOR: "Preliminary Monitoring Information",
    WEATHER_THRESHOLD: "Weather-Based Potential Risk",
    AI_PREDICTION: "AI-Generated Risk Prediction"
};


// GET /api/alerts - Fetch active alerts with filters, source & verification metadata
router.get("/", async (req, res) => {
    try {
        const { category, severity, location, source_category: sourceCategory } = req.query;
        const request = new sql.Request();
        const conditions = ["UPPER(A.Status) IN ('ACTIVE', 'UPDATED')"];

        if (category && String(category).toLowerCase() !== "all") {
            request.input("Category", sql.NVarChar(100), String(category).trim());
            conditions.push("LOWER(COALESCE(A.Disaster_Category, A.Alert_Type)) = LOWER(@Category)");
        }
        if (severity && String(severity).toLowerCase() !== "all") {
            request.input("Severity", sql.NVarChar(50), String(severity).trim());
            conditions.push("LOWER(A.Severity) = LOWER(@Severity)");
        }
        if (location && String(location).trim().length > 0) {
            request.input("Location", sql.NVarChar(255), `%${String(location).trim()}%`);
            conditions.push("(A.Location_Name LIKE @Location OR ISNULL(A.Affected_Area, '') LIKE @Location)");
        }
        if (sourceCategory && String(sourceCategory).toLowerCase() !== "all") {
            request.input("SourceCategory", sql.NVarChar(50), String(sourceCategory).trim().toUpperCase());
            conditions.push("UPPER(COALESCE(A.Source_Category, 'WEATHER_THRESHOLD')) = @SourceCategory");
        }

        const result = await request.query(`
            WITH RankedAlerts AS (
                SELECT 
                    A.Alert_id,
                    A.Title,
                    A.Description,
                    A.Alert_Type,
                    COALESCE(A.Disaster_Category, A.Alert_Type) AS Disaster_Category,
                    A.Severity,
                    A.Location_Name,
                    COALESCE(A.Affected_Area, A.Location_Name) AS Affected_Area,
                    A.Latitude,
                    A.Longitude,
                    COALESCE(A.Issuing_Authority, S.Issuing_Authority) AS Issuing_Authority,
                    A.Source_URL,
                    COALESCE(A.Source_Category, 'WEATHER_THRESHOLD') AS Source_Category,
                    COALESCE(A.Verification_Status, 'WEATHER_HEURISTIC') AS Verification_Status,
                    A.Status,
                    A.Issued_At,
                    A.Expires_At,
                    A.Last_Updated_At,
                    ROW_NUMBER() OVER (
                        PARTITION BY COALESCE(A.External_Alert_Id, CONCAT(A.Location_Name, ':', A.Title))
                        ORDER BY A.Last_Updated_At DESC, A.Alert_id DESC
                    ) AS RowNum
                FROM dbo.Alerts A
                LEFT JOIN dbo.Alert_Sources S ON A.Source_id = S.Source_id
                WHERE ${conditions.join(" AND ")}
            )
            SELECT 
                Alert_id, Title, Description, Alert_Type, Disaster_Category,
                Severity, Location_Name, Affected_Area, Latitude, Longitude,
                Issuing_Authority, Source_URL, Source_Category, Verification_Status,
                Status, Issued_At, Expires_At, Last_Updated_At
            FROM RankedAlerts
            WHERE RowNum = 1
            ORDER BY Last_Updated_At DESC, Alert_id DESC;
        `);

        const syncRes = await new sql.Request().query(`
            SELECT MAX(Last_Success_At) AS Last_Synced_At FROM dbo.Alert_Sources;
        `);

        const alerts = (result.recordset || []).map((row) => ({
            ...row,
            Trust_Label: TRUST_LABELS[row.Source_Category] || TRUST_LABELS.WEATHER_THRESHOLD
        }));

        return res.status(200).json({
            alerts,
            lastSyncedAt: syncRes.recordset[0]?.Last_Synced_At || null
        });
    } catch (error) {
        console.error("Get Alerts Route Error:", error.message);
        return res.status(500).json({
            message: "Failed to fetch active alerts from database",
            error: error.message
        });
    }
});

// PUT /api/alerts/:id/resolve

router.put(
    "/:id/resolve",
    authenticateToken,
    authorizeRoles("authority"),
    async (req, res) => {

        try {

            const alertId = Number(req.params.id);

            if (!Number.isSafeInteger(alertId) || alertId <= 0) {
                return res.status(400).json({
                    message: "Valid alert ID is required."
                });
            }

            const request = new sql.Request();

            request.input(
                "AlertId",
                sql.Int,
                alertId
            );

            const result = await request.query(`
    UPDATE Alerts
    SET Status = 'Resolved'
    WHERE Alert_id = @AlertId
`);

            if (result.rowsAffected[0] === 0) {
                return res.status(404).json({
                    message: "Alert not found."
                });
            }

            return res.status(200).json({
                message: "Alert resolved successfully"
            });

        } catch (error) {

            console.error(
                "Resolve Alert Error:",
                error.message
            );

            return res.status(500).json({
                message: "Failed to resolve alert"
            });

        }

    });

// GET /api/alerts/sources - List official & external alert sources and sync times
router.get("/sources", async (_req, res) => {
    try {
        const result = await new sql.Request().query(`
            SELECT Source_id, Source_Code, Source_Name, Issuing_Authority,
                   Source_Category, Verification_Status, Is_Enabled,
                   Last_Polled_At, Last_Success_At, Consecutive_Failures, Last_Error
            FROM dbo.Alert_Sources
            ORDER BY Source_id ASC;
        `);
        return res.status(200).json({ sources: result.recordset || [] });
    } catch (error) {
        console.error("Get Sources Error:", error.message);
        return res.status(500).json({ message: "Failed to fetch alert sources" });
    }
});

// POST /api/alerts/sync - Authority-only manual sync trigger
router.post("/sync", authenticateToken, authorizeRoles("authority"), async (req, res) => {
    try {
        const sourceCode = typeof req.body?.sourceCode === "string" ? req.body.sourceCode.trim() : null;
        const summary = await syncAllSources({ sourceCode });
        return res.status(200).json({ message: "Alert sync completed", summary });
    } catch (error) {
        console.error("Manual Sync Error:", error.message);
        return res.status(500).json({ message: "Failed to sync alerts" });
    }
});

module.exports = router;
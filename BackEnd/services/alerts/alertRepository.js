const { sql } = require("../../config/db");
const { normalizeAlertInput } = require("./alertNormalizer");

async function getSourceByCode(sourceCode) {
    if (!sourceCode) return null;
    const request = new sql.Request();
    request.input("SourceCode", sql.NVarChar(64), sourceCode.trim().toUpperCase());

    const result = await request.query(`
        SELECT TOP 1
            Source_id,
            Source_Code,
            Source_Name,
            Issuing_Authority,
            Feed_URL,
            Source_Category,
            Verification_Status,
            Is_Enabled,
            Poll_Interval_Sec,
            Last_ETag,
            Last_Modified,
            Consecutive_Failures
        FROM dbo.Alert_Sources
        WHERE Source_Code = @SourceCode;
    `);

    return result.recordset[0] || null;
}

async function recordSourcePollResult(sourceCode, {
    success,
    etag = null,
    lastModified = null,
    errorMessage = null
}) {
    if (!sourceCode) return;
    const request = new sql.Request();
    request.input("SourceCode", sql.NVarChar(64), sourceCode.trim().toUpperCase());
    request.input("Success", sql.Bit, success ? 1 : 0);
    request.input("ETag", sql.NVarChar(300), etag || null);
    request.input("LastModified", sql.NVarChar(200), lastModified || null);
    request.input("ErrorMessage", sql.NVarChar(1000), errorMessage ? String(errorMessage).slice(0, 990) : null);

    await request.query(`
        UPDATE dbo.Alert_Sources
        SET
            Last_Polled_At = SYSUTCDATETIME(),
            Last_Success_At = CASE WHEN @Success = 1 THEN SYSUTCDATETIME() ELSE Last_Success_At END,
            Last_ETag = CASE WHEN @Success = 1 AND @ETag IS NOT NULL THEN @ETag ELSE Last_ETag END,
            Last_Modified = CASE WHEN @Success = 1 AND @LastModified IS NOT NULL THEN @LastModified ELSE Last_Modified END,
            Consecutive_Failures = CASE WHEN @Success = 1 THEN 0 ELSE Consecutive_Failures + 1 END,
            Last_Error = CASE WHEN @Success = 1 THEN NULL ELSE @ErrorMessage END,
            Updated_At = SYSUTCDATETIME()
        WHERE Source_Code = @SourceCode;
    `);
}

function bindAlertParams(request, alert, sourceId) {
    request.input("SourceId", sql.Int, sourceId);
    request.input("ExternalAlertId", sql.NVarChar(255), alert.externalAlertId);
    request.input("Title", sql.NVarChar(300), alert.title);
    request.input("Description", sql.NVarChar(sql.MAX), alert.description);
    request.input("AlertType", sql.NVarChar(100), alert.alertType);
    request.input("DisasterCategory", sql.NVarChar(100), alert.disasterCategory);
    request.input("Severity", sql.NVarChar(50), alert.severity);
    request.input("LocationName", sql.NVarChar(255), alert.locationName);
    request.input("AffectedArea", sql.NVarChar(500), alert.affectedArea);
    request.input("Latitude", sql.Decimal(9, 6), alert.latitude);
    request.input("Longitude", sql.Decimal(9, 6), alert.longitude);
    request.input("IssuingAuthority", sql.NVarChar(200), alert.issuingAuthority);
    request.input("SourceURL", sql.NVarChar(1000), alert.sourceUrl);
    request.input("SourceCategory", sql.NVarChar(50), alert.sourceCategory);
    request.input("VerificationStatus", sql.NVarChar(50), alert.verificationStatus);
    request.input("Status", sql.NVarChar(50), alert.status);
    request.input("IssuedAt", sql.DateTime2, alert.issuedAt);
    request.input("ExpiresAt", sql.DateTime2, alert.expiresAt);
    request.input("LastUpdatedAt", sql.DateTime2, alert.lastUpdatedAt);
    request.input("PayloadHash", sql.NVarChar(128), alert.payloadHash);
}

async function upsertAlert(rawAlert) {
    const normalized = normalizeAlertInput(rawAlert);
    const sourceRecord = normalized.sourceCode
        ? await getSourceByCode(normalized.sourceCode)
        : null;
    const sourceId = sourceRecord ? sourceRecord.Source_id : null;

    // Enforce source classification from registered source when available
    if (sourceRecord) {
        normalized.sourceCategory = sourceRecord.Source_Category;
        normalized.verificationStatus = sourceRecord.Verification_Status;
        if (!rawAlert.issuingAuthority) {
            normalized.issuingAuthority = sourceRecord.Issuing_Authority;
        }
    }

    const transaction = new sql.Transaction();
    await transaction.begin();

    try {
        let existing = null;

        if (sourceId !== null && normalized.externalAlertId) {
            const lookupByExt = new sql.Request(transaction);
            lookupByExt.input("SourceId", sql.Int, sourceId);
            lookupByExt.input("ExternalAlertId", sql.NVarChar(255), normalized.externalAlertId);

            const res = await lookupByExt.query(`
                SELECT TOP 1
                    Alert_id,
                    Status,
                    Severity,
                    Payload_Hash
                FROM dbo.Alerts WITH (UPDLOCK, HOLDLOCK)
                WHERE Source_id = @SourceId
                  AND External_Alert_Id = @ExternalAlertId;
            `);
            existing = res.recordset[0] || null;
        } else if (normalized.sourceCategory === "WEATHER_THRESHOLD") {
            const lookupWeather = new sql.Request(transaction);
            lookupWeather.input("Title", sql.NVarChar(300), normalized.title);
            lookupWeather.input("LocationName", sql.NVarChar(255), normalized.locationName);

            const res = await lookupWeather.query(`
                SELECT TOP 1
                    Alert_id,
                    Status,
                    Severity,
                    Payload_Hash
                FROM dbo.Alerts WITH (UPDLOCK, HOLDLOCK)
                WHERE Title = @Title
                  AND Location_Name = @LocationName
                  AND Source_Category = 'WEATHER_THRESHOLD'
                  AND UPPER(Status) = 'ACTIVE';
            `);
            existing = res.recordset[0] || null;
        }

        if (!existing) {
            const insertReq = new sql.Request(transaction);
            bindAlertParams(insertReq, normalized, sourceId);

            const insertedRes = await insertReq.query(`
                INSERT INTO dbo.Alerts (
                    Source_id,
                    External_Alert_Id,
                    Title,
                    Description,
                    Alert_Type,
                    Disaster_Category,
                    Severity,
                    Location_Name,
                    Affected_Area,
                    Latitude,
                    Longitude,
                    Issuing_Authority,
                    Source_URL,
                    Source_Category,
                    Verification_Status,
                    Status,
                    Issued_At,
                    Expires_At,
                    Last_Updated_At,
                    Payload_Hash
                )
                OUTPUT INSERTED.Alert_id AS Alert_id
                VALUES (
                    @SourceId,
                    @ExternalAlertId,
                    @Title,
                    @Description,
                    @AlertType,
                    @DisasterCategory,
                    @Severity,
                    @LocationName,
                    @AffectedArea,
                    @Latitude,
                    @Longitude,
                    @IssuingAuthority,
                    @SourceURL,
                    @SourceCategory,
                    @VerificationStatus,
                    @Status,
                    @IssuedAt,
                    @ExpiresAt,
                    @LastUpdatedAt,
                    @PayloadHash
                );
            `);

            const newAlertId = insertedRes.recordset[0].Alert_id;

            const histReq = new sql.Request(transaction);
            histReq.input("AlertId", sql.Int, newAlertId);
            histReq.input("PreviousStatus", sql.NVarChar(50), null);
            histReq.input("NewStatus", sql.NVarChar(50), normalized.status);
            histReq.input("PreviousSeverity", sql.NVarChar(50), null);
            histReq.input("NewSeverity", sql.NVarChar(50), normalized.severity);
            histReq.input("ChangeReason", sql.NVarChar(300), "Initial alert ingested");
            histReq.input("PayloadHash", sql.NVarChar(128), normalized.payloadHash);

            await histReq.query(`
                INSERT INTO dbo.Alert_Update_History (
                    Alert_id,
                    Previous_Status,
                    New_Status,
                    Previous_Severity,
                    New_Severity,
                    Change_Reason,
                    Payload_Hash
                )
                VALUES (
                    @AlertId,
                    @PreviousStatus,
                    @NewStatus,
                    @PreviousSeverity,
                    @NewSeverity,
                    @ChangeReason,
                    @PayloadHash
                );
            `);

            await transaction.commit();
            return { action: "inserted", alertId: newAlertId };
        }

        // Duplicate / unchanged payload check
        if (existing.Payload_Hash && existing.Payload_Hash === normalized.payloadHash) {
            const touchReq = new sql.Request(transaction);
            touchReq.input("AlertId", sql.Int, existing.Alert_id);
            touchReq.input("LastUpdatedAt", sql.DateTime2, normalized.lastUpdatedAt);
            await touchReq.query(`
                UPDATE dbo.Alerts
                SET Last_Updated_At = @LastUpdatedAt
                WHERE Alert_id = @AlertId;
            `);
            await transaction.commit();
            return { action: "unchanged", alertId: existing.Alert_id };
        }

        // Preserve manual authority resolution if incoming feed is still Active
        const effectiveStatus =
            existing.Status &&
            existing.Status.toLowerCase() === "resolved" &&
            normalized.status === "Active"
                ? "Resolved"
                : normalized.status;

        const updateReq = new sql.Request(transaction);
        bindAlertParams(updateReq, { ...normalized, status: effectiveStatus }, sourceId);
        updateReq.input("AlertId", sql.Int, existing.Alert_id);

        await updateReq.query(`
            UPDATE dbo.Alerts
            SET
                Source_id = COALESCE(@SourceId, Source_id),
                External_Alert_Id = COALESCE(@ExternalAlertId, External_Alert_Id),
                Title = @Title,
                Description = @Description,
                Alert_Type = @AlertType,
                Disaster_Category = @DisasterCategory,
                Severity = @Severity,
                Location_Name = @LocationName,
                Affected_Area = @AffectedArea,
                Latitude = @Latitude,
                Longitude = @Longitude,
                Issuing_Authority = @IssuingAuthority,
                Source_URL = @SourceURL,
                Source_Category = @SourceCategory,
                Verification_Status = @VerificationStatus,
                Status = @Status,
                Expires_At = @ExpiresAt,
                Last_Updated_At = @LastUpdatedAt,
                Payload_Hash = @PayloadHash
            WHERE Alert_id = @AlertId;
        `);

        const histReq = new sql.Request(transaction);
        histReq.input("AlertId", sql.Int, existing.Alert_id);
        histReq.input("PreviousStatus", sql.NVarChar(50), existing.Status);
        histReq.input("NewStatus", sql.NVarChar(50), effectiveStatus);
        histReq.input("PreviousSeverity", sql.NVarChar(50), existing.Severity);
        histReq.input("NewSeverity", sql.NVarChar(50), normalized.severity);
        histReq.input("ChangeReason", sql.NVarChar(300), "Official alert updated");
        histReq.input("PayloadHash", sql.NVarChar(128), normalized.payloadHash);

        await histReq.query(`
            INSERT INTO dbo.Alert_Update_History (
                Alert_id,
                Previous_Status,
                New_Status,
                Previous_Severity,
                New_Severity,
                Change_Reason,
                Payload_Hash
            )
            VALUES (
                @AlertId,
                @PreviousStatus,
                @NewStatus,
                @PreviousSeverity,
                @NewSeverity,
                @ChangeReason,
                @PayloadHash
            );
        `);

        await transaction.commit();
        return { action: "updated", alertId: existing.Alert_id };
    } catch (error) {
        if (transaction._aborted !== true) {
            try {
                await transaction.rollback();
            } catch (_) {
                // Ignore rollback failure if transaction never started
            }
        }
        throw error;
    }
}

async function expireOutdatedAlerts() {
    const transaction = new sql.Transaction();
    await transaction.begin();

    try {
        const selectReq = new sql.Request(transaction);
        const toExpire = await selectReq.query(`
            SELECT Alert_id, Status, Severity, Payload_Hash
            FROM dbo.Alerts WITH (UPDLOCK, HOLDLOCK)
            WHERE Expires_At IS NOT NULL
              AND Expires_At <= SYSUTCDATETIME()
              AND UPPER(Status) IN ('ACTIVE', 'UPDATED');
        `);

        for (const row of toExpire.recordset) {
            const updReq = new sql.Request(transaction);
            updReq.input("AlertId", sql.Int, row.Alert_id);
            await updReq.query(`
                UPDATE dbo.Alerts
                SET Status = 'Expired',
                    Last_Updated_At = SYSUTCDATETIME()
                WHERE Alert_id = @AlertId;
            `);

            const histReq = new sql.Request(transaction);
            histReq.input("AlertId", sql.Int, row.Alert_id);
            histReq.input("PreviousStatus", sql.NVarChar(50), row.Status);
            histReq.input("NewStatus", sql.NVarChar(50), "Expired");
            histReq.input("PreviousSeverity", sql.NVarChar(50), row.Severity);
            histReq.input("NewSeverity", sql.NVarChar(50), row.Severity);
            histReq.input("ChangeReason", sql.NVarChar(300), "Alert passed expiry timestamp");
            histReq.input("PayloadHash", sql.NVarChar(128), row.Payload_Hash || null);

            await histReq.query(`
                INSERT INTO dbo.Alert_Update_History (
                    Alert_id,
                    Previous_Status,
                    New_Status,
                    Previous_Severity,
                    New_Severity,
                    Change_Reason,
                    Payload_Hash
                )
                VALUES (
                    @AlertId,
                    @PreviousStatus,
                    @NewStatus,
                    @PreviousSeverity,
                    @NewSeverity,
                    @ChangeReason,
                    @PayloadHash
                );
            `);
        }

        await transaction.commit();
        return toExpire.recordset.length;
    } catch (error) {
        try {
            await transaction.rollback();
        } catch (_) {}
        throw error;
    }
}

module.exports = {
    getSourceByCode,
    recordSourcePollResult,
    upsertAlert,
    expireOutdatedAlerts
};
const { sql } = require("../../config/db");
const {
    getSourceByCode,
    recordSourcePollResult,
    upsertAlert,
    expireOutdatedAlerts
} = require("./alertRepository");
const {
    fetchRssFeed,
    fetchUsgsEarthquakes,
    fetchFirmsHotspots
} = require("./feedFetchers");
const { sendRealLifeAlertNotifications } = require("./pushNotificationService");

let schedulerTimer = null;
let isSyncRunning = false;

function getOptionalRedis() {
    try {
        const redisCfg = require("../../config/redis");
        if (redisCfg && redisCfg.client && redisCfg.client.isOpen) {
            return redisCfg.client;
        }
        if (redisCfg && redisCfg.isOpen) {
            return redisCfg;
        }
    } catch (_) {
        // Optional redis config may use a different name or global
    }
    if (global.redisClient && global.redisClient.isOpen) {
        return global.redisClient;
    }
    return null;
}

async function getEnabledSources(onlySourceCode = null) {
    const request = new sql.Request();
    let query = `
        SELECT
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
            Last_Polled_At,
            Consecutive_Failures
        FROM dbo.Alert_Sources
        WHERE Is_Enabled = 1
    `;

    if (onlySourceCode) {
        request.input("SourceCode", sql.NVarChar(64), onlySourceCode.trim().toUpperCase());
        query += ` AND Source_Code = @SourceCode`;
    }

    query += ` ORDER BY Source_id ASC;`;
    const result = await request.query(query);
    return result.recordset || [];
}

async function fetchFromSource(source) {
    const code = (source.Source_Code || "").toUpperCase();

    if (code === "USGS_EQ") {
        return fetchUsgsEarthquakes(source.Feed_URL);
    }

    if (code === "NASA_FIRMS") {
        return fetchFirmsHotspots(source.Feed_URL);
    }

    if (code === "SACHET_CAP" || code === "IMD_CAP" || code === "GDACS") {
        return fetchRssFeed({
            sourceCode: code,
            feedUrl: source.Feed_URL,
            sourceCategory: source.Source_Category,
            defaultAuthority: source.Issuing_Authority,
            etag: source.Last_ETag,
            lastModified: source.Last_Modified
        });
    }

    return { notModified: false, alerts: [], skipped: true, reason: `No fetcher configured for ${code}` };
}

async function syncSingleSource(source, { customFetcher = null } = {}) {
    const code = source.Source_Code;
    const summary = {
        sourceCode: code,
        fetched: 0,
        inserted: 0,
        updated: 0,
        unchanged: 0,
        notModified: false,
        skipped: false,
        error: null
    };

    try {
        const result = customFetcher
            ? await customFetcher(source)
            : await fetchFromSource(source);

        if (result.skipped) {
            summary.skipped = true;
            return summary;
        }

        await recordSourcePollResult(code, {
            success: true,
            etag: result.etag || null,
            lastModified: result.lastModified || null
        });

        if (result.notModified) {
            summary.notModified = true;
            return summary;
        }

        const items = Array.isArray(result.alerts) ? result.alerts : [];
        summary.fetched = items.length;
        const newlyInsertedAlerts = [];

        for (const item of items) {
            const outcome = await upsertAlert({
                ...item,
                sourceCode: item.sourceCode || code,
                sourceCategory: item.sourceCategory || source.Source_Category,
                issuingAuthority: item.issuingAuthority || source.Issuing_Authority
            });

            if (outcome.action === "inserted") {
                summary.inserted += 1;
                newlyInsertedAlerts.push({
                    ...item,
                    alertId: outcome.alertId,
                    sourceCode: item.sourceCode || code,
                    sourceCategory: item.sourceCategory || source.Source_Category,
                    issuingAuthority: item.issuingAuthority || source.Issuing_Authority
                });
            } else if (outcome.action === "updated") {
                summary.updated += 1;
            } else {
                summary.unchanged += 1;
            }
        }

        if (newlyInsertedAlerts.length > 0) {
            try {
                const pushResult = await sendRealLifeAlertNotifications(newlyInsertedAlerts);
                console.log(`[AlertIngestion] Push dispatch for ${code}:`, pushResult);
            } catch (pushErr) {
                console.error(`[AlertIngestion] Push dispatch error for ${code}:`, pushErr.message);
            }
        }

        return summary;
    } catch (error) {
        summary.error = error.message;
        try {
            await recordSourcePollResult(code, {
                success: false,
                errorMessage: error.message
            });
        } catch (dbErr) {
            console.error(`Failed to log poll error for ${code}:`, dbErr.message);
        }
        console.error(`[AlertIngestion] ${code} sync failed:`, error.message);
        return summary;
    }
}

async function syncAllSources(options = {}) {
    if (isSyncRunning) {
        return { skipped: true, reason: "Sync already in progress", results: [] };
    }

    isSyncRunning = true;
    const redis = getOptionalRedis();
    const lockKey = "rescueai:alerts:sync_lock";

    try {
        if (redis && typeof redis.set === "function") {
            const acquired = await redis.set(lockKey, Date.now().toString(), { NX: true, EX: 120 });
            if (!acquired) {
                return { skipped: true, reason: "Locked by another worker", results: [] };
            }
        }

        let expiredCount = 0;
        try {
            expiredCount = await expireOutdatedAlerts();
        } catch (expErr) {
            console.error("[AlertIngestion] expireOutdatedAlerts failed:", expErr.message);
        }

        const sources = options.sourceCode
            ? [await getSourceByCode(options.sourceCode)].filter(Boolean)
            : await getEnabledSources();

        const results = [];
        for (const source of sources) {
            const res = await syncSingleSource(source, options);
            results.push(res);
        }

        if (redis && typeof redis.del === "function") {
            try {
                await redis.del("rescueai:alerts:feed_cache");
            } catch (_) { }
        }

        return {
            skipped: false,
            syncedAt: new Date().toISOString(),
            expiredCount,
            results
        };
    } finally {
        isSyncRunning = false;
        if (redis && typeof redis.del === "function") {
            try {
                await redis.del(lockKey);
            } catch (_) { }
        }
    }
}

function startAlertScheduler({ intervalMs = 5 * 60 * 1000, runImmediately = false } = {}) {
    if (schedulerTimer) {
        clearInterval(schedulerTimer);
    }

    if (runImmediately) {
        syncAllSources().catch((err) => {
            console.error("[AlertIngestion] Initial sync error:", err.message);
        });
    }

    schedulerTimer = setInterval(() => {
        syncAllSources().catch((err) => {
            console.error("[AlertIngestion] Scheduled sync error:", err.message);
        });
    }, intervalMs);

    if (typeof schedulerTimer.unref === "function") {
        schedulerTimer.unref();
    }

    return schedulerTimer;
}

function stopAlertScheduler() {
    if (schedulerTimer) {
        clearInterval(schedulerTimer);
        schedulerTimer = null;
    }
}

module.exports = {
    getEnabledSources,
    syncSingleSource,
    syncAllSources,
    startAlertScheduler,
    stopAlertScheduler
};
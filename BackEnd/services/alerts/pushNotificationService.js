const webpush = require("web-push");
const { sql } = require("../../config/db");

const REAL_LIFE_CATEGORIES = new Set([
    "OFFICIAL_GOV",
    "VERIFIED_INTL",
    "PRELIMINARY_SENSOR",
    "WEATHER_THRESHOLD"
]);

let isConfigured = false;

function ensureVapidConfigured() {
    if (isConfigured) return true;
    const publicKey = process.env.VAPID_PUBLIC_KEY;
    const privateKey = process.env.VAPID_PRIVATE_KEY;
    const subject = process.env.VAPID_SUBJECT || "mailto:admin@rescueai.local";

    if (!publicKey || !privateKey) {
        console.warn("[PushService] VAPID keys missing in .env; push notifications skipped.");
        return false;
    }

    webpush.setVapidDetails(subject, publicKey, privateKey);
    isConfigured = true;
    return true;
}

async function savePushSubscription({ userId = null, subscription, userAgent = null }) {
    if (!subscription?.endpoint || !subscription?.keys?.p256dh || !subscription?.keys?.auth) {
        throw new Error("Invalid push subscription object");
    }

    const endpoint = String(subscription.endpoint).slice(0, 800);
    const request = new sql.Request();
    request.input("UserId", sql.Int, userId);
    request.input("Endpoint", sql.NVarChar(800), endpoint);
    request.input("P256dhKey", sql.NVarChar(500), subscription.keys.p256dh);
    request.input("AuthKey", sql.NVarChar(500), subscription.keys.auth);
    request.input("UserAgent", sql.NVarChar(500), userAgent ? String(userAgent).slice(0, 490) : null);

    await request.query(`
        MERGE dbo.Push_Subscriptions AS target
        USING (SELECT @Endpoint AS Endpoint) AS src
        ON target.Endpoint = src.Endpoint
        WHEN MATCHED THEN
            UPDATE SET
                User_id = COALESCE(@UserId, target.User_id),
                P256dh_Key = @P256dhKey,
                Auth_Key = @AuthKey,
                User_Agent = COALESCE(@UserAgent, target.User_Agent),
                Is_Active = 1,
                Last_Seen_At = SYSUTCDATETIME()
        WHEN NOT MATCHED THEN
            INSERT (User_id, Endpoint, P256dh_Key, Auth_Key, User_Agent, Is_Active, Last_Seen_At)
            VALUES (@UserId, @Endpoint, @P256dhKey, @AuthKey, @UserAgent, 1, SYSUTCDATETIME());
    `);
}

async function removePushSubscription(endpoint) {
    if (!endpoint) return;
    const request = new sql.Request();
    request.input("Endpoint", sql.NVarChar(800), String(endpoint).slice(0, 800));
    await request.query(`
        DELETE FROM dbo.Push_Subscriptions WHERE Endpoint = @Endpoint;
    `);
}

async function getActiveSubscriptions() {
    const result = await new sql.Request().query(`
        SELECT Subscription_id, User_id, Endpoint, P256dh_Key, Auth_Key
        FROM dbo.Push_Subscriptions
        WHERE Is_Active = 1;
    `);
    return result.recordset || [];
}

async function sendRealLifeAlertNotifications(newAlerts = []) {
    const eligibleAlerts = (newAlerts || []).filter((alert) => {
        const cat = String(alert.sourceCategory || "").toUpperCase();
        return REAL_LIFE_CATEGORIES.has(cat);
    });

    if (eligibleAlerts.length === 0) return { sent: 0, failed: 0 };
    if (!ensureVapidConfigured()) return { sent: 0, failed: 0 };

    const subs = await getActiveSubscriptions();
    if (subs.length === 0) return { sent: 0, failed: 0 };

    const alertsToNotify = eligibleAlerts.slice(0, 3);
    let sent = 0;
    let failed = 0;

    for (const alert of alertsToNotify) {
        const payload = JSON.stringify({
            title: `[${alert.severity || "Alert"}] ${alert.title}`,
            body: `${alert.locationName || "Affected Area"} — ${alert.issuingAuthority || "Verified Feed"}`,
            url: alert.sourceUrl || "/alerts",
            alertId: alert.alertId || null,
            sourceCategory: alert.sourceCategory
        });

        for (const sub of subs) {
            const pushConfig = {
                endpoint: sub.Endpoint,
                keys: {
                    p256dh: sub.P256dh_Key,
                    auth: sub.Auth_Key
                }
            };

            try {
                await webpush.sendNotification(pushConfig, payload);
                sent += 1;
            } catch (err) {
                failed += 1;
                if (err.statusCode === 404 || err.statusCode === 410) {
                    await removePushSubscription(sub.Endpoint).catch(() => {});
                } else {
                    console.error("[PushService] Send error:", err.message);
                }
            }
        }
    }

    return { sent, failed };
}

module.exports = {
    savePushSubscription,
    removePushSubscription,
    sendRealLifeAlertNotifications
};
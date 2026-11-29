const { sql } = require("../../config/db");

const SEVERITY_RANK = {
    Minor: 1,
    Moderate: 2,
    Severe: 3,
    Extreme: 4,
    Unknown: 0
};

function isTestMode() {
    return String(process.env.NOTIFICATIONS_TEST_MODE || "true").toLowerCase() !== "false";
}

async function dispatchAlertNotificationsTestMode(alert) {
    const testMode = isTestMode();
    const deliveryMode = testMode ? "TEST_MODE" : "LIVE";

    if (!testMode && String(process.env.LIVE_ALERTS_AUTHORIZED || "false").toLowerCase() !== "true") {
        throw new Error("Live emergency notifications blocked: LIVE_ALERTS_AUTHORIZED is not true");
    }

    const prefsRes = await new sql.Request().query(`
        SELECT
            Preference_id,
            User_Id,
            Push_Opt_In,
            Push_Subscription_JSON,
            Sms_Opt_In,
            Phone_Number,
            Phone_Verified,
            Whatsapp_Opt_In,
            Whatsapp_Consent_At,
            Preferred_Categories,
            Min_Severity,
            Preferred_Location
        FROM dbo.User_Alert_Preferences
        WHERE Push_Opt_In = 1 OR Sms_Opt_In = 1 OR Whatsapp_Opt_In = 1;
    `);

    const users = prefsRes.recordset || [];
    const alertRank = SEVERITY_RANK[alert.severity] ?? 0;
    let loggedCount = 0;

    for (const user of users) {
        const minRank = SEVERITY_RANK[user.Min_Severity] ?? 2;
        if (alertRank < minRank) continue;

        if (user.Preferred_Location && alert.locationName) {
            const prefLoc = user.Preferred_Location.trim().toLowerCase();
            const alertLoc = alert.locationName.trim().toLowerCase();
            if (prefLoc && !alertLoc.includes(prefLoc)) continue;
        }

        const channels = [];
        if (user.Push_Opt_In && user.Push_Subscription_JSON) channels.push("PUSH");
        if (user.Sms_Opt_In && user.Phone_Verified && user.Phone_Number) channels.push("SMS");
        if (user.Whatsapp_Opt_In && user.Phone_Verified && user.Whatsapp_Consent_At && user.Phone_Number) {
            channels.push("WHATSAPP");
        }

        for (const channel of channels) {
            const req = new sql.Request();
            req.input("AlertId", sql.Int, alert.alertId);
            req.input("UserId", sql.Int, user.User_Id);
            req.input("Channel", sql.NVarChar(32), channel);
            req.input("DeliveryMode", sql.NVarChar(20), deliveryMode);
            req.input("DeliveryStatus", sql.NVarChar(32), testMode ? "TEST_LOGGED" : "QUEUED");

            await req.query(`
                INSERT INTO dbo.Notification_Delivery_Logs (
                    Alert_id,
                    User_Id,
                    Channel,
                    Delivery_Mode,
                    Delivery_Status
                )
                VALUES (
                    @AlertId,
                    @UserId,
                    @Channel,
                    @DeliveryMode,
                    @DeliveryStatus
                );
            `);
            loggedCount += 1;
        }
    }

    return { deliveryMode, loggedCount };
}

module.exports = {
    isTestMode,
    dispatchAlertNotificationsTestMode
};
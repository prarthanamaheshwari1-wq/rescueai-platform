const express = require("express");
const router = express.Router();
const { authenticateToken } = require("../middleware/auth");
const {
    savePushSubscription,
    removePushSubscription
} = require("../services/alerts/pushNotificationService");

router.get("/vapid-public-key", (_req, res) => {
    const publicKey = process.env.VAPID_PUBLIC_KEY;
    if (!publicKey) {
        return res.status(500).json({ message: "VAPID public key not configured" });
    }
    return res.status(200).json({ publicKey });
});

router.post("/subscribe", authenticateToken, async (req, res) => {
    try {
        const { subscription } = req.body || {};
        const userId = req.user?.userId || req.user?.id || req.user?.User_id || null;
        await savePushSubscription({
            userId,
            subscription,
            userAgent: req.get("User-Agent")
        });
        return res.status(201).json({ message: "Push notification subscribed" });
    } catch (error) {
        console.error("Subscribe Push Error:", error.message);
        return res.status(400).json({ message: error.message || "Failed to subscribe" });
    }
});

router.post("/unsubscribe", authenticateToken, async (req, res) => {
    try {
        const { endpoint } = req.body || {};
        await removePushSubscription(endpoint);
        return res.status(200).json({ message: "Push notification unsubscribed" });
    } catch (error) {
        console.error("Unsubscribe Push Error:", error.message);
        return res.status(500).json({ message: "Failed to unsubscribe" });
    }
});

module.exports = router;
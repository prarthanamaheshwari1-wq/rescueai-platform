const crypto = require("crypto");

const ALLOWED_DISASTER_CATEGORIES = [
    "Earthquake",
    "Flood",
    "Cyclone",
    "Tsunami",
    "Landslide",
    "Heatwave",
    "Heavy Rainfall",
    "Storm",
    "Thunderstorm",
    "Forest Fire",
    "Other Natural Disaster"
];

const ALLOWED_SEVERITIES = ["Extreme", "Severe", "Moderate", "Minor", "Unknown"];

const ALLOWED_STATUSES = ["Active", "Updated", "Expired", "Cancelled", "Resolved"];

const SOURCE_CLASSIFICATION_RULES = {
    OFFICIAL_GOV: {
        sourceCategory: "OFFICIAL_GOV",
        verificationStatus: "VERIFIED_OFFICIAL",
        trustLabel: "Official Government Warning"
    },
    VERIFIED_INTL: {
        sourceCategory: "VERIFIED_INTL",
        verificationStatus: "VERIFIED_INTERNATIONAL",
        trustLabel: "Verified International Warning"
    },
    PRELIMINARY_SENSOR: {
        sourceCategory: "PRELIMINARY_SENSOR",
        verificationStatus: "PRELIMINARY_MONITORING",
        trustLabel: "Preliminary Monitoring Information"
    },
    WEATHER_THRESHOLD: {
        sourceCategory: "WEATHER_THRESHOLD",
        verificationStatus: "WEATHER_HEURISTIC",
        trustLabel: "Weather-Based Potential Risk"
    },
    AI_PREDICTION: {
        sourceCategory: "AI_PREDICTION",
        verificationStatus: "AI_MODEL_OUTPUT",
        trustLabel: "AI-Generated Risk Prediction"
    }
};

function normalizeDisasterCategory(rawCategory, rawText = "") {
    const combined = `${rawCategory || ""} ${rawText || ""}`.toLowerCase();

    if (combined.includes("earthquake") || combined.includes("seismic") || /\beq\b/.test(combined)) {
        return "Earthquake";
    }
    if (combined.includes("tsunami")) {
        return "Tsunami";
    }
    if (combined.includes("cyclone") || combined.includes("typhoon") || combined.includes("hurricane") || /\btc\b/.test(combined)) {
        return "Cyclone";
    }
    if (combined.includes("landslide") || combined.includes("mudslide") || combined.includes("avalanche")) {
        return "Landslide";
    }
    if (combined.includes("heatwave") || combined.includes("heat wave") || combined.includes("extreme heat")) {
        return "Heatwave";
    }
    if (combined.includes("thunderstorm") || combined.includes("lightning")) {
        return "Thunderstorm";
    }
    if (combined.includes("heavy rain") || combined.includes("cloudburst") || combined.includes("torrential")) {
        return "Heavy Rainfall";
    }
    if (combined.includes("flood") || combined.includes("inundation") || /\bfl\b/.test(combined)) {
        return "Flood";
    }
    if (combined.includes("storm") || combined.includes("squall") || combined.includes("gale")) {
        return "Storm";
    }
    if (combined.includes("forest fire") || combined.includes("wildfire") || combined.includes("fire") || /\bwf\b/.test(combined)) {
        return "Forest Fire";
    }
    if (ALLOWED_DISASTER_CATEGORIES.includes(rawCategory)) {
        return rawCategory;
    }
    return "Other Natural Disaster";
}

function normalizeSeverity(rawSeverity) {
    if (!rawSeverity || typeof rawSeverity !== "string") {
        return "Unknown";
    }
    const val = rawSeverity.trim().toLowerCase();
    if (["extreme", "red", "emergency", "critical", "warning"].includes(val)) return "Extreme";
    if (["severe", "orange", "high", "alert"].includes(val)) return "Severe";
    if (["moderate", "amber", "yellow", "medium"].includes(val)) return "Moderate";
    if (["minor", "low", "green", "watch", "advisory", "info"].includes(val)) return "Minor";
    return "Unknown";
}

function normalizeStatus(rawStatus, expiresAt = null) {
    if (expiresAt) {
        const expTime = new Date(expiresAt).getTime();
        if (!Number.isNaN(expTime) && expTime <= Date.now()) {
            return "Expired";
        }
    }
    if (!rawStatus || typeof rawStatus !== "string") {
        return "Active";
    }
    const val = rawStatus.trim().toLowerCase();
    if (val === "resolved") return "Resolved";
    if (val === "expired") return "Expired";
    if (val === "cancelled" || val === "canceled") return "Cancelled";
    if (val === "updated") return "Updated";
    return "Active";
}

function parseCoordinate(value, min, max) {
    if (value === null || value === undefined || value === "") return null;
    const num = Number(value);
    if (!Number.isFinite(num) || num < min || num > max) return null;
    return Number(num.toFixed(6));
}

function parseTimestamp(value, fallbackDate = new Date()) {
    if (!value) return fallbackDate;
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? fallbackDate : parsed;
}

function sanitizeUrl(rawUrl) {
    if (!rawUrl || typeof rawUrl !== "string") return null;
    try {
        const parsed = new URL(rawUrl.trim());
        if (parsed.protocol === "https:" || parsed.protocol === "http:") {
            return parsed.toString();
        }
        return null;
    } catch {
        return null;
    }
}

function resolveClassification(requestedClassification) {
    const key = typeof requestedClassification === "string"
        ? requestedClassification.trim().toUpperCase()
        : "WEATHER_THRESHOLD";

    // Never allow AI or weather heuristic outputs to self-claim official government status
    if (!SOURCE_CLASSIFICATION_RULES[key]) {
        return SOURCE_CLASSIFICATION_RULES.WEATHER_THRESHOLD;
    }
    return SOURCE_CLASSIFICATION_RULES[key];
}

function computePayloadHash(normalizedAlert) {
    const canonical = JSON.stringify({
        title: normalizedAlert.title,
        description: normalizedAlert.description,
        disasterCategory: normalizedAlert.disasterCategory,
        severity: normalizedAlert.severity,
        status: normalizedAlert.status,
        locationName: normalizedAlert.locationName,
        affectedArea: normalizedAlert.affectedArea,
        latitude: normalizedAlert.latitude,
        longitude: normalizedAlert.longitude,
        expiresAt: normalizedAlert.expiresAt ? normalizedAlert.expiresAt.toISOString() : null
    });
    return crypto.createHash("sha256").update(canonical).digest("hex");
}

function normalizeAlertInput(raw = {}) {
    const title = typeof raw.title === "string" ? raw.title.trim() : "";
    if (!title) {
        throw new Error("Alert title is required");
    }

    const locationName = typeof raw.locationName === "string" && raw.locationName.trim().length > 0
        ? raw.locationName.trim()
        : "Unspecified Location";

    const classification = resolveClassification(raw.sourceCategory);
    const disasterCategory = normalizeDisasterCategory(
        raw.disasterCategory || raw.alertType,
        `${title} ${raw.description || ""} ${locationName}`
    );
    const severity = normalizeSeverity(raw.severity);
    const latitude = parseCoordinate(raw.latitude, -90, 90);
    const longitude = parseCoordinate(raw.longitude, -180, 180);
    const issuedAt = parseTimestamp(raw.issuedAt);
    const expiresAt = raw.expiresAt ? parseTimestamp(raw.expiresAt, null) : null;
    const status = normalizeStatus(raw.status, expiresAt);
    const lastUpdatedAt = parseTimestamp(raw.lastUpdatedAt, new Date());

    const normalized = {
        sourceCode: typeof raw.sourceCode === "string" && raw.sourceCode.trim()
            ? raw.sourceCode.trim().toUpperCase()
            : null,
        externalAlertId: typeof raw.externalAlertId === "string" && raw.externalAlertId.trim()
            ? raw.externalAlertId.trim().slice(0, 250)
            : null,
        title: title.slice(0, 295),
        description: typeof raw.description === "string" && raw.description.trim()
            ? raw.description.trim()
            : `${disasterCategory} alert for ${locationName}.`,
        alertType: typeof raw.alertType === "string" && raw.alertType.trim()
            ? raw.alertType.trim().slice(0, 95)
            : disasterCategory,
        disasterCategory,
        severity: ALLOWED_SEVERITIES.includes(severity) ? severity : "Unknown",
        locationName: locationName.slice(0, 250),
        affectedArea: typeof raw.affectedArea === "string" && raw.affectedArea.trim()
            ? raw.affectedArea.trim().slice(0, 495)
            : locationName.slice(0, 495),
        latitude,
        longitude,
        issuingAuthority: typeof raw.issuingAuthority === "string" && raw.issuingAuthority.trim()
            ? raw.issuingAuthority.trim().slice(0, 195)
            : classification.trustLabel,
        sourceUrl: sanitizeUrl(raw.sourceUrl),
        sourceCategory: classification.sourceCategory,
        verificationStatus: classification.verificationStatus,
        trustLabel: classification.trustLabel,
        status: ALLOWED_STATUSES.includes(status) ? status : "Active",
        issuedAt,
        expiresAt,
        lastUpdatedAt
    };

    normalized.payloadHash = computePayloadHash(normalized);
    return normalized;
}

module.exports = {
    ALLOWED_DISASTER_CATEGORIES,
    ALLOWED_SEVERITIES,
    ALLOWED_STATUSES,
    SOURCE_CLASSIFICATION_RULES,
    normalizeDisasterCategory,
    normalizeSeverity,
    normalizeStatus,
    resolveClassification,
    computePayloadHash,
    normalizeAlertInput
};
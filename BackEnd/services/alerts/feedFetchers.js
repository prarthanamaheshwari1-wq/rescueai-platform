function decodeXmlEntities(str = "") {
    return String(str)
        .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1")
        .replace(/&amp;/g, "&")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">")
        .replace(/&quot;/g, '"')
        .replace(/&#39;/g, "'")
        .trim();
}

function extractXmlTag(block, tagNames) {
    const names = Array.isArray(tagNames) ? tagNames : [tagNames];
    for (const name of names) {
        const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        const regex = new RegExp(`<${escaped}(?:\\s[^>]*)?>([\\s\\S]*?)<\\/${escaped}>`, "i");
        const match = block.match(regex);
        if (match && match[1] !== undefined) {
            return decodeXmlEntities(match[1].replace(/<[^>]+>/g, " ").replace(/\s+/g, " "));
        }
    }
    return "";
}

function parseRssItems(xmlText) {
    const items = [];
    const itemRegex = /<(?:item|entry)(?:\s[^>]*)?>([\s\S]*?)<\/(?:item|entry)>/gi;
    let match;
    while ((match = itemRegex.exec(xmlText)) !== null) {
        items.push(match[1]);
    }
    return items;
}

async function fetchWithTimeout(url, options = {}, timeoutMs = 12000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
        return await fetch(url, {
            ...options,
            signal: controller.signal,
            headers: {
                "User-Agent": "RescueAI-DisasterAlertIngestor/1.0",
                ...(options.headers || {})
            }
        });
    } finally {
        clearTimeout(timer);
    }
}

async function fetchRssFeed({
    sourceCode,
    feedUrl,
    sourceCategory,
    defaultAuthority,
    etag = null,
    lastModified = null
}) {
    if (!feedUrl) {
        return { notModified: false, alerts: [], etag: null, lastModified: null };
    }

    const headers = {};
    if (etag) headers["If-None-Match"] = etag;
    if (lastModified) headers["If-Modified-Since"] = lastModified;

    const res = await fetchWithTimeout(feedUrl, { headers });

    if (res.status === 304) {
        return {
            notModified: true,
            alerts: [],
            etag: res.headers.get("etag") || etag,
            lastModified: res.headers.get("last-modified") || lastModified
        };
    }

    if (!res.ok) {
        throw new Error(`${sourceCode} feed returned HTTP ${res.status}`);
    }

    const xmlText = await res.text();
    const rawItems = parseRssItems(xmlText);
    const alerts = [];

    for (let i = 0; i < rawItems.length; i++) {
        const block = rawItems[i];
        const title = extractXmlTag(block, ["title"]);
        if (!title) continue;

        const description = extractXmlTag(block, ["description", "summary", "content"]) || title;
        const link = extractXmlTag(block, ["link"]);
        const guid = extractXmlTag(block, ["guid", "id"]) || `${sourceCode}-${i}-${title.slice(0, 60)}`;
        const pubDate = extractXmlTag(block, ["pubDate", "published", "updated"]);
        const area = extractXmlTag(block, ["cap:areaDesc", "areaDesc", "gdacs:country", "category"]) || "India";
        const severity = extractXmlTag(block, ["cap:severity", "gdacs:alertlevel", "severity"]) || "Moderate";
        const eventType = extractXmlTag(block, ["cap:event", "gdacs:eventtype", "category"]) || title;
        const authority = extractXmlTag(block, ["cap:senderName", "author", "dc:creator"]) || defaultAuthority;
        const expires = extractXmlTag(block, ["cap:expires", "expires"]);

        const latRaw = extractXmlTag(block, ["geo:lat", "lat", "iceds:lat"]);
        const lonRaw = extractXmlTag(block, ["geo:long", "geo:lon", "lon", "iceds:lon"]);

        alerts.push({
            sourceCode,
            externalAlertId: guid,
            title,
            description,
            alertType: eventType,
            disasterCategory: eventType,
            severity,
            locationName: area,
            affectedArea: area,
            latitude: latRaw ? Number(latRaw) : null,
            longitude: lonRaw ? Number(lonRaw) : null,
            issuingAuthority: authority,
            sourceUrl: link || feedUrl,
            sourceCategory,
            status: "Active",
            issuedAt: pubDate || new Date().toISOString(),
            expiresAt: expires || null
        });
    }

    return {
        notModified: false,
        alerts,
        etag: res.headers.get("etag") || etag,
        lastModified: res.headers.get("last-modified") || lastModified
    };
}

async function fetchUsgsEarthquakes(feedUrl) {
    const url = feedUrl || "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_hour.geojson";
    const res = await fetchWithTimeout(url);
    if (!res.ok) {
        throw new Error(`USGS_EQ feed returned HTTP ${res.status}`);
    }

    const geojson = await res.json();
    const features = Array.isArray(geojson.features) ? geojson.features : [];
    const alerts = [];

    for (const feat of features) {
        const props = feat.properties || {};
        const coords = feat.geometry && Array.isArray(feat.geometry.coordinates)
            ? feat.geometry.coordinates
            : [];
        const mag = typeof props.mag === "number" ? props.mag.toFixed(1) : "Unknown";
        const place = props.place || "Unknown Seismic Zone";
        const title = props.title || `M ${mag} Earthquake - ${place}`;

        let severity = "Minor";
        if (typeof props.mag === "number") {
            if (props.mag >= 7.0) severity = "Extreme";
            else if (props.mag >= 5.5) severity = "Severe";
            else if (props.mag >= 4.0) severity = "Moderate";
        }

        alerts.push({
            sourceCode: "USGS_EQ",
            externalAlertId: feat.id || props.code || title,
            title,
            description: `Earthquake magnitude ${mag} reported at ${place}. Alert type: ${props.alert || "green"}.`,
            alertType: "Earthquake",
            disasterCategory: "Earthquake",
            severity,
            locationName: place,
            affectedArea: place,
            latitude: coords[1] ?? null,
            longitude: coords[0] ?? null,
            issuingAuthority: "USGS Earthquake Hazards Program",
            sourceUrl: props.url || url,
            sourceCategory: "VERIFIED_INTL",
            status: "Active",
            issuedAt: props.time ? new Date(props.time).toISOString() : new Date().toISOString(),
            expiresAt: null
        });
    }

    return { notModified: false, alerts, etag: null, lastModified: null };
}

async function fetchFirmsHotspots(feedUrl) {
    const mapKey = process.env.NASA_FIRMS_MAP_KEY;
    if (!mapKey) {
        return { notModified: false, alerts: [], skipped: true, reason: "NASA_FIRMS_MAP_KEY not configured" };
    }

    // Default bounding box covers India/South Asia: west,south,east,north
    const bbox = process.env.FIRMS_BBOX || "68,6,98,37";
    const source = process.env.FIRMS_SOURCE || "VIIRS_SNPP_NRT";
    const dayRange = process.env.FIRMS_DAY_RANGE || "1";
    const base = feedUrl || "https://firms.modaps.eosdis.nasa.gov/api/area/csv";
    const url = `${base}/${encodeURIComponent(mapKey)}/${encodeURIComponent(source)}/${encodeURIComponent(bbox)}/${encodeURIComponent(dayRange)}`;

    const res = await fetchWithTimeout(url, {}, 15000);
    if (!res.ok) {
        throw new Error(`NASA_FIRMS returned HTTP ${res.status}`);
    }

    const csvText = await res.text();
    const lines = csvText.split(/\r?\n/).filter((l) => l.trim().length > 0);
    if (lines.length <= 1) {
        return { notModified: false, alerts: [] };
    }

    const headers = lines[0].split(",").map((h) => h.trim().toLowerCase());
    const latIdx = headers.indexOf("latitude");
    const lonIdx = headers.indexOf("longitude");
    const confIdx = headers.indexOf("confidence");
    const dateIdx = headers.indexOf("acq_date");
    const timeIdx = headers.indexOf("acq_time");

    const maxRows = Number(process.env.FIRMS_MAX_ROWS || 100);
    const alerts = [];

    for (let i = 1; i < lines.length && alerts.length < maxRows; i++) {
        const cols = lines[i].split(",").map((c) => c.trim());
        const lat = latIdx >= 0 ? Number(cols[latIdx]) : null;
        const lon = lonIdx >= 0 ? Number(cols[lonIdx]) : null;
        if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;

        const conf = confIdx >= 0 ? cols[confIdx] : "";
        const acqDate = dateIdx >= 0 ? cols[dateIdx] : "";
        const acqTime = timeIdx >= 0 ? cols[timeIdx].padStart(4, "0") : "0000";
        const isoTime = acqDate
            ? `${acqDate}T${acqTime.slice(0, 2)}:${acqTime.slice(2, 4)}:00Z`
            : new Date().toISOString();

        const externalId = `FIRMS-${lat.toFixed(4)}-${lon.toFixed(4)}-${acqDate}-${acqTime}`;
        const locLabel = `Thermal Hotspot (${lat.toFixed(3)}, ${lon.toFixed(3)})`;

        alerts.push({
            sourceCode: "NASA_FIRMS",
            externalAlertId: externalId,
            title: `Satellite Thermal Hotspot (${source})`,
            description: `Preliminary satellite fire detection at ${lat.toFixed(4)}, ${lon.toFixed(4)} (confidence: ${conf || "N/A"}). Not a confirmed official fire warning.`,
            alertType: "Forest Fire",
            disasterCategory: "Forest Fire",
            severity: conf.toLowerCase() === "high" ? "Moderate" : "Minor",
            locationName: locLabel,
            affectedArea: locLabel,
            latitude: lat,
            longitude: lon,
            issuingAuthority: "NASA EOSDIS FIRMS (Satellite Hotspot)",
            sourceUrl: "https://firms.modaps.eosdis.nasa.gov/map/",
            sourceCategory: "PRELIMINARY_SENSOR",
            status: "Active",
            issuedAt: isoTime,
            expiresAt: null
        });
    }

    return { notModified: false, alerts };
}

module.exports = {
    fetchRssFeed,
    fetchUsgsEarthquakes,
    fetchFirmsHotspots
};
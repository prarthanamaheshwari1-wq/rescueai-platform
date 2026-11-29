console.log("Disaster Intelligence Loaded");

let isRefreshing = false;

// Automatically matches whatever hostname the user uses (localhost or 127.0.0.1)
const API_BASE = `${window.location.protocol}//${window.location.hostname}:5000/api`;

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}

function formatSourceBadge(event) {
    const classification = String(
        event.Source_Classification ||
        event.source_classification ||
        event.sourceType ||
        ""
    ).trim().toUpperCase();

    const sourceName = String(
        event.Source_Name ||
        event.source_name ||
        event.Source ||
        event.source ||
        ""
    ).trim();

    const map = {
        OFFICIAL_GOV: "Official Gov Alert",
        VERIFIED_INTL: "Verified Intl Feed",
        PRELIMINARY_SENSOR: "Preliminary Sensor",
        WEATHER_THRESHOLD: "Weather Threshold",
        AI_PREDICTION: "AI Prediction"
    };

    const tag = map[classification] || classification || "Disaster Alert";
    return sourceName ? `${tag} (${sourceName})` : tag;
}

// ==========================================
// AUTHENTICATED FETCH
// ==========================================

// ==========================================
// AUTHENTICATED FETCH
// ==========================================

async function authenticatedFetch(
    url,
    options = {}
) {

    if (window.RescueAIAuthReady) {
        await window.RescueAIAuthReady;
    }

    let token = window.RescueAIAccessToken;

    if (!token && typeof window.ensureAuthenticated === "function") {
        try {
            token = await window.ensureAuthenticated();
        } catch (err) {
            console.error("Auth helper check failed:", err);
        }
    }

    if (!token) {

        console.error(
            "Access token not available."
        );

        window.location.replace(
            "authority-login.html"
        );

        throw new Error(
            "Authentication required."
        );

    }


    const headers = {

        ...(options.headers || {}),

        "Authorization":
            `Bearer ${token}`

    };


    const response = await fetch(
        url,
        {
            ...options,
            headers,
            credentials: "include"
        }
    );

    if (response.status === 401) {
        console.error("Unauthorized request. Redirecting to login.");
        window.location.replace("authority-login.html");
        throw new Error("Unauthorized");
    }

    return response;

}


// ==========================================
// LOAD EVENTS
// ==========================================

async function loadEvents() {

    const refreshButton =
        document.querySelector(".refresh-btn");


    if (refreshButton) {

        isRefreshing = true;

        refreshButton.textContent =
            "⏳ Refreshing...";

        refreshButton.disabled = true;

    }


    try {

        // ==============================
        // LOAD DISASTER EVENTS
        // ==============================

        const response =
            await authenticatedFetch(
                `${API_BASE}/disasters`,
                {
                    cache: "no-store"
                }
            );


        if (!response.ok) {

            throw new Error(
                `Server Error: ${response.status}`
            );

        }


        const events =
            await response.json();


        // ==============================
        // EVENT STATISTICS
        // ==============================

        const totalEvents =
            events.length;


        const activeEvents =
            events.filter(
                event =>
                    String(
                        event.Status || ""
                    )
                        .trim()
                        .toLowerCase() ===
                    "active"
            ).length;


        const floodEvents =
            events.filter(
                event =>
                    String(
                        event.Disaster_Type || ""
                    )
                        .trim()
                        .toLowerCase() ===
                    "flood"
            ).length;


        const stormEvents =
            events.filter(
                event =>
                    String(
                        event.Disaster_Type || ""
                    )
                        .trim()
                        .toLowerCase() ===
                    "storm"
            ).length;


        // ==============================
        // RISK SUMMARY
        // ==============================

        const riskResponse =
            await authenticatedFetch(
                `${API_BASE}/reports/risk-summary`,
                {
                    cache: "no-store"
                }
            );


        if (!riskResponse.ok) {

            throw new Error(
                `Risk Summary Error: ${riskResponse.status}`
            );

        }


        const riskData =
            await riskResponse.json();


        const highRisk =
            riskData.HighRisk || 0;


        const mediumRisk =
            riskData.MediumRisk || 0;


        const lowRisk =
            riskData.LowRisk || 0;


        document.getElementById(
            "highRisk"
        ).textContent =
            highRisk;


        document.getElementById(
            "mediumRisk"
        ).textContent =
            mediumRisk;


        document.getElementById(
            "lowRisk"
        ).textContent =
            lowRisk;


        document.getElementById(
            "totalEvents"
        ).textContent =
            totalEvents;


        document.getElementById(
            "activeEvents"
        ).textContent =
            activeEvents;


        document.getElementById(
            "floodEvents"
        ).textContent =
            floodEvents;


        document.getElementById(
            "stormEvents"
        ).textContent =
            stormEvents;


        // ==============================
        // DISASTER EVENT CARDS
        // ==============================

        const container =
            document.getElementById(
                "eventsContainer"
            );


        container.innerHTML = events.map(event => {
            const type = String(
                event.Disaster_Type ||
                event.disaster_type ||
                "general"
            )
                .toLowerCase()
                .replace(/[^a-z0-9_-]/g, "");

            const name = escapeHTML(
                event.Disaster_Name ||
                event.Disaster_Title ||
                event.disaster_name ||
                "Unnamed Disaster"
            );
            const disasterType = escapeHTML(
                event.Disaster_Type ||
                event.disaster_type ||
                "N/A"
            );
            const severity = escapeHTML(
                event.Severity ||
                event.severity ||
                "N/A"
            );
            const region = escapeHTML(
                event.Region ||
                event.Location_Name ||
                event.location_name ||
                "N/A"
            );
            const sourceBadge = escapeHTML(formatSourceBadge(event));
            const description = escapeHTML(
                event.Description ||
                event.description ||
                "No description available."
            );
            const status = String(event.Status || event.status || "Unknown");
            const safeStatus = escapeHTML(status);
            const statusClass = status.toLowerCase()
                .replace(/[^a-z0-9_-]/g, "");

            const rawDate =
                event.Start_Date ||
                event.start_date ||
                event.Issued_At ||
                event.issued_at;
            const startDate = rawDate
                ? escapeHTML(new Date(rawDate).toLocaleString())
                : "N/A";

            return `
                <div class="event-card ${type}">
                    <div class="event-card-top">
                        <h3>${name}</h3>
                        <span class="source-tag">${sourceBadge}</span>
                    </div>

                    <p>
                        <strong>Type:</strong>
                        ${disasterType}
                    </p>

                    <p>
                        <strong>Severity:</strong>
                        ${severity}
                    </p>

                    <p>
                        <strong>Region / Location:</strong>
                        ${region}
                    </p>

                    <p>
                        <strong>Description:</strong>
                        ${description}
                    </p>

                    <p>
                        <strong>Status:</strong>
                        <span class="event-status ${statusClass}">
                            ${status.toLowerCase() === "active" ? "Active" : safeStatus}
                        </span>
                    </p>

                    <p>
                        <strong>Start Date:</strong>
                        ${startDate}
                    </p>
                </div>
            `;
        }).join("");


        console.log(
            "Disaster Events Loaded:",
            events.length
        );


        // ==============================
        // REFRESH BUTTON SUCCESS
        // ==============================

        if (refreshButton) {

            refreshButton.textContent =
                "✅ Updated";


            setTimeout(() => {

                refreshButton.textContent =
                    "🔄 Refresh Intelligence";

                refreshButton.disabled =
                    false;

                isRefreshing =
                    false;

            }, 1500);

        }


    } catch (error) {

        console.error(
            "Disaster Intelligence Error:",
            error
        );


        if (refreshButton) {

            refreshButton.textContent =
                "❌ Refresh Failed";


            setTimeout(() => {

                refreshButton.textContent =
                    "🔄 Refresh Intelligence";

                refreshButton.disabled =
                    false;

                isRefreshing =
                    false;

            }, 1500);

        }

    }

}


// ==========================================
// INITIAL LOAD
// ==========================================

document.addEventListener(
    "DOMContentLoaded",
    async () => {

        try {

            await window.RescueAIAuthReady;

            await loadEvents();

        } catch (error) {

            console.error(
                "Authentication initialization failed:",
                error
            );

        }

    }
);
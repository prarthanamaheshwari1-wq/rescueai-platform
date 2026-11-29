console.log("Authority Dashboard Loaded");

function escapeHTML(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function showDashboardMessage(elementId, message) {
    const element = document.getElementById(elementId);

    if (!element) {
        return;
    }

    element.textContent = message;
    element.hidden = !message;
}

// Automatically matches whatever hostname the user uses (localhost or 127.0.0.1)
const API_BASE = `${window.location.protocol}//${window.location.hostname}:5000/api`;


// ==========================================
// AUTHENTICATED FETCH
// ==========================================

// ==========================================
// AUTHENTICATED FETCH
// ==========================================



async function triggerSystemAlertNotification(alertItem) {
    if (!("Notification" in window) || Notification.permission !== "granted") {
        return;
    }

    const alertId = String(alertItem.Alert_id || "");
    if (!alertId) return;

    const seenKey = "rescueai_notified_alerts";
    const seenIds = JSON.parse(localStorage.getItem(seenKey) || "[]");

    if (seenIds.includes(alertId)) {
        return; // Already notified once
    }

    const title = `🚨 ${alertItem.Title || "RescueAI Alert"} (${alertItem.Severity || "High"})`;
    const options = {
        body: `${alertItem.Description || "New disaster alert issued."}\nLocation: ${alertItem.Location_Name || "N/A"}`,
        tag: `alert-${alertId}`,
        renotify: true,
        requireInteraction: true
    };

    try {
        const reg = await navigator.serviceWorker.getRegistration();
        if (reg && reg.showNotification) {
            await reg.showNotification(title, options);
        } else {
            new Notification(title, options);
        }

        seenIds.push(alertId);
        localStorage.setItem(seenKey, JSON.stringify(seenIds.slice(-100)));
    } catch (err) {
        console.warn("System notification failed:", err);
    }
}

async function authenticatedFetch(
    url,
    options = {}
) {

    // Ensure auth-guard refresh finishes before checking token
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
// LOAD REPORTS
// ==========================================

async function loadReports() {

    console.log("Starting loadReports...");

    try {

        const response = await authenticatedFetch(
            `${API_BASE}/reports`,
            {
                cache: "no-store"
            }
        );

        console.log(
            "loadReports HTTP Status:",
            response.status
        );

        if (!response.ok) {
            throw new Error(
                `Server Error Code: ${response.status}`
            );
        }

        const rawReportsData = await response.json();
        const reports = Array.isArray(rawReportsData)
            ? rawReportsData
            : Array.isArray(rawReportsData?.reports)
                ? rawReportsData.reports
                : Array.isArray(rawReportsData?.data)
                    ? rawReportsData.data
                    : [];
        showDashboardMessage("reportsLoadMessage", "");

        // ==========================================
        // UPDATE REPORT COUNTS
        // ==========================================

        document.getElementById("totalReports").textContent =
            reports.length;

        document.getElementById("submittedReports").textContent =
            reports.filter(
                r => r.Status === "Submitted"
            ).length;

        document.getElementById("verifiedReports").textContent =
            reports.filter(
                r => r.Status === "Verified"
            ).length;

        document.getElementById("resolvedReports").textContent =
            reports.filter(
                r => r.Status === "Resolved"
            ).length;

        document.getElementById("rejectedReports").textContent =
            reports.filter(
                r => r.Status === "Rejected"
            ).length;


        // ==========================================
        // REPORT TABLE
        // ==========================================

        const tableBody =
            document.getElementById(
                "reportsTableBody"
            );

        if (!tableBody) {

            console.error(
                "reportsTableBody NOT FOUND"
            );

            return;
        }

        tableBody.innerHTML = "";


        reports.forEach(report => {

            const reportId = Number(report.Report_id);

            if (!Number.isSafeInteger(reportId) || reportId <= 0) {
                console.warn("Skipping report with invalid ID:", report.Report_id);
                return;
            }

            const status =
                String(
                    report.Status || "Submitted"
                ).trim();

            const statusClass =
                status.toLowerCase();


            tableBody.innerHTML += `
                <tr>

                    <td>
                        ${reportId}
                    </td>

                    <td>
                        ${escapeHTML(report.Category || "N/A")}
                    </td>

                    <td>
                        ${escapeHTML(report.Severity || "N/A")}
                    </td>

                    <td>
                        ${escapeHTML(report.Location_Name || "N/A")}
                    </td>

                    <td>
                        <span class="status ${escapeHTML(statusClass)}">
                            ${escapeHTML(status)}
                        </span>
                    </td>

                    <td>

                        <select
                            id="status-${reportId}"
                            ${status === "Resolved" ||
                    status === "Rejected"
                    ? "disabled"
                    : ""}
                        >

                            ${status === "Submitted"
                    ? `
                                        <option
                                            value="Submitted"
                                            selected
                                        >
                                            Submitted
                                        </option>

                                        <option value="Verified">
                                            Verified
                                        </option>

                                        <option value="Rejected">
                                            Rejected
                                        </option>
                                    `
                    : ""
                }

                            ${status === "Verified"
                    ? `
                                        <option
                                            value="Verified"
                                            selected
                                        >
                                            Verified
                                        </option>

                                        <option value="Resolved">
                                            Resolved
                                        </option>
                                    `
                    : ""
                }

                            ${status === "Resolved"
                    ? `
                                        <option
                                            value="Resolved"
                                            selected
                                        >
                                            Resolved
                                        </option>
                                    `
                    : ""
                }

                            ${status === "Rejected"
                    ? `
                                        <option
                                            value="Rejected"
                                            selected
                                        >
                                            Rejected
                                        </option>
                                    `
                    : ""
                }

                        </select>

                    </td>


                    <td>

                        ${status === "Resolved" ||
                    status === "Rejected"

                    ? `
                                    <button disabled>
                                        Closed
                                    </button>
                                `

                    : `
                                    <button
                                        onclick="updateStatus(${reportId})"
                                    >
                                        Update
                                    </button>
                                `
                }

                    </td>


                    <td>

                        ${status === "Resolved" ||
                    status === "Rejected"

                    ? `
                                    <button disabled>
                                        Closed
                                    </button>
                                `

                    : `
                                    <button
                                        onclick="assignResource(${reportId})"
                                    >
                                        🚒 Resource
                                    </button>
                                `
                }

                    </td>


                    <td>

                        ${status === "Resolved" ||
                    status === "Rejected"

                    ? `
                                    <button disabled>
                                        Closed
                                    </button>
                                `

                    : `
                                    <button
                                        onclick="assignVolunteer(${reportId})"
                                    >
                                        👨‍🚒 Volunteer
                                    </button>
                                `
                }

                    </td>


                    <td>

                        <button
                            onclick="viewReport(${reportId})"
                        >
                            View
                        </button>

                    </td>

                </tr>
            `;
        });


        console.log(
            "Table render complete!"
        );


        await loadAlerts();


    } catch (error) {

        console.error(
            "Error in loadReports:",
            error
        );

        showDashboardMessage(
            "reportsLoadMessage",
            "Reports could not be loaded. Please refresh the dashboard or try again later."
        );

    }

}


// ==========================================
// LOAD ALERTS
// ==========================================

// ==========================================
// LOAD ALERTS (SYSTEM POP-UPS ONLY)
// ==========================================

async function loadAlerts() {
    console.log("Checking Alerts for System Notifications...");

    try {
        const response = await authenticatedFetch(
            `${API_BASE}/alerts`,
            {
                cache: "no-store"
            }
        );

        console.log("Alerts API Status:", response.status);

        if (!response.ok) {
            throw new Error(`Alerts API Error: ${response.status}`);
        }

        const rawAlertsData = await response.json();

        const alerts = Array.isArray(rawAlertsData)
            ? rawAlertsData
            : Array.isArray(rawAlertsData?.alerts)
                ? rawAlertsData.alerts
                : Array.isArray(rawAlertsData?.data)
                    ? rawAlertsData.data
                    : Array.isArray(rawAlertsData?.rows)
                        ? rawAlertsData.rows
                        : [];

        console.log("Alerts Received:", alerts.length);

        if (!alerts || alerts.length === 0) {
            return;
        }

        alerts.forEach((alert, index) => {
            const alertId = Number(alert.Alert_id);

            if (!Number.isSafeInteger(alertId) || alertId <= 0) {
                return;
            }

            if (index < 3) {
                triggerSystemAlertNotification(alert);
            } else {
                const seenKey = "rescueai_notified_alerts";
                const seenIds = JSON.parse(localStorage.getItem(seenKey) || "[]");
                if (!seenIds.includes(String(alertId))) {
                    seenIds.push(String(alertId));
                    localStorage.setItem(seenKey, JSON.stringify(seenIds.slice(-300)));
                }
            }
        });

    } catch (error) {
        console.error("Load Alerts Error:", error);
    }
}

// ==========================================
// UPDATE REPORT STATUS
// ==========================================

async function updateStatus(reportId) {

    const statusElement =
        document.getElementById(
            `status-${reportId}`
        );


    if (!statusElement) {

        alert(
            "Status selector not found."
        );

        return;
    }


    const newStatus =
        statusElement.value;


    try {

        const response =
            await authenticatedFetch(
                `${API_BASE}/reports/${reportId}/status`,
                {
                    method: "PUT",

                    headers: {
                        "Content-Type":
                            "application/json"
                    },

                    body: JSON.stringify({
                        status: newStatus
                    })
                }
            );


        const data =
            await response.json();


        if (!response.ok) {

            console.error(
                "Status Update Failed:",
                data
            );


            alert(
                data.message ||
                "Failed to update report status."
            );

            return;
        }


        alert(
            data.message ||
            "Report status updated successfully."
        );


        await loadReports();


    } catch (error) {

        console.error(
            "Status Update Error:",
            error
        );


        alert(
            "Unable to update report status. Please check the backend."
        );

    }

}


// ==========================================
// VIEW REPORT
// ==========================================

function viewReport(reportId) {

    window.location.href =
        `report-details.html?id=${reportId}`;

}


// ==========================================
// ASSIGN RESOURCE
// ==========================================

async function assignResource(reportId) {

    try {


        // ==========================================
        // GET AI RESOURCE RECOMMENDATIONS
        // ==========================================

        try {
            const recommendationResponse =
                await authenticatedFetch(
                    `${API_BASE}/resources/recommendations/${reportId}`,
                    {
                        cache: "no-store"
                    }
                );

            if (!recommendationResponse.ok) {
                throw new Error(
                    `Recommendation API Error: ${recommendationResponse.status}`
                );
            }

            const recommendationData =
                await recommendationResponse.json();

            const recommendations =
                recommendationData.recommendations || [];

            const recommendedTypes =
                recommendations
                    .map(item => item.resourceType)
                    .filter(Boolean)
                    .join(", ");

            if (recommendedTypes) {
                alert(
                    "AI Resource Recommendation:\n\n" +
                    recommendedTypes +
                    "\n\nYou can now choose a resource from the available list."
                );
            } else {
                alert(
                    "AI recommendations are currently unavailable for this incident.\n\n" +
                    "You can still manually select an available resource."
                );
            }

        } catch (recommendationError) {
            console.warn(
                "AI Resource Recommendations Unavailable:",
                recommendationError
            );

            alert(
                "AI recommendations could not be loaded.\n\n" +
                "You can still manually select an available resource."
            );
        }



        // ==========================================
        // GET AVAILABLE RESOURCES
        // ==========================================

        const resourcesResponse =
            await authenticatedFetch(
                `${API_BASE}/resources`,
                {
                    cache: "no-store"
                }
            );


        if (!resourcesResponse.ok) {

            throw new Error(
                `Resources API Error: ${resourcesResponse.status}`
            );

        }


        const resources =
            await resourcesResponse.json();


        const availableResources =
            resources.filter(
                resource =>

                    Number(
                        resource.Quantity || 0
                    ) > 0 &&

                    String(
                        resource.Status || ""
                    )
                        .trim()
                        .toLowerCase() ===
                    "available"
            );


        if (
            availableResources.length === 0
        ) {

            alert(
                "No resources are currently available."
            );

            return;

        }


        // ==========================================
        // RESOURCE LIST
        // ==========================================

        const resourceList =
            availableResources
                .map(
                    resource =>
                        `${resource.Resource_id} = ${resource.Resource_Name || "Resource"} (${resource.Resource_Type || "N/A"}, Qty: ${resource.Quantity})`
                )
                .join("\n");


        const resourceId =
            prompt(
                "Enter Resource ID:\n\n" +
                resourceList
            );


        if (!resourceId) {
            return;
        }


        const selectedResourceId = Number(resourceId.trim());

        if (!Number.isSafeInteger(selectedResourceId) || selectedResourceId <= 0) {
            alert("Please enter a valid positive Resource ID.");
            return;
        }


        if (
            isNaN(selectedResourceId)
        ) {

            alert(
                "Please enter a valid Resource ID."
            );

            return;
        }


        // ==========================================
        // FIND SELECTED RESOURCE
        // ==========================================

        const selectedResource =
            availableResources.find(
                resource =>
                    Number(
                        resource.Resource_id
                    ) ===
                    selectedResourceId
            );


        if (!selectedResource) {
            const resourceExists = resources.find(
                resource =>
                    Number(resource.Resource_id) === selectedResourceId
            );

            if (!resourceExists) {
                alert("Resource ID not found. Please check the ID and try again.");
            } else if (Number(resourceExists.Quantity || 0) <= 0) {
                alert("This resource has zero available units and cannot be assigned.");
            } else if (
                String(resourceExists.Status || "").trim().toLowerCase() !== "available"
            ) {
                alert("This resource is currently deployed and cannot be assigned.");
            } else {
                alert("Resource selection failed. Refresh the page and try again.");
            }

            return;
        }


        // ==========================================
        // ASSIGN RESOURCE
        // ==========================================

        const response =
            await authenticatedFetch(
                `${API_BASE}/reports/${reportId}/assign-resource`,
                {
                    method: "POST",

                    headers: {
                        "Content-Type":
                            "application/json"
                    },

                    body: JSON.stringify({
                        reportId:
                            reportId,

                        resourceId:
                            selectedResourceId
                    })
                }
            );


        const data =
            await response.json();


        if (!response.ok) {

            alert(
                data.message ||
                "Resource assignment failed."
            );

            return;
        }


        alert(
            data.message ||
            "Resource assigned successfully."
        );


        await loadReports();


    } catch (error) {

        console.error(
            "Assign Resource Error:",
            error
        );


        alert(
            "Unable to assign resource. Please check the backend."
        );

    }

}


// ==========================================
// ASSIGN VOLUNTEER
// ==========================================

async function assignVolunteer(reportId) {

    try {

        // ==========================================
        // GET VOLUNTEERS
        // ==========================================

        const volunteersResponse =
            await authenticatedFetch(
                `${API_BASE}/volunteers`,
                {
                    cache: "no-store"
                }
            );


        if (!volunteersResponse.ok) {

            throw new Error(
                `Volunteers API Error: ${volunteersResponse.status}`
            );

        }


        const volunteers =
            await volunteersResponse.json();


        if (
            !volunteers ||
            volunteers.length === 0
        ) {

            alert(
                "No volunteers are currently registered."
            );

            return;
        }


        // ==========================================
        // VOLUNTEER LIST
        // ==========================================

        const volunteerList =
            volunteers
                .map(
                    volunteer => {

                        const availability =
                            String(
                                volunteer.Availability ||
                                "Unknown"
                            )
                                .trim()
                                .toLowerCase();


                        const status =
                            availability ===
                                "available"

                                ? "Available"

                                : "Busy";


                        return (
                            `${volunteer.Volunteer_id} = ` +
                            `${volunteer.Full_Name || volunteer.fullName || "Volunteer"} ` +
                            `(${volunteer.Skills || "No skill listed"}) - ` +
                            `${status}`
                        );

                    }
                )
                .join("\n");


        const volunteerId =
            prompt(
                "Enter Volunteer ID:\n\n" +
                volunteerList +
                "\n\nAvailable volunteers can be assigned."
            );


        if (!volunteerId) {
            return;
        }


        const selectedVolunteerId = Number(volunteerId.trim());

        if (
            !Number.isSafeInteger(selectedVolunteerId) ||
            selectedVolunteerId <= 0
        ) {

            alert(
                "Please enter a valid Volunteer ID."
            );

            return;
        }


        // ==========================================
        // FIND SELECTED VOLUNTEER
        // ==========================================

        const selectedVolunteer =
            volunteers.find(
                volunteer =>
                    Number(
                        volunteer.Volunteer_id
                    ) ===
                    selectedVolunteerId
            );


        if (!selectedVolunteer) {

            alert(
                "Invalid Volunteer ID. Please select an ID from the list."
            );

            return;
        }


        // ==========================================
        // CHECK AVAILABILITY
        // ==========================================

        const availability =
            String(
                selectedVolunteer.Availability ||
                ""
            )
                .trim()
                .toLowerCase();


        if (
            availability !== "available"
        ) {

            alert(
                "This volunteer is currently busy and cannot be assigned."
            );

            return;
        }


        // ==========================================
        // ASSIGN VOLUNTEER
        // ==========================================

        const response =
            await authenticatedFetch(
                `${API_BASE}/reports/${reportId}/assign-volunteer`,
                {
                    method: "POST",

                    headers: {
                        "Content-Type":
                            "application/json"
                    },

                    body: JSON.stringify({
                        volunteerId:
                            selectedVolunteerId
                    })
                }
            );


        const data =
            await response.json();


        if (!response.ok) {

            alert(
                data.message ||
                "Volunteer assignment failed."
            );

            return;
        }


        alert(
            data.message ||
            "Volunteer assigned successfully."
        );


        await loadReports();


    } catch (error) {

        console.error(
            "Assign Volunteer Error:",
            error
        );


        alert(
            "Unable to assign volunteer. Please check the backend."
        );

    }

}


// ==========================================
// RESOLVE ALERT
// ==========================================

async function resolveAlert(alertId) {

    try {

        const response =
            await authenticatedFetch(
                `${API_BASE}/alerts/${alertId}/resolve`,
                {
                    method: "PUT"
                }
            );


        const data =
            await response.json();


        if (!response.ok) {

            alert(
                data.message ||
                "Unable to resolve alert."
            );

            return;
        }


        alert(
            data.message ||
            "Alert resolved successfully."
        );


        await loadAlerts();


    } catch (error) {

        console.error(
            "Resolve Alert Error:",
            error
        );


        alert(
            "Unable to resolve alert. Please check the backend."
        );

    }

}


// ==========================================
// PAGE LOAD
// ==========================================

async function initDashboardPush() {
    if (!("Notification" in window)) return;

    const runSubscribe = async () => {
        const token = window.RescueAIAccessToken;
        if (token && typeof window.registerAndSubscribePush === "function") {
            try {
                await window.registerAndSubscribePush(token);
                console.log("Push & Service Worker registered!");
            } catch (err) {
                console.warn("Push registration skipped:", err.message);
            }
        }
    };

    if (Notification.permission === "granted") {
        await runSubscribe();
    } else if (Notification.permission === "default") {
        // Browser requires user gesture in many cases; trigger on first click
        const unlockOnGesture = async () => {
            document.removeEventListener("click", unlockOnGesture);
            await runSubscribe();
            await loadAlerts();
        };
        document.addEventListener("click", unlockOnGesture, { once: true });
    }
}

document.addEventListener(
    "DOMContentLoaded",
    async () => {

        try {

            if (window.RescueAIAuthReady) {
                await window.RescueAIAuthReady;
            }

            await initDashboardPush();
            await loadReports();

            setInterval(() => {
                loadAlerts();
            }, 30000);

        } catch (error) {

            console.error(
                "Authentication initialization failed:",
                error
            );

        }

    }
);
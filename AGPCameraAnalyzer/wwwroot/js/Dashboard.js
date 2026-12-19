
async function updateCamera(cameraId) {
   
    const statusElement = document.getElementById(
        `camera-status-${cameraId}`
    );

    const countElement = document.getElementById(
        `person-count-${cameraId}`
    );

    const streamElement = document.getElementById(
        `camera-stream-${cameraId}`
    );

    const offlineElement = document.getElementById(
        `camera-offline-${cameraId}`
    );

    try {
        // CAMERA STATUS
        const statusResponse = await fetch(
            `${cameraApiBaseUrl}/cameras/${cameraId}/status`
        );

        if (statusResponse.ok) {

            const statusData = await statusResponse.json();

            const isOnline = statusData.IsRunning ?? false;

            statusElement.innerHTML = isOnline
                ? '<i class="bi bi-circle-fill"></i> ONLINE'
                : '<i class="bi bi-circle-fill"></i> OFFLINE';

            statusElement.className = isOnline
                ? 'camera-status text-success'
                : 'camera-status text-danger';

            streamElement.style.display = isOnline
                ? "block"
                : "none";

            offlineElement.style.display = isOnline
                ? "none"
                : "flex";
        }

        // PERSON COUNT
        const analyticsResponse = await fetch(
            `${cameraApiBaseUrl}/cameras/${cameraId}/analytics`
        );

        

        if (analyticsResponse.ok) {

            const result = await analyticsResponse.json();

            

            // --------------------------------------
            // TOTAL PERSON COUNT
            // --------------------------------------

            const personCountElement = document.getElementById(
                `person-count-${cameraId}`
            );

            if (personCountElement) {
                personCountElement.textContent = result.PersonCount ?? 0;
            }

            // --------------------------------------
            // ZONE PERSON COUNTS
            // --------------------------------------

            const zoneCountElement = document.getElementById(
                `zone-count-${cameraId}`
            );

            if (zoneCountElement) {

                zoneCountElement.innerHTML = "";

                const zones = result.ZonePersonCounts || [];

                zones.forEach(zone => {

                    const zoneRow = document.createElement("div");

                    zoneRow.className =
                        "d-flex justify-content-between align-items-center mb-1";

                    const zoneName = document.createElement("span");
                    zoneName.className = "text-muted";
                    zoneName.innerHTML =``;

                    zoneName.appendChild(
                        document.createTextNode(zone.ZoneName || zone.ZoneID)
                    );

                    const countBadge = document.createElement("span");
                    countBadge.className = "badge bg-warning text-dark";
                    countBadge.textContent = zone.PersonCount ?? 0;

                    zoneRow.appendChild(zoneName);
                    zoneRow.appendChild(countBadge);

                    zoneCountElement.appendChild(zoneRow);

                });

            }
        }

    }
    catch (error) {

        console.error(`Camera ${cameraId} API Error:`, error);

        statusElement.innerHTML =
            '<i class="bi bi-circle-fill"></i> OFFLINE';

        statusElement.className =
            'camera-status text-danger';

        streamElement.style.display = "none";
        offlineElement.style.display = "flex";
    }
}

// Refresh all cameras
async function updateAllCameras() {

    await Promise.all(
        cameraIds.map(cameraId => updateCamera(cameraId))
    );
}

// Initial call
updateAllCameras();

// Refresh every 0.5 seconds
setInterval(updateAllCameras, 500);




const COUNT_START_KEY = "CameraCountStartTime";

function formatLocalDateTime(date) {
    return date.getFullYear() + "-" +
        String(date.getMonth() + 1).padStart(2, "0") + "-" +
        String(date.getDate()).padStart(2, "0") + "T" +
        String(date.getHours()).padStart(2, "0") + ":" +
        String(date.getMinutes()).padStart(2, "0") + ":" +
        String(date.getSeconds()).padStart(2, "0");
}

function getCountStartTime() {
    let startTime = localStorage.getItem(COUNT_START_KEY);

    if (!startTime) {
        const today = new Date();
        today.setHours(0, 0, 0, 0);

        startTime = formatLocalDateTime(today);
        localStorage.setItem(COUNT_START_KEY, startTime);
    }

    return startTime;
}

function showCountSince(startTime) {
    const element = document.getElementById("countSince");

    if (!element) return;

    element.textContent = new Date(startTime).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hour12: true
    });
}

function setTodayCount() {
    document.getElementById("customCountDate").value = "";
    const today = new Date();
    today.setHours(0, 0, 0, 0);

    localStorage.setItem(
        COUNT_START_KEY,
        formatLocalDateTime(today)
    );

    loadCounts();
}

function resetCount() {
    document.getElementById("customCountDate").value = "";
    const now = new Date();
   
    localStorage.setItem(
        COUNT_START_KEY,
        formatLocalDateTime(now)
    );

    loadCounts();
}

function setCustomCount() {
    const value = document.getElementById("customCountDate").value;

    if (!value) {
        alert("Please select date and time.");
        return;
    }

    const selectedDate = new Date(value);

    if (isNaN(selectedDate.getTime())) {
        alert("Invalid date and time.");
        return;
    }

    if (selectedDate > new Date()) {
        alert("Future date and time is not allowed.");
        return;
    }

    localStorage.setItem(
        COUNT_START_KEY,
        formatLocalDateTime(selectedDate)
    );

    loadCounts();
}

let recentAlerts = [];
let selectedAlertFilter = Number(localStorage.getItem("recentAlertFilter"));

if (![0, 1, 2, 3].includes(selectedAlertFilter)) {
    selectedAlertFilter = 0;
}

async function loadCounts() {
    try {
        const countStartTime = getCountStartTime();

        showCountSince(countStartTime);

        const response = await fetch(
            `/Camera/GetDashbord?countStartTime=${encodeURIComponent(countStartTime)}&AlertFilterPriority=${selectedAlertFilter}`
        );

        if (!response.ok) {
            throw new Error("Dashboard API failed");
        }

        const model = await response.json();

        document.getElementById("totalEntry").textContent =
            Number(model.totalEntry ?? 0).toLocaleString("en-IN");

        document.getElementById("totalExit").textContent =
            Number(model.totalExit ?? 0).toLocaleString("en-IN");

        document.getElementById("totalAlerts").textContent =
            Number(model.totalAlerts ?? 0).toLocaleString("en-IN");

        // Filter by starting date/time
        const startTime = new Date(countStartTime);

        recentAlerts = (model.recentAlerts ?? []).filter(item => {
            const createdOn = new Date(item.createdOn);

            return !isNaN(createdOn.getTime()) &&
                createdOn >= startTime;
        });

        renderRecentAlerts(recentAlerts);


    } catch (error) {
        console.error("Dashboard loading error:", error);
    }
}

function alertFilter(type) {
    
    selectedAlertFilter = [0, 1, 2, 3].includes(Number(type))
        ? Number(type)
        : 0;

    localStorage.setItem("recentAlertFilter", selectedAlertFilter);

    document.querySelectorAll(".alert-filter-btn").forEach(btn => {
        const isActive = Number(btn.dataset.filter) === selectedAlertFilter;

        btn.classList.toggle("active", isActive);
    });

    
    loadCounts();
    
}

function renderRecentAlerts(alerts) {

    const list = document.getElementById("recentAlertsList");
    const count = document.getElementById("recentAlertCount");

    if (!list || !count) return;

    count.textContent = String(alerts.length);
    list.replaceChildren();

    if (alerts.length === 0) {
        const empty = document.createElement("div");
        empty.className = "text-center text-muted py-5 px-3";
        empty.textContent = "No pending alerts in this time range.";
        list.appendChild(empty);
        return;
    }

    alerts.forEach(item => {

        const link = document.createElement("a");
        link.href = `/Camera/Alert?CameraEventID=${encodeURIComponent(item.cameraEventID)}`;
        link.className = "list-group-item list-group-item-action py-1";

        const header = document.createElement("div");
        header.className = "d-flex justify-content-between align-items-start gap-2";

        const camera = document.createElement("div");
        camera.className = "fw-semibold text-truncate";

        const eventLabels = {
            0: "Entry",
            1: "Exit",
            2: "People exceed limit",
            3: "Person stays too long",
            4: "Person Presence during restricted hours"
        };

        camera.textContent =
            `${eventLabels[item.eventType] ?? "Alert"} On ${item.cameraName}`;

        const priority = document.createElement("span");

        const priorityLabels = {
            1: ["High", "bg-danger"],
            2: ["Mid", "bg-warning text-dark"],
            3: ["Low", "bg-secondary"]
        };

        const [priorityText, priorityClass] =
            priorityLabels[item.eventPriority] ?? ["—", "bg-secondary"];

        priority.className = `badge ${priorityClass} flex-shrink-0`;
        priority.textContent = priorityText;

        header.append(camera, priority);

        const created = document.createElement("div");
        created.className = "small text-muted";

        created.textContent = item.createdOn
            ? new Date(item.createdOn).toLocaleString("en-IN", {
                timeZone: "Asia/Kolkata",
                day: "2-digit",
                month: "short",
                hour: "2-digit",
                minute: "2-digit",
                hour12: true
            })
            : "";

        link.append(header, created);
        list.appendChild(link);
    });
}

loadCounts();
setInterval(loadCounts, 5000);

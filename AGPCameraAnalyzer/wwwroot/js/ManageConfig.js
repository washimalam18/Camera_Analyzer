
$(document).ready(function () {

    // ==========================================
    // COMMON SETTINGS
    // ==========================================

    const canvasWidth = 1280;
    const canvasHeight = 720;

    const config = window.cameraConfig || {};

    const form = document.getElementById("cameraConfigForm");

    const lineSwitch = document.getElementById("EnableLineCrossing");
    const zoneSwitch = document.getElementById("EnableRestrictedZone");

    const linePanel = document.getElementById("lineConfigPanel");
    const zonePanel = document.getElementById("restrictedZonePanel");

    // Razor values are passed from ManageConfig.cshtml.
    const savedLineImage = config.lineImage || "";
    const savedZoneImage = config.zoneImage || "";

    const initialLineConfig = config.lineConfig || "";
    const initialZoneConfig = config.zoneConfig || "";

    console.log("ManageConfig.js loaded");
    console.log("Camera ID:", config.cameraID);

    // ==========================================
    // COMMON FUNCTIONS
    // ==========================================

    function getElement(id) {
        const element = document.getElementById(id);

        if (!element) {
            console.error("Element not found:", id);
        }

        return element;
    }

    function loadImageFromSource(source, callback) {

        const image = new Image();

        image.onload = function () {
            callback(image);
        };

        image.onerror = function () {
            alert("Unable to load the image.");
        };

        image.src = source;
    }

    function getCanvasPosition(event, canvas) {

        const rect = canvas.getBoundingClientRect();

        return {
            x: Math.round(
                (event.clientX - rect.left) *
                (canvas.width / rect.width)
            ),
            y: Math.round(
                (event.clientY - rect.top) *
                (canvas.height / rect.height)
            )
        };
    }

    function showPanel(panel, enabled) {

        if (panel) {
            panel.style.display = enabled ? "block" : "none";
        }
    }

    function parseConfig(value) {

        if (!value) {
            return null;
        }

        try {

            return typeof value === "string"
                ? JSON.parse(value)
                : value;

        } catch (error) {

            console.error("Invalid configuration JSON:", error);

            return null;
        }
    }



    // ==========================================
    // ENABLE / DISABLE SWITCHES
    // ==========================================

    function updateFeaturePanels() {

        const lineEnabled = lineSwitch
            ? lineSwitch.checked
            : false;

        const zoneEnabled = zoneSwitch
            ? zoneSwitch.checked
            : false;

        showPanel(linePanel, lineEnabled);
        showPanel(zonePanel, zoneEnabled);
    }

    // Line Crossing switch
    if (lineSwitch) {
        lineSwitch.addEventListener("change", function () {
            updateFeaturePanels();
        });
    }

    // Restricted Zone switch
    if (zoneSwitch) {
        zoneSwitch.addEventListener("change", function () {
            updateFeaturePanels();
        });
    }

    // Set initial panel visibility when page loads
    updateFeaturePanels();





    // ==========================================
    // LINE CROSSING - MULTIPLE FREE-DRAW LINES
    // ==========================================

    const lineCanvas = getElement("lineCanvas");
    const lineImageInput = getElement("cameraImage");
    const lineConfigInput = getElement("LineConfig");

    // Optional legacy display field
    const coordinatesInput = document.getElementById("lineCoordinates");

    const undoLineButton = getElement("undoLine");
    const clearLineButton = getElement("clearLines");

    let lineCtx = null;
    let lineBackground = null;
    let lineDrawing = false;
    let lineImageLoaded = false;

    // Each entry is an independent line: {x1, y1, x2, y2}
    let lines = [];
    let currentLine = null;

    const LINE_COLORS = [
        "#ff3333", "#00ccff", "#00ff66",
        "#ffcc00", "#cc66ff", "#ff8800"
    ];

    if (lineCanvas) {

        lineCanvas.width = canvasWidth;
        lineCanvas.height = canvasHeight;
        lineCtx = lineCanvas.getContext("2d");

        // ==========================================
        // LINE CONFIGURATION HELPERS
        // ==========================================

        function getReverseDirection(direction) {
            return direction === "Side1ToSide2"
                ? "Side2ToSide1"
                : "Side1ToSide2";
        }

        function createConfiguredLine(line, index) {

            const eventType = line.event_type || "Entry";

            const configuredLine = {
                ...line,

                line_id: line.line_id || `L${index + 1}`,

                enabled: line.enabled !== false,

                event_type: eventType,

                entry_direction: line.entry_direction || "Side1ToSide2",

                exit_direction: line.exit_direction || "Side2ToSide1"
            };

            updateSingleLineConfig(configuredLine);

            return configuredLine;
        }

        function updateSingleLineConfig(line) {

            if (line.event_type === "Entry") {

                // Entry direction is configurable
                // Exit is not applicable
                line.exit_direction = getReverseDirection(
                    line.entry_direction
                );

            }
            else if (line.event_type === "Exit") {

                // Exit direction is configurable
                // Entry is not applicable
                line.entry_direction = getReverseDirection(
                    line.exit_direction
                );

            }
            else if (line.event_type === "Both") {

                // Entry and Exit must always be opposite
                line.exit_direction = getReverseDirection(
                    line.entry_direction
                );
            }

            return line;
        }
        function getDirectionText(direction) {
            return direction === "Side1ToSide2" ? "Side 1 → Side 2" : "Side 2 → Side 1";
        }

        // ==========================================
        // DRAW POINT AND LABEL
        // ==========================================

        function drawPoint(x, y, color) {

            lineCtx.beginPath();
            lineCtx.arc(x, y, 7, 0, Math.PI * 2);
            lineCtx.fillStyle = color;
            lineCtx.fill();
        }

        function drawLabel(text, x, y, background, foreground) {

            lineCtx.save();

            lineCtx.font = "bold 15px Arial";

            const width = lineCtx.measureText(text).width + 16;
            const height = 26;

            const safeX = Math.max(
                width / 2 + 2,
                Math.min(canvasWidth - width / 2 - 2, x)
            );

            const safeY = Math.max(
                height / 2 + 2,
                Math.min(canvasHeight - height / 2 - 2, y)
            );

            lineCtx.fillStyle = background;

            lineCtx.fillRect(
                safeX - width / 2,
                safeY - height / 2,
                width,
                height
            );

            lineCtx.fillStyle = foreground;
            lineCtx.textAlign = "center";
            lineCtx.textBaseline = "middle";

            lineCtx.fillText(text, safeX, safeY);

            lineCtx.restore();
        }

        // ==========================================
        // DRAW INDIVIDUAL LINE
        // ==========================================

        function drawSingleLine(line, index, preview) {

            const dx = line.x2 - line.x1;
            const dy = line.y2 - line.y1;

            const length = Math.hypot(dx, dy);

            if (length < 0.001) return;

            const color = LINE_COLORS[index % LINE_COLORS.length];

            const centerX = (line.x1 + line.x2) / 2;
            const centerY = (line.y1 + line.y2) / 2;

            // Positive cross-product side = Region 1.
            // Negative cross-product side = Region 2.
            const nx = -dy / length;
            const ny = dx / length;

            const offset = 85;

            lineCtx.save();

            // Counting line
            lineCtx.beginPath();
            lineCtx.moveTo(line.x1, line.y1);
            lineCtx.lineTo(line.x2, line.y2);

            lineCtx.strokeStyle = color;
            lineCtx.lineWidth = 5;
            lineCtx.lineCap = "round";

            lineCtx.setLineDash(preview ? [10, 6] : []);
            lineCtx.stroke();
            lineCtx.setLineDash([]);

            // Start and end points
            drawPoint(line.x1, line.y1, "#00ff00");
            drawPoint(line.x2, line.y2, "#ffff00");

            // Line ID
            drawLabel(
                line.line_id || `L${index + 1}`,
                centerX,
                centerY - 20,
                "#202020",
                "#ffffff"
            );

            // Region 1: positive side
            drawLabel(
                "SIDE 1",
                centerX + nx * offset,
                centerY + ny * offset,
                "#087d27",
                "#ffffff"
            );

            // Region 2: negative side
            drawLabel(
                "SIDE 2",
                centerX - nx * offset,
                centerY - ny * offset,
                "#c62828",
                "#ffffff"
            );

            lineCtx.restore();
        }

        // ==========================================
        // DRAW COMPLETE CANVAS
        // ==========================================

        function drawLineCanvas() {

            lineCtx.clearRect(0, 0, canvasWidth, canvasHeight);

            lineCtx.fillStyle = "#222";
            lineCtx.fillRect(0, 0, canvasWidth, canvasHeight);

            if (lineBackground) {

                lineCtx.drawImage(
                    lineBackground,
                    0,
                    0,
                    canvasWidth,
                    canvasHeight
                );

            } else {

                lineCtx.save();

                lineCtx.fillStyle = "#fff";
                lineCtx.font = "28px Arial";
                lineCtx.textAlign = "center";

                lineCtx.fillText(
                    "Upload an image to start drawing lines",
                    canvasWidth / 2,
                    canvasHeight / 2
                );

                lineCtx.restore();
            }

            lines.forEach(function (line, index) {
                drawSingleLine(line, index, false);
            });

            if (currentLine) {
                drawSingleLine(currentLine, lines.length, true);
            }

            updateLineConfig();
        }

        // ==========================================
        // SAVE CONFIGURATION JSON
        // ==========================================

        function updateLineConfig() {

            if (!lineConfigInput) return;

            const config = {

                line_count: lines.length,

                positive_direction: "REGION_1",

                lines: lines.map(function (line, index) {

                    updateSingleLineConfig(line);

                    return {

                        line_id: line.line_id || `L${index + 1}`,

                        x1: line.x1,
                        y1: line.y1,
                        x2: line.x2,
                        y2: line.y2,

                        region_1: "POSITIVE",
                        region_2: "NEGATIVE",

                        event_type: line.event_type,

                        entry_direction: line.entry_direction,

                        exit_direction: line.exit_direction,

                        enabled: line.enabled !== false
                    };
                })
            };

            lineConfigInput.value =
                lines.length > 0 ? JSON.stringify(config) : "";

            if (coordinatesInput) {

                coordinatesInput.value = lines.map(function (line, index) {

                    return `${line.line_id || `L${index + 1}`}: ` +
                        `(${line.x1}, ${line.y1}) -> ` +
                        `(${line.x2}, ${line.y2})`;

                }).join("\n");
            }
        }


        // ==========================================
        // ADD NEW LINE
        // ==========================================

        function addConfiguredLine(line) {

            const index = lines.length;

            const newLine = createConfiguredLine(line, index);

            lines.push(newLine);

            renderLineSettings();
            drawLineCanvas();
        }

        // ==========================================
        // RENDER LINE SETTINGS
        // ==========================================

        function renderLineSettings() {

            const container = document.getElementById("lineSettings");

            if (!container) return;

            if (lines.length === 0) {
                container.innerHTML =
                    '<p class="text-muted">No counting lines drawn.</p>';

                updateLineConfig();
                return;
            }

            container.innerHTML = `
                    <div class="card mb-3">
                        <div class="card-header">
                            <strong>Line Configurations</strong>
                        </div>

                        <div class="card-body">

                            ${lines.map(function (line, index) {

                            const eventType = line.event_type || "Entry";

                            const selectedDirection =
                                eventType === "Exit"
                                    ? line.exit_direction
                                    : line.entry_direction;

                            const directionOptions = `
                                    <option value="Side1ToSide2"
                                        ${selectedDirection === "Side1ToSide2" ? "selected" : ""}>
                                        Side 1 → Side 2 ${eventType === "Both" ? "(Entry)" : ""}
                                    </option>

                                    <option value="Side2ToSide1"
                                        ${selectedDirection === "Side2ToSide1" ? "selected" : ""}>
                                        Side 2 → Side 1 ${eventType === "Both" ? "(Entry)" : ""}
                                    </option>
                                `;

                            return `
                                    <div class="row align-items-center mb-3">

                                        <div class="col-md-1">
                                            <strong>${line.line_id}</strong>
                                        </div>

                                        <div class="col-md-2"><div class="form-check form-switch"><input class="form-check-input line-enabled" type="checkbox" id="lineEnabled_${index}" data-index="${index}" ${line.enabled !== false ? "checked" : ""} /><label class="form-check-label" for="lineEnabled_${index}">Enabled</label></div></div>

                                        <div class="col-md-3">
                                            <select class="form-select line-event-type"
                                                    data-index="${index}">

                                                <option value="Entry"
                                                    ${eventType === "Entry" ? "selected" : ""}>
                                                    Entry
                                                </option>

                                                <option value="Exit"
                                                    ${eventType === "Exit" ? "selected" : ""}>
                                                    Exit
                                                </option>

                                                <option value="Both"
                                                    ${eventType === "Both" ? "selected" : ""}>
                                                    Both
                                                </option>

                                            </select>
                                        </div>

                                        <div class="col-md-3">
                                            <select class="form-select line-direction"
                                                    data-index="${index}">

                                                ${directionOptions}

                                            </select>
                                        </div>

                                    </div>
                                `;

                        }).join("")}

                        </div>
                    </div>
                `;

                        updateLineConfig();
                    }

        // ==========================================
        // CHANGE EVENT TYPE / DIRECTION
        // ==========================================

        const lineSettingsContainer =
            document.getElementById("lineSettings");

        if (lineSettingsContainer) {

            lineSettingsContainer.addEventListener("change", function (event) {

                const target = event.target;

                if (
                    !target.classList.contains("line-event-type") &&
                    !target.classList.contains("line-direction") &&
                    !target.classList.contains("line-enabled")
                ) {
                    return;
                }

                const index = Number(target.dataset.index);
                const line = lines[index];

                if (!line) return;

                if (target.classList.contains("line-enabled")) line.enabled = target.checked;

                if (target.classList.contains("line-event-type")) {

                    line.event_type = target.value;

                    updateSingleLineConfig(line);
                }

                if (target.classList.contains("line-direction")) {

                    if (line.event_type === "Exit") {

                        line.exit_direction = target.value;

                    } else {

                        line.entry_direction = target.value;
                    }

                    updateSingleLineConfig(line);
                }

                renderLineSettings();
                drawLineCanvas();
            });
        }

        // ==========================================
        // DRAW NEW LINE WITH MOUSE / TOUCH
        // ==========================================

        lineCanvas.addEventListener("pointerdown", function (event) {

            if (!lineImageLoaded) {
                alert("Please upload or load the camera image first.");
                return;
            }

            event.preventDefault();

            const point = getCanvasPosition(event, lineCanvas);

            currentLine = {

                x1: point.x,
                y1: point.y,

                x2: point.x,
                y2: point.y
            };

            lineDrawing = true;

            if (lineCanvas.setPointerCapture) {
                lineCanvas.setPointerCapture(event.pointerId);
            }

            drawLineCanvas();
        });

        lineCanvas.addEventListener("pointermove", function (event) {

            if (!lineDrawing || !currentLine) return;

            event.preventDefault();

            const point = getCanvasPosition(event, lineCanvas);

            currentLine.x2 = point.x;
            currentLine.y2 = point.y;

            drawLineCanvas();
        });

        lineCanvas.addEventListener("pointerup", function (event) {

            if (!lineDrawing || !currentLine) return;

            event.preventDefault();

            const point = getCanvasPosition(event, lineCanvas);

            currentLine.x2 = point.x;
            currentLine.y2 = point.y;

            const length = Math.hypot(
                currentLine.x2 - currentLine.x1,
                currentLine.y2 - currentLine.y1
            );

            if (length >= 10) {

                addConfiguredLine({
                    ...currentLine
                });

            }

            currentLine = null;
            lineDrawing = false;

            drawLineCanvas();
        });

        lineCanvas.addEventListener("pointercancel", function () {

            currentLine = null;
            lineDrawing = false;

            drawLineCanvas();
        });

        // ==========================================
        // UNDO - REMOVE LAST DRAWN LINE
        // ==========================================

        if (undoLineButton) {

            undoLineButton.addEventListener("click", function () {

                if (lines.length === 0) return;

                lines.pop();

                // Reassign sequential IDs
                lines = lines.map(function (line, index) {

                    return {
                        ...line,
                        line_id: `L${index + 1}`
                    };
                });

                renderLineSettings();
                drawLineCanvas();
            });
        }

        // ==========================================
        // CLEAR ALL LINES
        // ==========================================

        if (clearLineButton) {

            clearLineButton.addEventListener("click", function () {

                if (lines.length === 0) return;

                if (!confirm("Are you sure you want to clear all lines?")) {
                    return;
                }

                lines = [];

                currentLine = null;
                lineDrawing = false;

                renderLineSettings();
                drawLineCanvas();
            });
        }

        // ==========================================
        // LOAD EXISTING SAVED CONFIGURATION
        // ==========================================

        function loadExistingLineConfig() {

            if (!initialLineConfig) return;

            const saved = parseConfig(initialLineConfig);

            if (!saved) return;

            if (Array.isArray(saved.lines)) {

                lines = saved.lines.map(function (line, index) {

                    return createConfiguredLine({

                        x1: Number(line.x1),
                        y1: Number(line.y1),

                        x2: Number(line.x2),
                        y2: Number(line.y2),

                        line_id: line.line_id || `L${index + 1}`,

                        enabled: line.enabled !== false,

                        event_type: line.event_type || "Entry",

                        entry_direction:
                            line.entry_direction || "Side1ToSide2",

                        exit_direction:
                            line.exit_direction || "Side2ToSide1"

                    }, index);

                }).filter(function (line) {

                    return [
                        line.x1,
                        line.y1,
                        line.x2,
                        line.y2
                    ].every(Number.isFinite);

                });

            } else if (
                saved.x1 !== undefined &&
                saved.y1 !== undefined &&
                saved.x2 !== undefined &&
                saved.y2 !== undefined
            ) {

                // Backward compatibility with old single-line JSON.
                lines = [
                    createConfiguredLine({

                        x1: Number(saved.x1),
                        y1: Number(saved.y1),

                        x2: Number(saved.x2),
                        y2: Number(saved.y2)

                    }, 0)
                ];
            }

            
            

            renderLineSettings();
            drawLineCanvas();
        }

        // ==========================================
        // LOAD SAVED IMAGE
        // ==========================================

        if (savedLineImage) {

            loadImageFromSource(
                "data:image/jpeg;base64," + savedLineImage,

                function (image) {

                    lineBackground = image;
                    lineImageLoaded = true;

                    loadExistingLineConfig();
                    drawLineCanvas();
                }
            );

        }
        else
        {

            loadExistingLineConfig();
            drawLineCanvas();
        }
    }










    // ==========================================
    // MULTIPLE RESTRICTED ZONES
    // ==========================================

    const zoneCanvas = getElement("restrictedCanvas");
    const zoneConfigInput = getElement("RestrictedZoneConfig");

    const addPolygonButton = getElement("addPolygon");
    const closePolygonButton = getElement("closePolygon");
    const undoPointButton = getElement("undoPoint");
    const clearPolygonButton = getElement("clearPolygon");

    const zoneSettingsContainer = document.getElementById("zoneSettings");

    let zoneCtx = null;
    let zoneBackground = null;

    let restrictedZones = [];
    let currentZoneIndex = -1;

    let zoneImageLoaded = false;


    if (zoneCanvas) {

        zoneCanvas.width = canvasWidth;
        zoneCanvas.height = canvasHeight;

        zoneCtx = zoneCanvas.getContext("2d");

        // ==========================================
        // CREATE NEW ZONE
        // ==========================================

        function createNewZone() {

            const unfinishedZone = restrictedZones.find(
                zone => !zone.closed
            );

            if (unfinishedZone) {
                alert(
                    `Please complete ${unfinishedZone.zone_name} before adding another zone.`
                );
                return;
            }

            const nextNumber = restrictedZones.reduce((max, zone) => {

                const number = parseInt(
                    String(zone.zone_id || "").replace("Z", ""),
                    10
                );

                return Math.max(
                    max,
                    Number.isFinite(number) ? number : 0
                );

            }, 0) + 1;

            const zone = {

                zone_id: `Z${nextNumber}`,

                zone_name: `Zone ${nextNumber}`,

                alert_enabled: true,

                zone_type: "alert",

                dwell_time_enabled: false,
                dwell_time_minutes: 15,
                restricted_hours_enabled: false,
                restricted_start: "22:00",
                restricted_end: "06:00",

                points: [],

                closed: false
            };

            restrictedZones.push(zone);

            currentZoneIndex = restrictedZones.length - 1;

            renderZoneSettings();

            updateZoneConfig();

            drawZoneCanvas();
        }

        // ==========================================
        // GET CURRENT ZONE
        // ==========================================

        function getCurrentZone() {

            if (currentZoneIndex < 0) return null;

            return restrictedZones[currentZoneIndex] || null;
        }

        // ==========================================
        // ESCAPE HTML
        // ==========================================

        function escapeZoneHtml(value) {

            return String(value ?? "").replace(/[&<>"']/g, function (char) {

                return {
                    "&": "&amp;",
                    "<": "&lt;",
                    ">": "&gt;",
                    '"': "&quot;",
                    "'": "&#39;"
                }[char];

            });
        }

        // ==========================================
        // RENDER ZONE SETTINGS
        // ==========================================

        function renderZoneSettings() {

            const container = zoneSettingsContainer;

            if (!container) return;

            // Show only completed zones
            const completedZones = restrictedZones
                .map(function (zone, index) {
                    return { zone, index };
                })
                .filter(function (item) {
                    return item.zone.closed === true;
                });

            if (completedZones.length === 0) {
                container.innerHTML =
                    '<p class="text-muted">No restricted zones completed.</p>';

                updateZoneConfig();
                return;
            }

            container.innerHTML = `
                <div class="card mb-3">

                    <div class="card-header">
                        <strong>Zone Configurations</strong>
                    </div>

                    <div class="card-body">

                        ${completedZones.map(function (item) {

                        const zone = item.zone;
                        const zoneID = zone.zone_id;
                        const index = item.index;
                        // const alertConfigButton = zone.zone_type === "private"
                        //     ? ""
                            //     : `<a class="btn btn-outline-primary w-100" href="${escapeZoneHtml(config.zoneConfigUrl + `&zoneID=${zoneID}`)}">Zone Config</a>`;
                            const alertConfigButton = zone.zone_type === "private"
                                ? ""
                                : `<a class="btn btn-outline-primary w-100"
                                      href="${escapeZoneHtml(`${config.zoneConfigUrl}&zoneID=${encodeURIComponent(zoneID)}`)}">
                                      Zone Config
                                   </a>`;

                        return `
                                <div class="border rounded p-3 mb-3">
                                  <div class="row align-items-center mb-3">

                                    <div class="col-md-1">
                                        <strong>
                                            ${zone.zone_name || `Zone ${index + 1}`}
                                        </strong>
                                    </div>

                                    <div class="col-md-2">
                                        <div class="form-check form-switch">
                                            <input class="form-check-input zone-enabled" type="checkbox" role="switch" id="zoneEnabled_${index}" data-index="${index}" ${zone.enabled !== false ? "checked" : ""} />
                                            <label class="form-check-label" for="zoneEnabled_${index}">Enabled</label>
                                        </div>
                                    </div>

                                    

                                    <div class="col-md-3">
                                        <select class="form-select zone-type" id="zoneType_${index}" data-index="${index}">
                                            <option value="private" ${zone.zone_type === "private" ? "selected" : ""}>Private Zone</option>
                                            <option value="alert" ${zone.zone_type !== "private" ? "selected" : ""}>Alert Zone</option>
                                        </select>
                                    </div>
                                    <div class="col-md-2 d-flex align-items-end">
                                        ${alertConfigButton}
                                    </div>

                                  </div>
                                </div>
                            `;

                    }).join("")}

                    </div>
                </div>
            `;

            updateZoneConfig();
        }



        // ==========================================
        // DRAW CANVAS
        // ==========================================

        function drawZoneCanvas() {

            zoneCtx.clearRect(
                0,
                0,
                canvasWidth,
                canvasHeight
            );

            zoneCtx.fillStyle = "#222";

            zoneCtx.fillRect(
                0,
                0,
                canvasWidth,
                canvasHeight
            );

            if (zoneBackground) {

                zoneCtx.drawImage(
                    zoneBackground,
                    0,
                    0,
                    canvasWidth,
                    canvasHeight
                );

            } else {

                zoneCtx.fillStyle = "#fff";

                zoneCtx.font = "28px Arial";

                zoneCtx.textAlign = "center";

                zoneCtx.fillText(
                    "Upload an image to draw restricted zones",
                    canvasWidth / 2,
                    canvasHeight / 2
                );

                zoneCtx.textAlign = "left";
            }

            // ==========================================
            // DRAW ALL ZONES
            // ==========================================

            restrictedZones.forEach(function (zone, zoneIndex) {

                const points = zone.points || [];

                if (points.length === 0) return;

                const isCurrent = zoneIndex === currentZoneIndex;

                zoneCtx.beginPath();

                zoneCtx.moveTo(
                    points[0].x,
                    points[0].y
                );

                for (let i = 1; i < points.length; i++) {

                    zoneCtx.lineTo(
                        points[i].x,
                        points[i].y
                    );
                }

                if (zone.closed && points.length >= 3) {

                    zoneCtx.closePath();

                    zoneCtx.fillStyle = isCurrent
                        ? "rgba(255, 0, 0, 0.30)"
                        : "rgba(255, 165, 0, 0.22)";

                    zoneCtx.fill();
                }

                zoneCtx.strokeStyle = isCurrent
                    ? "#ff0000"
                    : "#ff9900";

                zoneCtx.lineWidth = isCurrent ? 4 : 3;

                zoneCtx.stroke();

                // ==========================================
                // DRAW POINTS
                // ==========================================

                points.forEach(function (point, index) {

                    zoneCtx.beginPath();

                    zoneCtx.arc(
                        point.x,
                        point.y,
                        8,
                        0,
                        Math.PI * 2
                    );

                    zoneCtx.fillStyle =
                        index === 0 ? "#00ff00" : "#ffff00";

                    zoneCtx.fill();

                    zoneCtx.fillStyle = "#000";

                    zoneCtx.font = "bold 14px Arial";

                    zoneCtx.textAlign = "center";

                    zoneCtx.textBaseline = "middle";

                    zoneCtx.fillText(
                        index + 1,
                        point.x,
                        point.y
                    );
                });

                // ==========================================
                // ZONE LABEL
                // ==========================================

                const firstPoint = points[0];

                const labelX = firstPoint.x + 12;
                const labelY = firstPoint.y - 12;

                const labelText = zone.zone_name;

                zoneCtx.save();

                zoneCtx.font = "bold 18px Arial";

                zoneCtx.textAlign = "left";

                zoneCtx.textBaseline = "middle";

                const textWidth = zoneCtx.measureText(labelText).width;

                const padding = 6;

                zoneCtx.fillStyle = "#000000";

                zoneCtx.fillRect(
                    labelX - padding,
                    labelY - 14,
                    textWidth + (padding * 2),
                    28
                );

                zoneCtx.fillStyle = "#ffffff";

                zoneCtx.fillText(
                    labelText,
                    labelX,
                    labelY
                );

                zoneCtx.restore();

            });

            zoneCtx.textAlign = "left";

            zoneCtx.textBaseline = "alphabetic";

            updateZoneConfig();
        }

        // ==========================================
        // UPDATE JSON CONFIG
        // ==========================================

        function updateZoneConfig() {

            if (!zoneConfigInput) return;

            const config = {

                zone_count: restrictedZones.length,

                zones: restrictedZones.map(function (zone) {

                    return {

                        zone_id: zone.zone_id,

                        zone_name: zone.zone_name,

                        enabled: zone.enabled !== false,

                        zone_type: zone.zone_type === "private" ? "private" : "alert",

                        alert_enabled: zone.closed === true &&
                            zone.zone_type !== "private" && zone.alert_enabled !== false,

                        alert_rules: Array.isArray(zone.alert_rules) ? zone.alert_rules : {
                            dwell_time: {
                                enabled: zone.dwell_time_enabled === true,
                                minutes: Math.max(1, Number(zone.dwell_time_minutes) || 15)
                            },
                            restricted_hours: {
                                enabled: zone.restricted_hours_enabled === true,
                                start: zone.restricted_start || "22:00",
                                end: zone.restricted_end || "06:00"
                            }
                        },

                        closed: zone.closed === true,

                        points: (zone.points || []).map(function (point) {

                            return {
                                x: Number(point.x),
                                y: Number(point.y)
                            };

                        })

                    };

                })

            };

            zoneConfigInput.value = restrictedZones.length > 0
                ? JSON.stringify(config)
                : "";
        }

        // ==========================================
        // ZONE SWITCH CHANGE HANDLER
        // ==========================================

        if (zoneSettingsContainer) {

            zoneSettingsContainer.addEventListener("change", function (event) {

                const target = event.target;

                if (!target.classList.contains("zone-people-inside") &&
                    !target.classList.contains("zone-type") &&
                    !target.classList.contains("zone-enabled") &&
                    !target.classList.contains("zone-dwell-enabled") &&
                    !target.classList.contains("zone-dwell-minutes") &&
                    !target.classList.contains("zone-hours-enabled") &&
                    !target.classList.contains("zone-hours-start") &&
                    !target.classList.contains("zone-hours-end")) {
                    return;
                }

                const index = Number(target.dataset.index);

                const zone = restrictedZones[index];

                if (!zone || !zone.closed) return;

                if (target.classList.contains("zone-enabled")) zone.enabled = target.checked;

                if (target.classList.contains("zone-type")) {
                    zone.zone_type = target.value;
                    zone.alert_enabled = target.value === "alert";
                    renderZoneSettings();
                }

                if (target.classList.contains("zone-dwell-enabled")) zone.dwell_time_enabled = target.checked;
                if (target.classList.contains("zone-dwell-minutes")) zone.dwell_time_minutes = Math.max(1, Number(target.value) || 1);
                if (target.classList.contains("zone-hours-enabled")) zone.restricted_hours_enabled = target.checked;
                if (target.classList.contains("zone-hours-start")) zone.restricted_start = target.value || "22:00";
                if (target.classList.contains("zone-hours-end")) zone.restricted_end = target.value || "06:00";

                updateZoneConfig();

            });

        }

        // ==========================================
        // ADD POINT
        // ==========================================

        zoneCanvas.addEventListener("click", function (event) {

            if (!zoneImageLoaded) {

                alert("Please upload an image first.");

                return;
            }

            const zone = getCurrentZone();

            if (!zone) {

                alert("Please create a new zone first.");

                return;
            }

            if (zone.closed) {

                alert("This zone is already completed. Add a new zone to continue.");

                return;
            }

            const point = getCanvasPosition(event, zoneCanvas);

            zone.points.push({

                x: Number(point.x),

                y: Number(point.y)

            });

            drawZoneCanvas();
        });

        // ==========================================
        // ADD ZONE
        // ==========================================

        if (addPolygonButton) {

            addPolygonButton.addEventListener("click", function () {

                if (!zoneImageLoaded) {

                    alert("Please upload an image first.");

                    return;
                }

                createNewZone();
            });
        }

        // ==========================================
        // CLOSE CURRENT ZONE
        // ==========================================

        if (closePolygonButton) {

            closePolygonButton.addEventListener("click", function () {

                const zone = getCurrentZone();

                if (!zone) {

                    alert("Please create a zone first.");

                    return;
                }

                if (zone.closed) {

                    alert("This zone is already completed.");

                    return;
                }

                if (zone.points.length < 3) {

                    alert("Add at least 3 points to complete the zone.");

                    return;
                }

                // Complete zone
                zone.closed = true;

                zone.alert_enabled = true;

                // Refresh UI
                updateZoneConfig();

                renderZoneSettings();

                drawZoneCanvas();

            });
        }

        // ==========================================
        // UNDO LAST POINT
        // ==========================================

        if (undoPointButton) {

            undoPointButton.addEventListener("click", function () {

                const zone = getCurrentZone();

                if (!zone || zone.points.length === 0) return;

                // Reopen zone
                zone.closed = false;

                zone.points.pop();

                updateZoneConfig();

                renderZoneSettings();

                drawZoneCanvas();
            });
        }

        // ==========================================
        // CLEAR CURRENT ZONE
        // ==========================================
        function deleteZone(index) {

            if (
                index === undefined ||
                index < 0 ||
                index >= restrictedZones.length
            ) {
                return;
            }

            // Remove selected zone
            restrictedZones.splice(index, 1);

            // Update current zone index
            if (restrictedZones.length === 0) {
                currentZoneIndex = -1;
            }
            else if (currentZoneIndex >= restrictedZones.length) {
                currentZoneIndex = restrictedZones.length - 1;
            }
            else if (currentZoneIndex > index) {
                currentZoneIndex--;
            }

            // Refresh UI and configuration
            drawZoneCanvas();
            renderZoneSettings();
            updateZoneConfig();
        }

        if (clearPolygonButton) {

            clearPolygonButton.addEventListener("click", function () {

                if (currentZoneIndex < 0) return;

                deleteZone(currentZoneIndex);
            });
        }

        // ==========================================
        // LOAD EXISTING CONFIG
        // ==========================================

        function loadExistingZoneConfig() {

            if (!initialZoneConfig) return;

            const config = parseConfig(initialZoneConfig);

            if (!config) return;

            // NEW MULTI-ZONE FORMAT
            if (Array.isArray(config.zones)) {

                restrictedZones = config.zones.map(function (zone, index) {

                    return {

                        zone_id: zone.zone_id || `Z${index + 1}`,

                        zone_name: zone.zone_name || `Restricted Zone ${index + 1}`,

                        enabled: zone.enabled !== false,

                        alert_enabled: zone.alert_enabled !== false,

                        zone_type: zone.zone_type || (zone.alert_enabled === false ? "private" : "alert"),

                        alert_rules: Array.isArray(zone.alert_rules) ? zone.alert_rules : null,

                        dwell_time_enabled: zone.alert_rules?.dwell_time?.enabled === true,
                        dwell_time_minutes: zone.alert_rules?.dwell_time?.minutes ?? zone.dwell_time_minutes ?? 15,
                        restricted_hours_enabled: zone.alert_rules?.restricted_hours?.enabled === true,
                        restricted_start: zone.alert_rules?.restricted_hours?.start || zone.restricted_start || "22:00",
                        restricted_end: zone.alert_rules?.restricted_hours?.end || zone.restricted_end || "06:00",

                        points: (zone.points || []).map(function (point) {

                            return {
                                x: Number(point.x),
                                y: Number(point.y)
                            };

                        }),

                        closed: zone.closed === true

                    };

                });

            }

            // BACKWARD COMPATIBILITY
            else if (Array.isArray(config.points)) {

                restrictedZones = [{

                    zone_id: "Z1",

                    zone_name: "Restricted Zone 1",

                    enabled: config.enabled !== false,

                    alert_enabled: true,

                    zone_type: "alert",

                    dwell_time_enabled: false,
                    dwell_time_minutes: 15,
                    restricted_hours_enabled: false,
                    restricted_start: "22:00",
                    restricted_end: "06:00",

                    points: config.points.map(function (point) {

                        return {
                            x: Number(point.x),
                            y: Number(point.y)
                        };

                    }),

                    closed: config.closed === true

                }];
            }

            currentZoneIndex = restrictedZones.length > 0
                ? restrictedZones.length - 1
                : -1;

            renderZoneSettings();

            updateZoneConfig();
        }

        // ==========================================
        // LOAD SAVED IMAGE
        // ==========================================

        if (savedZoneImage) {

            loadImageFromSource(
                "data:image/jpeg;base64," + savedZoneImage,

                function (image) {

                    zoneBackground = image;

                    zoneImageLoaded = true;

                    loadExistingZoneConfig();

                    drawZoneCanvas();
                }
            );

        }
        else {

            loadExistingZoneConfig();

            drawZoneCanvas();
        }

    }





    // ==========================================
    // FORM VALIDATION
    // ==========================================

    if (form) {

        form.addEventListener("submit", function (event) {

            // Validate line crossing
            if (lineSwitch && lineSwitch.checked) {

                const lineImageInput = getElement("cameraImage");

                const lineConfigInput = getElement("LineConfig");

                if (!lineImageInput || !lineImageLoadedForValidation()) {

                    event.preventDefault();

                    alert("Please upload the Line Crossing image.");

                    if (linePanel) {

                        linePanel.scrollIntoView({
                            behavior: "smooth",
                            block: "center"
                        });
                    }

                    return;
                }

                if (!lineConfigInput || !lineConfigInput.value) {

                    event.preventDefault();

                    alert("Please draw the Entry / Exit line before saving.");

                    if (linePanel) {

                        linePanel.scrollIntoView({
                            behavior: "smooth",
                            block: "center"
                        });
                    }

                    return;
                }
            }

            if (zoneSwitch && zoneSwitch.checked) {

                const zoneConfigInput = getElement("RestrictedZoneConfig");

                if (!zoneConfigInput || !zoneConfigInput.value) {

                    event.preventDefault();

                    alert("Please draw and close at least one Restricted Zone.");

                    if (zonePanel) {
                        zonePanel.scrollIntoView({
                            behavior: "smooth",
                            block: "center"
                        });
                    }

                    return;
                }

                const zoneConfig = parseConfig(zoneConfigInput.value);

                // Validate multiple zones
                if (
                    !zoneConfig ||
                    !Array.isArray(zoneConfig.zones) ||
                    zoneConfig.zones.length === 0
                ) {

                    event.preventDefault();

                    alert("Please draw at least one Restricted Zone.");

                    if (zonePanel) {
                        zonePanel.scrollIntoView({
                            behavior: "smooth",
                            block: "center"
                        });
                    }

                    return;
                }

                // At least one completed zone must exist
                const completedZones = zoneConfig.zones.filter(function (zone) {

                    return (
                        zone.closed === true &&
                        Array.isArray(zone.points) &&
                        zone.points.length >= 3
                    );

                });

                if (completedZones.length === 0) {

                    event.preventDefault();

                    alert("Please draw at least 3 points and click Close Area for at least one zone.");

                    if (zonePanel) {
                        zonePanel.scrollIntoView({
                            behavior: "smooth",
                            block: "center"
                        });
                    }

                    return;
                }
            }
        });
    }

    // ==========================================
    // VALIDATION HELPERS
    // ==========================================

    function lineImageLoadedForValidation() {

        return !!(
            lineImageInput &&
            (
                lineImageInput.files.length > 0 ||
                savedLineImage
            )
        );
    }

});

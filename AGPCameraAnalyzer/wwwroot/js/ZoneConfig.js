
$(function () {

    const configField = document.getElementById("RestrictedZoneConfig");
    const container = document.getElementById("zonesContainer");
    const form = document.getElementById("zoneAlertsForm");

    // Validate required elements
    if (!configField || !container || !form) {
        console.error("ZoneConfig: Required HTML elements are missing.");
        return;
    }

    if (!window.zoneAlertPage) {
        console.error("ZoneConfig: window.zoneAlertPage is not initialized.");
        return;
    }

    let config;

    try {
        config = window.zoneAlertPage.config
            ? JSON.parse(window.zoneAlertPage.config)
            : { zones: [] };
    } catch (error) {
        console.error("Invalid RestrictedZoneConfig JSON:", error);
        config = { zones: [] };
    }

    config.zones = Array.isArray(config.zones) ? config.zones : [];

    // Escape HTML
    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, c => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        }[c]));
    }

    // Priority conversion: Low=3, Mid=2, High=1
    function normalizePriority(priority) {

        if (
            priority === 3 ||
            priority === "3" ||
            String(priority).toLowerCase() === "low"
        ) {
            return 3;
        }

        if (
            priority === 1 ||
            priority === "1" ||
            String(priority).toLowerCase() === "high"
        ) {
            return 1;
        }

        return 2;
    }

    // Get existing rules / support old configuration format
    function rulesFor(zone) {

        if (Array.isArray(zone.alert_rules)) {
            return zone.alert_rules;
        }

        const old = zone.alert_rules || {};
        const rules = [];

        if (old.person_limit?.enabled || zone.person_limit_enabled) {
            rules.push({
                type: "person_count",
                limit: old.person_limit?.limit ?? zone.person_limit ?? 10,
                priority: 2
            });
        }

        if (old.dwell_time?.enabled || zone.dwell_time_enabled) {
            rules.push({
                type: "dwell_time",
                minutes: old.dwell_time?.minutes ?? zone.dwell_time_minutes ?? 15,
                priority: 2
            });
        }

        if (old.restricted_hours?.enabled || zone.restricted_hours_enabled) {
            rules.push({
                type: "restricted_hours",
                start: old.restricted_hours?.start ?? zone.restricted_start ?? "22:00",
                end: old.restricted_hours?.end ?? zone.restricted_end ?? "06:00",
                priority: 3
            });
        }

        return rules;
    }

    // Normalize all existing rules
    config.zones.forEach(zone => {

        zone.alert_rules = rulesFor(zone);

        zone.alert_rules.forEach(rule => {
            rule.priority = normalizePriority(rule.priority);
        });

    });

    // Selected zone ID (Z1, Z2, Z3...)
    const selectedZoneID = String(window.zoneAlertPage.zoneID ?? "");

    if (!selectedZoneID) {
        container.innerHTML =
            '<div class="alert alert-warning">Zone ID is missing.</div>';
        return;
    }

    // Only selected completed zone
    const completed = config.zones.filter(zone =>
        String(zone.zone_id) === selectedZoneID &&
        zone.closed === true &&
        Array.isArray(zone.points) &&
        zone.points.length >= 3
    );

    if (!completed.length) {

        container.innerHTML =
            '<div class="alert alert-warning">Selected zone not found or not completed.</div>';

        return;
    }

    // Render selected zone
    container.innerHTML = completed.map((zone, zoneIndex) => `
        <section class="card shadow-sm mb-3"
                 data-zone="${escapeHtml(zone.zone_id)}">

            <div class="card-header d-flex justify-content-between align-items-center">

                <strong>
                    ${escapeHtml(zone.zone_name || zone.zone_id)}
                </strong>

                <button type="button"
                        class="btn btn-sm btn-outline-primary add-rule"
                        data-zone-index="${zoneIndex}">
                    Add rule
                </button>

            </div>

            <div class="card-body">

                <div class="rules-list"
                     data-zone-index="${zoneIndex}">
                </div>

                <div class="empty-rules text-muted small"
                     data-zone-index="${zoneIndex}">
                    No alert rules. Add one to configure this zone.
                </div>

            </div>

        </section>
    `).join("");

    completed.forEach((zone, zoneIndex) => {
        renderRules(zone, zoneIndex);
    });

    // Render rules
    function renderRules(zone, zoneIndex) {

        const list = container.querySelector(
            `.rules-list[data-zone-index="${zoneIndex}"]`
        );

        list.innerHTML = zone.alert_rules.map((rule, ruleIndex) => `

            <div class="border rounded p-3 mb-3 alert-rule"
                 data-rule-index="${ruleIndex}">

                <div class="row g-3 align-items-end">

                    <div class="col-md-3">

                        <label class="form-label">Rule</label>

                        <select class="form-select rule-type">

                            <option value="person_count"
                                ${rule.type === "person_count" ? "selected" : ""}>
                                People exceed limit
                            </option>

                            <option value="dwell_time"
                                ${rule.type === "dwell_time" ? "selected" : ""}>
                                Person stays too long
                            </option>

                            <option value="restricted_hours"
                                ${rule.type === "restricted_hours" ? "selected" : ""}>
                                Presence during restricted hours
                            </option>

                        </select>

                    </div>

                    <div class="col-md-2 rule-value"></div>

                    <div class="col-md-2 rule-priority">

                        <label class="form-label">Priority</label>

                        <select class="form-select priority">

                            <option value="3"
                                ${normalizePriority(rule.priority) === 3 ? "selected" : ""}>
                                Low
                            </option>

                            <option value="2"
                                ${normalizePriority(rule.priority) === 2 ? "selected" : ""}>
                                Mid
                            </option>

                            <option value="1"
                                ${normalizePriority(rule.priority) === 1 ? "selected" : ""}>
                                High
                            </option>

                        </select>

                    </div>

                    <div class="col-md-2">

                        <button type="button"
                                class="btn btn-outline-danger remove-rule">
                            Remove rule
                        </button>

                    </div>

                </div>

            </div>

        `).join("");

        list.querySelectorAll(".alert-rule").forEach((row, ruleIndex) => {
            renderValue(zone, zoneIndex, ruleIndex, row);
        });

        const empty = container.querySelector(
            `.empty-rules[data-zone-index="${zoneIndex}"]`
        );

        empty.classList.toggle("d-none", zone.alert_rules.length > 0);
    }

    // Render rule-specific input
    function renderValue(zone, zoneIndex, ruleIndex, row) {

        const rule = zone.alert_rules[ruleIndex];
        const target = row.querySelector(".rule-value");

        target.classList.remove("col-md-4");
        target.classList.add("col-md-2");

        if (rule.type === "person_count") {

            target.innerHTML = `
                <label class="form-label">Person limit</label>

                <input class="form-control value-one"
                       type="number"
                       min="1"
                       value="${Math.max(1, Number(rule.limit) || 10)}">
            `;

        } else if (rule.type === "dwell_time") {

            target.innerHTML = `
                <label class="form-label">Minutes</label>

                <input class="form-control value-one"
                       type="number"
                       min="0"
                       value="${Math.max(0, Number(rule.minutes) || 0)}">
            `;

        } else {

            target.classList.remove("col-md-2");
            target.classList.add("col-md-4");

            target.innerHTML = `
                <div class="row g-2">

                    <div class="col-6">
                        <label class="form-label">From</label>

                        <input class="form-control value-start"
                               type="time"
                               value="${escapeHtml(rule.start || "22:00")}">
                    </div>

                    <div class="col-6">
                        <label class="form-label">Until</label>

                        <input class="form-control value-end"
                               type="time"
                               value="${escapeHtml(rule.end || "06:00")}">
                    </div>

                </div>
            `;
        }
    }

    // Add / Remove rules
    container.addEventListener("click", event => {

        const add = event.target.closest(".add-rule");
        const remove = event.target.closest(".remove-rule");

        if (add) {

            const zoneIndex = Number(add.dataset.zoneIndex);
            const zone = completed[zoneIndex];

            zone.alert_rules.push({
                type: "person_count",
                limit: 10,
                priority: 2
            });

            renderRules(zone, zoneIndex);
        }

        if (remove) {

            const card = remove.closest(".card");

            const zoneIndex = Array.from(
                container.querySelectorAll(".card")
            ).indexOf(card);

            const row = remove.closest(".alert-rule");
            const ruleIndex = Number(row.dataset.ruleIndex);

            completed[zoneIndex].alert_rules.splice(ruleIndex, 1);

            renderRules(completed[zoneIndex], zoneIndex);
        }

    });

    // Change rule type / priority
    container.addEventListener("change", event => {

        const row = event.target.closest(".alert-rule");

        if (!row) return;

        const card = row.closest(".card");

        const zoneIndex = Array.from(
            container.querySelectorAll(".card")
        ).indexOf(card);

        const ruleIndex = Number(row.dataset.ruleIndex);

        const rule = completed[zoneIndex].alert_rules[ruleIndex];

        if (event.target.matches(".rule-type")) {

            const type = event.target.value;
            const priority = normalizePriority(rule.priority);

            completed[zoneIndex].alert_rules[ruleIndex] =
                type === "person_count"
                    ? { type, limit: 10, priority }
                    : type === "dwell_time"
                        ? { type, minutes: 15, priority }
                        : {
                            type,
                            start: "22:00",
                            end: "06:00",
                            priority
                        };

            renderRules(completed[zoneIndex], zoneIndex);

        } else if (event.target.matches(".priority")) {

            rule.priority = Number(event.target.value);
        }

    });

    // Update rule values
    container.addEventListener("input", event => {

        const row = event.target.closest(".alert-rule");

        if (!row) return;

        const card = row.closest(".card");

        const zoneIndex = Array.from(
            container.querySelectorAll(".card")
        ).indexOf(card);

        const rule = completed[zoneIndex].alert_rules[
            Number(row.dataset.ruleIndex)
        ];

        if (event.target.matches(".value-one")) {

            const value = Number(event.target.value);

            if (rule.type === "person_count") {
                rule.limit = Math.max(1, value || 1);
            } else {
                rule.minutes = Math.max(0, value || 0);
            }

        } else if (event.target.matches(".value-start")) {

            rule.start = event.target.value;

        } else if (event.target.matches(".value-end")) {

            rule.end = event.target.value;
        }

    });

    // Save configuration
    form.addEventListener("submit", () => {

        const output = {
            ...config,
            zone_count: config.zones.length,
            zones: config.zones
        };

        configField.value = JSON.stringify(output);

    });

});

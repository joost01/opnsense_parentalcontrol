/*
 * Dashboard widget for Parental Control (OPNsense lobby): open requests for extra time with Approve/Reject
 * buttons, and the status of every group with its remaining time. All data comes from the plugin's own API.
 * The strings come from Metadata/ParentalControl.xml (this.translations).
 *
 * BaseWidget is provided by the dashboard itself as a global: OPNsense loads it with a
 * plain script tag and the file has no module exports (the core widgets extend it the
 * same way). Importing it here would break the whole module in the browser, so there
 * must be no import statement in this file.
 */

export default class ParentalControl extends BaseWidget {
    constructor(config) {
        super(config);
        this.tickTimeout = 10;
        this.api = "/api/parentalcontrol/service/";
    }

    getGridOptions() {
        // grow with the content up to 450px, then scroll
        return { sizeToContent: 450 };
    }

    getMarkup() {
        const $root = $('<div class="pc-widget" style="padding: 4px 8px;"></div>');
        $root.append($('<div class="pc-w-warning alert alert-warning hidden" style="margin-bottom: 6px;"></div>'));
        $root.append($('<div class="pc-w-requests"></div>'));
        const $table = $('<table class="table table-condensed table-striped" style="margin-bottom: 4px;"></table>');
        $table.append($("<thead><tr></tr></thead>"));
        $table.find("tr").append(
            $("<th></th>").text(this.translations.group),
            $("<th></th>").text(this.translations.status),
            $("<th></th>").text(this.translations.remaining)
        );
        $table.append("<tbody></tbody>");
        $root.append($table);
        $root.append($('<div style="text-align: right;"></div>').append(
            $('<a href="/ui/parentalcontrol/overview#requests"></a>').text(this.translations.open)));
        this.$root = $root;
        return $root;
    }

    // promise wrapper around the OPNsense ajax helpers (they report through a callback)
    call(endpoint, data, post) {
        return new Promise((resolve, reject) => {
            const run = post ? ajaxCall : ajaxGet;
            run(this.api + endpoint, data || {}, (result, status) => {
                if (status === "success") { resolve(result); } else { reject(new Error(status)); }
            });
        });
    }

    async onWidgetTick() {
        try {
            const [usage, requests] = await Promise.all([this.call("usage"), this.call("requests")]);
            this.render(usage || {}, requests || {});
        } catch (err) {
            this.warn(this.translations.loadFailed);
        }
    }

    warn(text) {
        this.$root.find(".pc-w-warning").text(text || "").toggleClass("hidden", !text);
    }

    static fmt(seconds) {
        const total = Math.round(seconds);
        const h = Math.floor(total / 3600);
        const m = Math.floor((total % 3600) / 60);
        return h > 0 ? h + "h " + String(m).padStart(2, "0") + "m" : m + "m";
    }

    decide(id, decision) {
        this.call("resolve_request", { id: id, decision: decision }, true)
            .then(() => setTimeout(() => this.onWidgetTick(), 1200))
            .catch(() => this.warn(this.translations.loadFailed));
    }

    render(usage, requests) {
        this.warn(usage.running ? "" : this.translations.daemonDown);
        this.renderRequests((requests.rows || []).filter((r) => r.status === "pending"));
        this.renderGroups(usage);
    }

    renderRequests(pending) {
        const $box = this.$root.find(".pc-w-requests").empty();
        if (!pending.length) { return; }
        $box.append($('<div style="font-weight: bold; margin-bottom: 4px;"></div>').text(
            this.translations.openRequests + " (" + pending.length + ")"));
        pending.forEach((r) => {
            const kind = r.kind === "bedtime" ? this.translations.kindBedtime : this.translations.kindTime;
            const $row = $('<div class="pc-w-request" style="margin-bottom: 8px; padding: 6px; border: 1px solid #f0ad4e; border-radius: 4px;"></div>');
            $row.append($("<div></div>").append($("<b></b>").text(r.name)).append(
                document.createTextNode(" " + this.translations.minutes.replace("%d", r.minutes) + " (" + kind + ")")));
            $row.append($('<button type="button" class="btn btn-xs btn-success pc-w-approve" style="margin-right: 4px;"></button>')
                .text(this.translations.approve).on("click", () => this.decide(r.id, "approve")));
            $row.append($('<button type="button" class="btn btn-xs btn-danger pc-w-reject"></button>')
                .text(this.translations.reject).on("click", () => this.decide(r.id, "deny")));
            $box.append($row);
        });
    }

    renderGroups(usage) {
        const classes = { active: "label-success", idle: "label-info", inactive: "label-default", bedtime: "label-warning",
                          exhausted: "label-danger", manual: "label-danger", iot: "label-primary" };
        const dates = usage.dates || [];
        const today = dates[dates.length - 1];
        const $body = this.$root.find("tbody").empty();
        (usage.rows || []).forEach((row) => {
            const iot = row.kind === "iot";
            const state = row.enabled ? (iot ? "iot" : row.state) : "disabled";
            let remaining = "-";
            if (!iot && row.limit !== null && row.limit !== undefined) {
                const used = (row.history || {})[today] || 0;
                remaining = ParentalControl.fmt(Math.max(0, row.limit + row.extra - used));
            } else if (!iot && row.enabled) {
                remaining = this.translations.unlimited;
            }
            $body.append($("<tr></tr>").append(
                $("<td></td>").append($('<a></a>').attr("href", "/ui/parentalcontrol/overview#group=" + row.uuid).text(row.name)),
                $("<td></td>").append($('<span class="label"></span>').addClass(classes[state] || "label-default")
                    .text(this.translations[state] || "-")),
                $("<td></td>").text(remaining)));
        });
        if (!(usage.rows || []).length) {
            $body.append($("<tr></tr>").append($('<td colspan="3"></td>').text(this.translations.noGroups)));
        }
    }
}

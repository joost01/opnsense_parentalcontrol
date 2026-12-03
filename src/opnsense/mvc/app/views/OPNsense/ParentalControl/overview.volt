<style>
    .pc-root { display: flex; flex-direction: column; }
    .pc-root > .content-box { width: 100%; }
    #sec_groups { order: 1; } #sec_requests { order: 2; } #group_detail { order: 3; } #sec_emergency { order: 4; }
    .pc-root > .content-box + .content-box { margin-top: 1em; }
    #usage_table td, #usage_table th { vertical-align: middle; }
    #usage_table .today { font-weight: bold; }
    .group-link { cursor: pointer; font-weight: bold; }
    .pc-devices { margin-top: 2px; }
    #group_detail h4 { margin-top: 1.2em; }
    #group_detail .progress { margin: 0; height: 14px; }
    .pc-req-actions .btn { margin-right: 4px; }

    /* phones and small tablets: cards instead of wide tables, large tap targets */
    @media (max-width: 767px) {
        .pc-root.has-pending #sec_requests { order: 0; }       /* open requests first */
        .pc-cards, .pc-cards thead, .pc-cards tbody, .pc-cards tr, .pc-cards td { display: block; width: 100%; }
        .pc-cards thead { display: none; }
        .pc-cards.table-striped > tbody > tr:nth-of-type(odd) { background: transparent; }
        .pc-cards > tbody > tr { border: 1px solid rgba(128, 128, 128, 0.4); border-radius: 8px; margin-bottom: 12px; padding: 10px 12px; }
        .pc-cards > tbody > tr.pc-pending { border: 2px solid #f0ad4e; }
        .pc-cards > tbody > tr > td { border: 0; padding: 4px 0; display: flex; justify-content: space-between;
                                      align-items: center; gap: 1em; text-align: right; }
        .pc-cards > tbody > tr > td::before { content: attr(data-label); opacity: 0.65; text-align: left; font-weight: normal; }
        .pc-cards > tbody > tr > td.pc-title { font-size: 1.25em; font-weight: bold; text-align: left; }
        .pc-cards > tbody > tr > td.pc-title::before, .pc-cards > tbody > tr > td.pc-actions::before { content: none; }
        .pc-cards > tbody > tr > td.pc-actions { display: block; padding-top: 8px; }
        .pc-cards > tbody > tr > td.pc-actions:empty, .pc-cards > tbody > tr > td.pc-na { display: none; }
        #overview_root .btn { min-height: 44px; padding: 10px 16px; font-size: 16px; }
        #overview_root .pc-req-actions { display: flex; gap: 10px; }
        #overview_root .pc-req-actions .btn { flex: 1; margin: 0; min-height: 48px; }
        #overview_root .btn-group { display: block; }
        #overview_root .dropdown-toggle { width: 100%; }
        #overview_root .dropdown-menu { position: relative; top: auto; left: auto; z-index: 1000; float: none; width: 100%;
                                        box-shadow: none; margin-top: 6px; }
        #overview_root .dropdown-menu > li > a { padding: 13px 16px; white-space: normal; }
        #overview_root #period_buttons { display: flex; width: 100%; }
        #overview_root #period_buttons .btn { flex: 1; }
        .group-link { display: inline-block; padding: 4px 0; }
        #detail_total { display: block; margin: 0.6em 0 0 0 !important; }
        #group_detail h3 { font-size: 1.4em; }
        #group_detail table:not(.pc-cards) td, #group_detail table:not(.pc-cards) th { font-size: 13px; word-break: break-word; }
    }
</style>

<script>
    $(document).ready(function () {
        const svc = "/api/parentalcontrol/service/";
        const baseTitle = document.title.replace(/^\(\d+\) /, "");
        const T = {
            active: "{{ lang._('Active') }}", idle: "{{ lang._('Recently active') }}", inactive: "{{ lang._('Inactive') }}", bedtime: "{{ lang._('Bedtime (blocked)') }}",
            exhausted: "{{ lang._('Time is up (blocked)') }}", manual: "{{ lang._('Blocked by a parent') }}", disabled: "{{ lang._('Disabled') }}", iot: "{{ lang._('No internet (IoT)') }}",
            lblDevice: "{{ lang._('Device') }}", lblDevices: "{{ lang._('Devices') }}", lblTraffic: "{{ lang._('Traffic') }}", lblRate: "{{ lang._('Rate while active') }}", lblDate: "{{ lang._('Date') }}", lblTime: "{{ lang._('Time') }}",
            sessionText: "{{ lang._('%s was active from %s to %s (%s, %s)') }}",
            lblWhen: "{{ lang._('When') }}", lblRequested: "{{ lang._('Requested') }}", lblDecision: "{{ lang._('Decision') }}", lblStart: "{{ lang._('Start') }}", lblEnd: "{{ lang._('End') }}", lblDuration: "{{ lang._('Duration') }}", lblReason: "{{ lang._('Reason') }}",
            openDay: "{{ lang._('Open all day') }}", unlimited: "{{ lang._('unlimited') }}",
            group: "{{ lang._('Group') }}", status: "{{ lang._('Status') }}", today: "{{ lang._('Today') }}", budget: "{{ lang._('Budget') }}", remaining: "{{ lang._('Remaining') }}",
            actions: "{{ lang._('Actions') }}", none: "{{ lang._('No groups created yet.') }}",
            addMinutes: "{{ lang._('Add %d minutes') }}", extendBedtime: "{{ lang._('Extend bedtime by %d minutes') }}",
            kindTime: "{{ lang._('Extra time') }}", kindBedtime: "{{ lang._('Stay online longer') }}", graceLabel: "{{ lang._('Bedtime extended until %s') }}",
            requestedBedtime: "{{ lang._('Asked to stay online %d minutes longer') }}", bedtimeExtended: "{{ lang._('Bedtime extended by %d minutes') }}", blockDay: "{{ lang._('Block for today') }}", openDayCmd: "{{ lang._('Open for today') }}",
            normalDay: "{{ lang._('Back to normal') }}", resetCounters: "{{ lang._('Reset the counters of today') }}",
            confirmReset: "{{ lang._('Reset the time used and the extra time of today for this group?') }}",
            confirmBlock: "{{ lang._('Block internet for this group for the rest of the day?') }}",
            yes: "{{ lang._('Yes') }}", no: "{{ lang._('No') }}",
            pending: "{{ lang._('Waiting for a decision') }}", approved: "{{ lang._('Approved') }}", rejected: "{{ lang._('Rejected') }}", expired: "{{ lang._('Expired') }}",
            approve: "{{ lang._('Approve') }}", reject: "{{ lang._('Reject') }}", noRequests: "{{ lang._('No requests.') }}", minutesShort: "{{ lang._('%d min') }}",
            blocked: "{{ lang._('Blocked') }}", released: "{{ lang._('Released') }}", requested: "{{ lang._('Requested %d minutes') }}",
            requestResolved: "{{ lang._('Request %s (%d minutes)') }}", timeAdded: "{{ lang._('A parent added %d minutes') }}",
            dayControl: "{{ lang._('Day control') }}", countersReset: "{{ lang._('Counters reset') }}", visited: "{{ lang._('Visited %s') }}", blockedQuery: "{{ lang._('Blocked: %s') }}",
            backend: "{{ lang._('Filter backend') }}", okLabel: "{{ lang._('OK') }}", pendingLabel: "{{ lang._('busy') }}", errorLabel: "{{ lang._('error') }}",
            details: "{{ lang._('Details for %s') }}", total: "{{ lang._('Total time in this period') }}", noData: "{{ lang._('No data in this period.') }}",
            truncated: "{{ lang._('Based on the most recent queries only.') }}", ongoing: "{{ lang._('ongoing') }}",
            emergency: "{{ lang._('Emergency stop') }}", close: "{{ lang._('Close') }}",
            confirmEmergency: "{{ lang._('This disables parental control, releases all blocked devices and stops the daemon. Your settings are kept. Continue?') }}",
            stopped: "{{ lang._('Parental control was stopped. Enable it again on the Administration page.') }}"
        };
        const reasonLabels = {bedtime: "{{ lang._('Bedtime') }}", exhausted: "{{ lang._('Time is up') }}", manual: "{{ lang._('Blocked by a parent') }}"};
        const overrideLabels = {block: T.blockDay, open: T.openDayCmd, normal: T.normalDay};
        const stateClass = {active: "label-success", idle: "label-info", inactive: "label-default",
                            bedtime: "label-warning", exhausted: "label-danger", manual: "label-danger",
                            iot: "label-primary"};
        let selected = null;
        let period = "day";
        let deepLink = window.location.hash;

        function fmt(sec) {
            sec = Math.round(sec);
            const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
            return h > 0 ? h + "h " + String(m).padStart(2, "0") + "m" : m + "m";
        }
        function fmtBytes(n) {
            if (n >= 1073741824) { return (n / 1073741824).toFixed(1) + " GB"; }
            if (n >= 1048576) { return (n / 1048576).toFixed(1) + " MB"; }
            return Math.round(n / 1024) + " KB";
        }
        function clock(ts) {
            return new Date(ts * 1000).toLocaleTimeString(undefined, {hour: "2-digit", minute: "2-digit"});
        }
        function deviceList(devices, limit) {
            return (devices || []).filter(function (d) { return d.seconds > 0; }).slice(0, limit)
                .map(function (d) { return d.name + " " + fmt(d.seconds); }).join(" \u00b7 ");
        }
        function when(ts) {
            return new Date(ts * 1000).toLocaleString(undefined, {day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit"});
        }
        function format(text) {
            const args = Array.prototype.slice.call(arguments, 1);
            return text.replace(/%[ds]/g, function () { return args.shift(); });
        }

        function command(uuid, cmd) {
            ajaxCall(svc + "group_command", {group: uuid, command: cmd}, function () {
                setTimeout(refresh, 1200);
            });
        }
        function addTime(uuid, minutes) {
            ajaxCall(svc + "add_time", {group: uuid, minutes: minutes}, function () { setTimeout(refresh, 1200); });
        }

        function extendBedtime(uuid, minutes) {
            ajaxCall(svc + "extend_bedtime", {group: uuid, minutes: minutes}, function () { setTimeout(refresh, 1200); });
        }

        // The actions menu is opened by our own handler instead of Bootstrap's dropdown plugin: on touch devices that
        // plugin puts a full-screen backdrop over the page, which swallowed the taps on the menu items.
        $(document).on("click", ".pc-menu-toggle", function (e) {
            e.stopPropagation();
            const group = $(this).closest(".btn-group");
            const wasOpen = group.hasClass("open");
            $(".btn-group.open").removeClass("open").find(".pc-menu-toggle").attr("aria-expanded", "false");
            if (!wasOpen) { group.addClass("open"); $(this).attr("aria-expanded", "true"); }
        });
        function closeMenus() {
            $(".btn-group.open").removeClass("open").find(".pc-menu-toggle").attr("aria-expanded", "false");
        }
        // a tap anywhere outside the open menu closes it (touchstart too: iOS sends no click for taps on empty space)
        $(document).on("click touchstart", function (e) {
            if (!$(e.target).closest(".btn-group.open").length) { closeMenus(); }
        });
        // choosing an action closes the menu
        $(document).on("click", ".btn-group.open .dropdown-menu a", closeMenus);

        function actionMenu(row) {
            const menu = $('<ul class="dropdown-menu">');
            [15, 30, 60].forEach(function (n) {
                menu.append($("<li>").append($('<a href="#">').text(format(T.addMinutes, n)).click(function (e) {
                    e.preventDefault(); addTime(row.uuid, n);
                })));
            });
            menu.append('<li role="separator" class="divider"></li>');
            [15, 30, 60].forEach(function (n) {
                menu.append($("<li>").append($('<a href="#">').text(format(T.extendBedtime, n)).click(function (e) {
                    e.preventDefault(); extendBedtime(row.uuid, n);
                })));
            });
            menu.append('<li role="separator" class="divider"></li>');
            const items = [
                [T.blockDay, function () { stdDialogConfirm(T.blockDay, T.confirmBlock, T.yes, T.no, function () { command(row.uuid, "block_day"); }); }],
                [T.openDayCmd, function () { command(row.uuid, "open_day"); }],
                [T.normalDay, function () { command(row.uuid, "normal_day"); }]
            ];
            items.forEach(function (it) {
                menu.append($("<li>").append($('<a href="#">').text(it[0]).click(function (e) { e.preventDefault(); it[1](); })));
            });
            menu.append('<li role="separator" class="divider"></li>');
            menu.append($("<li>").append($('<a href="#">').text(T.resetCounters).click(function (e) {
                e.preventDefault();
                stdDialogConfirm(T.resetCounters, T.confirmReset, T.yes, T.no, function () { command(row.uuid, "reset_counters"); });
            })));
            return $('<div class="btn-group">')
                .append($('<button type="button" class="btn btn-xs btn-default dropdown-toggle pc-menu-toggle" aria-haspopup="true">')
                    .prop("disabled", !row.enabled).text(T.actions + " ").append('<span class="caret"></span>'))
                .append(menu);
        }

        function loadUsage() {
            ajaxGet(svc + "usage", {}, function (data) {
                $("#usage_warning").toggleClass("hidden", !!data.running);
                const be = data.backend;
                const box = $("#backend_status").addClass("hidden");
                if (be && be.state !== "disabled") {
                    const cls = {ok: "alert-success", pending: "alert-warning"}[be.state] || "alert-danger";
                    const label = {ok: T.okLabel, pending: T.pendingLabel}[be.state] || T.errorLabel;
                    box.removeClass("hidden alert-success alert-danger alert-warning").addClass(cls)
                        .text(T.backend + ": " + label + " - " + be.message +
                              ((be.warnings || []).length ? " (" + be.warnings.join("; ") + ")" : ""));
                }
                const dates = data.dates || [];
                const today = dates[dates.length - 1];
                const body = $("#usage_table tbody").empty();
                (data.rows || []).forEach(function (row) {
                    const used = row.history[today] || 0;
                    let budget = T.unlimited, remaining = "-";
                    if (row.limit !== null) {
                        budget = fmt(row.limit) + (row.extra > 0 ? " (+" + fmt(row.extra) + ")" : "");
                        remaining = fmt(Math.max(0, row.limit + row.extra - used));
                    }
                    const iot = row.kind === "iot";
                    const state = row.enabled ? (iot ? "iot" : row.state) : "disabled";
                    const status = $("<td>").append($('<span class="label">')
                        .addClass(stateClass[state] || "label-default").text(T[state] || "-"));
                    if (row.enabled && row.grace) {
                        status.append(" ").append($('<span class="label label-info">').text(
                            format(T.graceLabel, new Date(row.grace * 1000).toLocaleTimeString(undefined, {hour: "2-digit", minute: "2-digit"}))));
                    }
                    if (row.enabled && row.override === "open") {
                        status.append(" ").append($('<span class="label label-info">').text(T.openDay));
                    }
                    const link = $('<a class="group-link">').text(row.name).click(function () { selectGroup(row.uuid, row.name); });
                    const cell = function (label, content, cls) {
                        return $("<td>").attr("data-label", label).addClass(cls || "").append(content);
                    };
                    body.append($("<tr>")
                        .append(cell(T.group, $("<div>").append(link).append(
                            $('<div class="pc-devices small text-muted">').text(iot ? "" : deviceList(row.devices, 3))), "pc-title"))
                        .append(status.attr("data-label", T.status))
                        .append(cell(T.today, iot ? "-" : fmt(used), iot ? "today pc-na" : "today"))
                        .append(cell(T.budget, iot ? "-" : budget, iot ? "pc-na" : ""))
                        .append(cell(T.remaining, iot ? "-" : remaining, iot ? "pc-na" : ""))
                        .append(cell(T.actions, iot ? "" : actionMenu(row), "pc-actions")));
                });
                if (!(data.rows || []).length) {
                    body.append($("<tr>").append($('<td colspan="6">').text(T.none)));
                }
                applyDeepLink(data.rows);
            });
        }

        function loadRequests() {
            ajaxGet(svc + "requests", {}, function (data) {
                const body = $("#req_table tbody").empty();
                const rows = data.rows || [];
                const pending = rows.filter(function (r) { return r.status === "pending"; }).length;
                $("#req_badge").text(pending).toggleClass("hidden", pending === 0);
                $("#overview_root").toggleClass("has-pending", pending > 0);
                document.title = (pending ? "(" + pending + ") " : "") + baseTitle;
                rows.forEach(function (r) {
                    const cls = {pending: "label-warning", approved: "label-success", rejected: "label-danger", denied: "label-danger"}[r.status] || "label-default";
                    const actions = $("<td>").attr("data-label", T.lblDecision).addClass("pc-actions pc-req-actions");
                    if (r.status === "pending") {
                        actions.append($('<button type="button" class="btn btn-xs btn-success">')
                            .text(T.approve).click(function () { decide(r.id, "approve"); }));
                        actions.append($('<button type="button" class="btn btn-xs btn-danger">')
                            .text(T.reject).click(function () { decide(r.id, "deny"); }));
                    }
                    const kind = r.kind === "bedtime" ? T.kindBedtime : T.kindTime;
                    body.append($("<tr>").toggleClass("pc-pending", r.status === "pending")
                        .append($("<td>").attr("data-label", T.lblWhen).text(when(r.created)))
                        .append($("<td>").attr("data-label", T.group).addClass("pc-title").text(r.name))
                        .append($("<td>").attr("data-label", T.lblRequested).text(format(T.minutesShort, r.minutes) + " (" + kind + ")"))
                        .append($("<td>").attr("data-label", T.status).append($('<span class="label">').addClass(cls)
                            .text(T[r.status === "denied" ? "rejected" : r.status] || r.status)))
                        .append(actions));
                });
                if (!rows.length) {
                    body.append($("<tr>").append($('<td colspan="5">').text(T.noRequests)));
                }
            });
        }
        function decide(id, decision) {
            ajaxCall(svc + "resolve_request", {id: id, decision: decision}, function () {
                setTimeout(refresh, 1500);
            });
        }

        /* ---------- group details ---------- */

        function selectGroup(uuid, name) {
            selected = {uuid: uuid, name: name};
            if (window.history && window.history.replaceState) { window.history.replaceState(null, "", "#group=" + uuid); }
            $("#group_detail").removeClass("hidden");
            $("#detail_title").text(format(T.details, name));
            $("html, body").animate({scrollTop: $("#group_detail").offset().top - 80}, 200);
            loadStats();
        }
        $(document).on("click", "#period_buttons button", function () {
            period = $(this).data("period");
            $("#period_buttons button").removeClass("active");
            $(this).addClass("active");
            loadStats();
        });

        function fillTable(selector, rows, cells, emptyText, cols, labels) {
            const body = $(selector + " tbody").empty();
            rows.forEach(function (r) {
                const tr = $("<tr>");
                cells(r).forEach(function (c, i) { tr.append($("<td>").attr("data-label", labels ? labels[i] : null).append(c)); });
                body.append(tr);
            });
            if (!rows.length) { body.append($("<tr>").append($("<td>").attr("colspan", cols).text(emptyText))); }
        }

        // deep links: #requests scrolls to the requests, #group=<uuid> opens the details of one group
        function applyDeepLink(rows) {
            const link = deepLink;
            deepLink = null;
            if (link === "#requests") {
                $("html, body").animate({scrollTop: $("#sec_requests").offset().top - 70}, 200);
                return;
            }
            const m = /^#group=([0-9a-fA-F-]{36})$/.exec(link || "");
            if (m) {
                const row = (rows || []).filter(function (r) { return r.uuid === m[1].toLowerCase(); })[0];
                if (row) { selectGroup(row.uuid, row.name); }
            }
        }

        function describe(e) {
            switch (e.kind) {
                case "blocked": return T.blocked + " (" + (reasonLabels[e.reason] || e.reason) + ")" +
                    ((e.by_device || []).length ? " \u2013 " + e.by_device.map(function (r) { return r[0] + " " + fmt(r[1]); }).join(", ") : "");
                case "session": return format(T.sessionText, e.device, clock(e.start), clock(e.end), fmt(e.end - e.start), fmtBytes(e.bytes));
                case "released": return T.released;
                case "request": return format(e.request_kind === "bedtime" ? T.requestedBedtime : T.requested, e.minutes);
                case "bedtime_extended": return format(T.bedtimeExtended, e.minutes);
                case "request_resolved": return format(T.requestResolved, T[e.status] || e.status, e.minutes);
                case "time_added": return format(T.timeAdded, e.minutes);
                case "override": return T.dayControl + ": " + (overrideLabels[e.mode] || e.mode);
                case "reset": return T.countersReset;
                default: return e.kind;
            }
        }

        function loadStats() {
            if (!selected) { return; }
            ajaxGet(svc + "stats", {group: selected.uuid, period: period}, function (d) {
                if (d.status !== "ok") { $("#detail_total").text(d.message || ""); return; }
                $("#detail_total").text(T.total + ": " + fmt(d.total));
                const max = Math.max.apply(null, d.usage.map(function (u) { return u[1]; }).concat([1]));
                fillTable("#usage_days", d.usage, function (u) {
                    return [u[0], $("<div>").append($("<div>").text(fmt(u[1]))).append($('<div class="progress">').append(
                        $('<div class="progress-bar">').css("width", Math.round(100 * u[1] / max) + "%"))),
                        deviceList((d.device_days || {})[u[0]], 4)];
                }, T.noData, 3, [T.lblDate, T.lblTime, T.lblDevices]);
                fillTable("#devices_table", d.devices || [], function (x) {
                    return [x.name, fmt(x.seconds), fmtBytes(x.bytes), x.active_seconds > 0 ? x.rate_kb_min + " KB/min" : "-"];
                }, T.noData, 4, [T.lblDevice, T.lblTime, T.lblTraffic, T.lblRate]);
                const note = d.queries_available ? (d.truncated ? T.truncated : "") : d.queries_note;
                $(".queries_note").text(note);
                fillTable("#apps_table", d.apps || [], function (a) { return [a.name, a.count]; }, T.noData, 2);
                fillTable("#sites_table", d.sites || [], function (s) {
                    return [s.domain, s.count, s.blocked ? $('<span class="label label-danger">').text(s.blocked) : ""];
                }, T.noData, 3);
                fillTable("#blocks_table", d.blocks || [], function (b) {
                    return [when(b.start), b.end ? when(b.end) : T.ongoing, fmt(b.duration), reasonLabels[b.reason] || b.reason];
                }, T.noData, 4, [T.lblStart, T.lblEnd, T.lblDuration, T.lblReason]);
                const activity = (d.events || []).map(function (e) { return {ts: e.ts, text: describe(e)}; })
                    .concat((d.queries || []).map(function (q) {
                        return {ts: q.ts, text: format(q.blocked ? T.blockedQuery : T.visited, q.domain)};
                    }));
                activity.sort(function (a, b) { return b.ts - a.ts; });
                fillTable("#activity_table", activity.slice(0, 50), function (a) { return [when(a.ts), a.text]; }, T.noData, 2);
            });
        }

        $(".emergencyAct").click(function () {
            stdDialogConfirm(T.emergency, T.confirmEmergency, T.yes, T.no, function () {
                ajaxCall(svc + "emergency", {}, function () {
                    stdDialogInform(T.emergency, T.stopped, T.close);
                    setTimeout(refresh, 1500);
                });
            });
        });

        function refresh() {
            loadUsage();
            loadRequests();
            if (selected) { loadStats(); }
        }
        refresh();
        setInterval(refresh, 15000);
        // a phone browser that comes back to the foreground shows current data right away
        $(document).on("visibilitychange", function () { if (!document.hidden) { refresh(); } });
    });
</script>

<div id="overview_root" class="pc-root">
    <div id="sec_groups" class="content-box">
        <div class="col-md-12" style="padding-top: 1em;">
            <button type="button" class="btn btn-danger btn-sm pull-right emergencyAct hidden-xs" style="margin-bottom: 0.5em;">
                <span class="fa fa-stop-circle fa-fw"></span> {{ lang._('Emergency stop') }}</button>
            <div id="usage_warning" class="alert alert-warning hidden">
                {{ lang._('The daemon is not running; the status shown is not current. Enable the plugin on the Administration page and click Apply.') }}
            </div>
            <div id="backend_status" class="alert hidden"></div>
            <table id="usage_table" class="table table-striped table-condensed pc-cards">
    <thead><tr><th>{{ lang._('Group') }}</th><th>{{ lang._('Status') }}</th><th>{{ lang._('Today') }}</th><th>{{ lang._('Budget') }}</th><th>{{ lang._('Remaining') }}</th><th>{{ lang._('Actions') }}</th></tr></thead>
    <tbody></tbody>
</table>

            <p class="text-muted">{{ lang._('Time used is the time during which at least one device of the group had network traffic. Simultaneous use of several devices counts once. It is an approximation of screen time. Click a group for details.') }}</p>
        </div>
    </div>

    <div id="sec_requests" class="content-box">
        <div class="col-md-12" style="padding-bottom: 0.5em;">
            <h4>{{ lang._('Requests for extra time') }} <span id="req_badge" class="badge hidden"></span></h4>
            <table id="req_table" class="table table-striped table-condensed pc-cards">
    <thead><tr><th>{{ lang._('When') }}</th><th>{{ lang._('Group') }}</th><th>{{ lang._('Requested') }}</th><th>{{ lang._('Status') }}</th><th>{{ lang._('Decision') }}</th></tr></thead>
    <tbody></tbody>
</table>

        </div>
    </div>

    <div id="group_detail" class="content-box hidden" style="padding-bottom: 1.5em;">
        <div class="col-md-12">
            <h3 id="detail_title" style="margin-bottom: 0.3em;"></h3>
            <div class="btn-group" id="period_buttons" role="group">
                <button type="button" class="btn btn-default active" data-period="day">{{ lang._('Day') }}</button>
                <button type="button" class="btn btn-default" data-period="week">{{ lang._('Week') }}</button>
                <button type="button" class="btn btn-default" data-period="month">{{ lang._('Month') }}</button>
            </div>
            <span id="detail_total" class="text-muted" style="margin-left: 1em;"></span>

            <h4>{{ lang._('Time used per day') }}</h4>
            <table id="usage_days" class="table table-striped table-condensed pc-cards">
    <thead><tr><th>{{ lang._('Date') }}</th><th>{{ lang._('Time') }}</th><th>{{ lang._('Devices') }}</th></tr></thead>
    <tbody></tbody>
</table>

            <h4>{{ lang._('Time per device') }}</h4>
            <table id="devices_table" class="table table-striped table-condensed pc-cards">
    <thead><tr><th>{{ lang._('Device') }}</th><th>{{ lang._('Time') }}</th><th>{{ lang._('Traffic') }}</th><th>{{ lang._('Rate while active') }}</th></tr></thead>
    <tbody></tbody>
</table>
            <p class="text-muted">{{ lang._('Used time is split equally when several devices are active at the same time. Traffic is all traffic of the device. The rate is the average speed while the device counted as active: compare it with the activity threshold in the settings.') }}</p>

            <div class="row">
                <div class="col-md-6">
                    <h4>{{ lang._('Most used apps') }}</h4>
                    <table id="apps_table" class="table table-striped table-condensed">
    <thead><tr><th>{{ lang._('App') }}</th><th>{{ lang._('Queries') }}</th></tr></thead>
    <tbody></tbody>
</table>

                </div>
                <div class="col-md-6">
                    <h4>{{ lang._('Most visited sites') }}</h4>
                    <table id="sites_table" class="table table-striped table-condensed">
    <thead><tr><th>{{ lang._('Site') }}</th><th>{{ lang._('Queries') }}</th><th>{{ lang._('Blocked') }}</th></tr></thead>
    <tbody></tbody>
</table>

                </div>
            </div>
            <p class="text-muted queries_note"></p>

            <h4>{{ lang._('Block history') }}</h4>
            <table id="blocks_table" class="table table-striped table-condensed pc-cards">
    <thead><tr><th>{{ lang._('Start') }}</th><th>{{ lang._('End') }}</th><th>{{ lang._('Duration') }}</th><th>{{ lang._('Reason') }}</th></tr></thead>
    <tbody></tbody>
</table>

            <h4>{{ lang._('Most recent activity') }}</h4>
            <table id="activity_table" class="table table-striped table-condensed">
    <thead><tr><th>{{ lang._('When') }}</th><th>{{ lang._('What') }}</th></tr></thead>
    <tbody></tbody>
</table>

        </div>
    </div>

    <div id="sec_emergency" class="content-box visible-xs-block" style="padding: 1em;">
        <button type="button" class="btn btn-danger btn-block emergencyAct">
            <span class="fa fa-stop-circle fa-fw"></span> {{ lang._('Emergency stop') }}</button>
    </div>
</div>

// Runs the page scripts of the Volt views in jsdom with stubs for opnsense.js, bootstrap and bootgrid.
//  * Administration: "Add known devices" must work, even when bootgrid moves/clones the tfoot buttons later.
//  * Overview: group rows are clickable and open a detail panel; day controls call the API.
const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const VIEWS = path.join(__dirname, '..', '..', 'src', 'opnsense', 'mvc', 'app', 'views', 'OPNsense', 'ParentalControl');
const langStrings = (text) => text.replace(/\{\{\s*lang\._\('((?:[^'\\]|\\.)*)'\)\s*\}\}/g, (m, t) => t.replace(/\\'/g, "'"));

function load(file) {
  const source = fs.readFileSync(path.join(VIEWS, file), 'utf8');
  const script = langStrings(source.match(/<script>([\s\S]*?)<\/script>/)[1]);
  const markup = langStrings(source.replace(/<script>[\s\S]*?<\/script>/, '').replace(/<style>[\s\S]*?<\/style>/, '')
    .replace(/\{\{\s*partial\([^}]*\)\s*\}\}/g, ''));
  return {script, markup};
}

// The real Bootstrap 3 dropdown plugin, in a window that behaves like a touch device (a phone).
function loadBootstrapDropdown(w) {
  w.document.documentElement.ontouchstart = null;
  w.eval(fs.readFileSync(require.resolve('bootstrap/js/dropdown.js'), 'utf8'));
}

function boot(file, canned, mode, url) {
  const {script, markup} = load(file);
  const dom = new JSDOM('<head><title>Parental Control</title></head><body>' + markup + '</body>',
    {runScripts: 'outside-only', pretendToBeVisual: true, url: url || 'http://localhost/ui/parentalcontrol/overview'});
  const w = dom.window;
  const $ = require('jquery')(w);
  w.$ = w.jQuery = $;
  loadBootstrapDropdown(w);
  const calls = [];
  const relocate = (table) => {
    const bar = $('<div class="actionBar"></div>').insertBefore(table);
    table.find('tfoot button').each(function () { bar.append($(this).clone()); });
    table.find('tfoot').remove();
  };
  $.fn.modal = function (arg) { calls.push('modal:' + arg); return this; };
  $.fn.selectpicker = function () { return this; };
  $.fn.bootgrid = function () { return this; };
  $.fn.animate = function (props) { calls.push('animate:' + JSON.stringify(props)); return this; };
  $.fn.UIBootgrid = function () {
    if (mode === 'relocate') { relocate($(this)); }
    if (mode === 'late-relocate') { const t = $(this); setTimeout(() => relocate(t), 5); }
    return this;
  };
  w.mapDataToFormUI = () => $.Deferred().resolve();
  w.saveFormToEndpoint = (url, form, ok) => { calls.push('SAVE ' + url + ' ' + form); ok(); };
  w.stdDialogInform = () => {};
  w.stdDialogConfirm = (title, message, yes, no, cb) => { calls.push('confirm:' + title); cb(); };
  w.ajaxGet = (url, data, cb) => { calls.push('GET ' + url + ' ' + JSON.stringify(data)); cb(canned[url] || {}); };
  w.ajaxCall = (url, data, cb) => { calls.push('POST ' + url + ' ' + JSON.stringify(data)); cb(canned[url] || {}); };
  w.eval('(function(){' + script.replace('$(document).ready(function () {', 'jQuery(function () {') + '})()');
  return {w, $, calls};
}

const ADMIN = {
  '/api/parentalcontrol/settings/known_devices': {rows: [
    {mac: '00:11:22:33:44:55', name: 'i', ips: ['192.168.68.130'], sources: ['reservation']},
    {mac: '14:14:16:38:44:d8', name: 'tv_1', ips: ['192.168.68.122'], sources: ['reservation', 'active']}]},
  '/api/parentalcontrol/settings/search_group/': {rows: [{uuid: 'g1', name: 'Kids'}]},
  '/api/parentalcontrol/settings/add_known_devices/': {result: 'saved', added: 1},
};

function adminScenario(mode) {
  return new Promise((resolve) => {
    const {w, $, calls} = boot('administration.volt', ADMIN, mode);
    setTimeout(() => {
      $('#addKnownBtn').trigger('click');
      assert(calls.includes('modal:show'), mode + ': dialog does not open');
      assert.strictEqual($('#known_table tbody tr').length, 2, mode + ': devices not shown');
      assert.strictEqual($('#known_group option').length, 1, mode + ': groups not shown');
      assert(/Reservation, Active/.test($('#known_table tbody tr').eq(1).text()), mode + ': source labels missing');
      $('#known_table .known_pick').first().prop('checked', true);
      $('#known_group').val('g1');
      $('#known_add').trigger('click');
      const post = calls.find((c) => c.startsWith('POST /api/parentalcontrol/settings/add_known_devices/'));
      assert(post, mode + ': no add_known_devices call');
      assert(post.includes('"mac":"00:11:22:33:44:55"') && post.includes('"group":"g1"'), mode + ': wrong data');
      if (mode === 'plain') {
        calls.length = 0;
        $('#saveAct').trigger('click');
        assert(calls.includes('SAVE /api/parentalcontrol/settings/set frm_general_settings'), 'Save did not post the General form');
        calls.length = 0;
        $('#applyAct').trigger('click');
        const saveAt = calls.findIndex((c) => c.startsWith('SAVE '));
        const applyAt = calls.findIndex((c) => c.startsWith('POST /api/parentalcontrol/service/reconfigure'));
        assert(saveAt >= 0 && applyAt > saveAt, 'Apply must save the General tab first, then reconfigure: ' + calls.join(' | '));
        $('#cleanupBackendAct').trigger('click');
        assert(calls.includes('confirm:Remove items from filter backend'), 'cleanup was not confirmed');
        assert(calls.some((c) => c.startsWith('POST /api/parentalcontrol/service/cleanup_backend')), 'cleanup not sent');
      }
      console.log('ok  administration ' + mode);
      w.close();
      resolve();
    }, 60);
  });
}

const OVERVIEW = {
  '/api/parentalcontrol/service/usage': {running: true, dates: ['2026-10-20', '2026-10-21'], backend: {state: 'ok', message: 'AdGuard Home v0.107', warnings: []},
    rows: [{uuid: 'g1', name: 'Kids', enabled: true, state: 'exhausted', limit: 3600, extra: 0, override: null,
            history: {'2026-10-20': 100, '2026-10-21': 3600}, grace: 1760003600,
            devices: [{name: 'iPad', mac: 'a0', seconds: 3000, bytes: 1288490188}, {name: 'Laptop', mac: 'b0', seconds: 600, bytes: 5000}]},
           {uuid: 'g2', name: 'Smart home', enabled: true, state: 'inactive', kind: 'iot', limit: null, extra: 0, override: null,
            history: {'2026-10-20': 0, '2026-10-21': 0}}]},
  '/api/parentalcontrol/service/requests': {rows: [{id: 'abc123', name: 'Kids', minutes: 30, status: 'pending', created: 1760000000}]},
  '/api/parentalcontrol/service/stats': {status: 'ok', total: 3700, usage: [['2026-10-20', 100], ['2026-10-21', 3600]],
    apps: [{name: 'YouTube', count: 5}], sites: [{domain: 'youtube.com', count: 7, blocked: 0}, {domain: 'ads.net', count: 2, blocked: 2}],
    blocks: [{start: 1760000000, end: null, duration: 60, reason: 'bedtime'}],
    devices: [{mac: 'a0', name: 'iPad', seconds: 3000, active_seconds: 3000, bytes: 1288490188, rate_kb_min: 600},
              {mac: 'b0', name: 'Laptop', seconds: 600, active_seconds: 0, bytes: 5000, rate_kb_min: 0}],
    device_days: {'2026-10-21': [{name: 'iPad', seconds: 3000}, {name: 'Laptop', seconds: 600}]},
    events: [{ts: 1760000100, kind: 'override', mode: 'block'}, {ts: 1760000200, kind: 'request_resolved', status: 'approved', minutes: 30},
             {ts: 1760002400, kind: 'session', device: 'iPad', start: 1760000000, end: 1760002400, bytes: 536870912},
             {ts: 1760002500, kind: 'blocked', reason: 'exhausted', by_device: [['iPad', 3000], ['Laptop', 600]]}],
    queries: [{ts: 1760000300, domain: 'tiktok.com', blocked: true}], queries_available: true, truncated: false, queries_note: ''},
};

function overviewScenario() {
  return new Promise((resolve) => {
    const {w, $, calls} = boot('overview.volt', OVERVIEW, 'plain');
    setTimeout(() => {
      assert(/Time is up \(blocked\)/.test($('#usage_table tbody').text()), 'status label missing');
      assert(/Bedtime extended until/.test($('#usage_table tbody').text()), 'extension label missing');
      assert(!$('#backend_status').hasClass('hidden'), 'backend status hidden');
      // phone layout: every cell carries its label, open requests are flagged and the page title shows the count
      const labels = $('#usage_table tbody tr').first().find('td').map((i, el) => $(el).attr('data-label')).get();
      assert.deepStrictEqual(labels, ['Group', 'Status', 'Today', 'Budget', 'Remaining', 'Actions']);
      assert($('#overview_root').hasClass('has-pending'), 'pending requests not flagged');
      assert($('#req_table tbody tr').first().hasClass('pc-pending'), 'pending request row not flagged');
      assert.strictEqual(w.document.title, '(1) Parental Control', 'page title should show the number of open requests');
      assert.strictEqual($('.emergencyAct').length, 2, 'desktop and mobile emergency buttons');
      const iotRow = $('#usage_table tbody tr').filter(function () { return /Smart home/.test($(this).text()); });
      assert(/No internet \(IoT\)/.test(iotRow.text()), 'IoT status label missing');
      assert.strictEqual(iotRow.find('.dropdown-toggle').length, 0, 'IoT rows must have no action menu');
      const kidsRow = $('#usage_table tbody tr').filter(function () { return /Kids/.test($(this).text()); });
      assert(/iPad 50m/.test(kidsRow.find('.pc-devices').text()) && /Laptop 10m/.test(kidsRow.find('.pc-devices').text()),
             'the devices that used the time are not shown under the group: ' + kidsRow.find('.pc-devices').text());
      assert.strictEqual(iotRow.find('.pc-devices').text(), '', 'IoT rows show no devices');
      assert($('#req_table .btn-success').length === 1, 'request buttons missing');
      assert($('#group_detail').hasClass('hidden'), 'detail panel should start hidden');

      $('.group-link').first().trigger('click');
      assert.strictEqual(w.location.hash, '#group=' + 'g1', 'selecting a group should update the link');
      assert(!$('#group_detail').hasClass('hidden'), 'detail panel did not open');
      assert(/Kids/.test($('#detail_title').text()), 'detail title wrong');
      assert(calls.some((c) => c.startsWith('GET /api/parentalcontrol/service/stats') && c.includes('"period":"day"')), 'stats not requested');
      assert.strictEqual($('#apps_table tbody tr').length, 1, 'apps not shown');
      assert.strictEqual($('#sites_table tbody tr').length, 2, 'sites not shown');
      assert.strictEqual($('#blocks_table tbody tr').length, 1, 'block history not shown');
      assert.strictEqual($('#devices_table tbody tr').length, 2, 'device table not shown');
      const deviceRows = $('#devices_table tbody tr').map((i, el) => $(el).text()).get();
      assert(/iPad.*50m.*1\.2 GB.*600 KB\/min/.test(deviceRows[0]), 'device row wrong: ' + deviceRows[0]);
      assert(/Laptop.*10m.*5 KB.*-/.test(deviceRows[1]), 'device row wrong: ' + deviceRows[1]);
      const deviceLabels = $('#devices_table tbody tr').first().find('td').map((i, el) => $(el).attr('data-label')).get();
      assert.deepStrictEqual(deviceLabels, ['Device', 'Time', 'Traffic', 'Rate while active']);
      assert(/iPad 50m \u00b7 Laptop 10m/.test($('#usage_days tbody tr').last().text()), 'devices per day missing');
      const activity = $('#activity_table tbody').text();
      assert(/iPad was active from .* to .* \(40m, 512\.0 MB\)/.test(activity), 'session text missing: ' + activity);
      assert(/Blocked \(Time is up\) \u2013 iPad 50m, Laptop 10m/.test(activity), 'blocked detail missing: ' + activity);
      assert(/Visited|Blocked: tiktok\.com/.test(activity) && /Day control: Block for today/.test(activity) &&
             /Request Approved \(30 minutes\)/.test(activity), 'activity wrong: ' + activity);

      $('#period_buttons button[data-period="week"]').trigger('click');
      assert(calls.some((c) => c.startsWith('GET /api/parentalcontrol/service/stats') && c.includes('"period":"week"')), 'period change ignored');

      // the actions menu on a touch device: opens by tap, creates no backdrop layer and the items work
      const toggle = $('.pc-menu-toggle').first();
      const menuGroup = toggle.closest('.btn-group');
      toggle.trigger('click');
      assert(menuGroup.hasClass('open'), 'the actions menu did not open');
      assert.strictEqual(toggle.attr('aria-expanded'), 'true');
      assert.strictEqual($('.dropdown-backdrop').length, 0, 'a touch backdrop must never exist: it swallows taps on the menu');
      calls.length = 0;
      $('.dropdown-menu a:contains("Add 60 minutes")').first().trigger('click');
      assert(calls.some((c) => c.includes('add_time') && c.includes('"minutes":60') && c.includes('"group":"g1"')), 'Add 60 minutes was not sent');
      assert(!menuGroup.hasClass('open'), 'the menu should close after choosing an action');
      toggle.trigger('click');
      assert(menuGroup.hasClass('open'));
      $('body').trigger('click');
      assert(!menuGroup.hasClass('open'), 'a tap outside the menu should close it');
      assert.strictEqual(toggle.attr('aria-expanded'), 'false');
      toggle.trigger('click');
      $('body').trigger('touchstart');
      assert(!menuGroup.hasClass('open'), 'touching outside the menu should close it (iOS sends no click there)');
      toggle.trigger('click');
      toggle.trigger('touchstart');
      assert(menuGroup.hasClass('open'), 'touching the toggle itself must not close the menu before its click');
      $('.dropdown-menu a:contains("Open for today")').first().trigger('click');
      assert(calls.some((c) => c.includes('group_command') && c.includes('"command":"open_day"')), 'open day not sent');
      $('.dropdown-menu a:contains("Block for today")').first().trigger('click');
      assert(calls.includes('confirm:Block for today') && calls.some((c) => c.includes('"command":"block_day"')), 'block day not confirmed/sent');
      $('.dropdown-menu a:contains("Reset the counters of today")').first().trigger('click');
      assert(calls.some((c) => c.includes('"command":"reset_counters"')), 'reset not sent');
      $('.dropdown-menu a:contains("Extend bedtime by 30 minutes")').first().trigger('click');
      assert(calls.some((c) => c.includes('extend_bedtime') && c.includes('"minutes":30')), 'extend bedtime not sent');
      assert(/Stay online longer/.test($('#req_table tbody').text()) || /Extra time/.test($('#req_table tbody').text()), 'request type missing');
      $('.dropdown-menu a:contains("Add 30 minutes")').first().trigger('click');
      assert(calls.some((c) => c.includes('add_time') && c.includes('"minutes":30')), 'add time not sent');
      $('.emergencyAct').first().trigger('click');
      assert(calls.includes('confirm:Emergency stop'), 'emergency stop was not confirmed');
      assert(calls.some((c) => c.startsWith('POST /api/parentalcontrol/service/emergency')), 'emergency stop not sent');
      const before = calls.filter((c) => c.startsWith('GET /api/parentalcontrol/service/usage')).length;
      w.document.dispatchEvent(new w.Event('visibilitychange'));
      const after = calls.filter((c) => c.startsWith('GET /api/parentalcontrol/service/usage')).length;
      assert(after > before, 'returning to the page should refresh the data');
      console.log('ok  overview');
      w.close();
      resolve();
    }, 80);
  });
}

function deepLinkScenario(hash, check) {
  return new Promise((resolve) => {
    const {w, $, calls} = boot('overview.volt', OVERVIEW, 'plain', 'http://localhost/ui/parentalcontrol/overview' + hash);
    setTimeout(() => { check($, calls); console.log('ok  overview deep link ' + hash); w.close(); resolve(); }, 80);
  });
}

// Control: why the page does not use Bootstrap's dropdown plugin. On a touch device it covers the page with a
// full-screen backdrop; with the menu in the normal flow that layer ends up above the menu items.
function backdropControl() {
  const dom = new JSDOM('<body><div class="btn-group"><button class="btn dropdown-toggle" data-toggle="dropdown">x</button>' +
    '<ul class="dropdown-menu"><li><a href="#">item</a></li></ul></div></body>', {runScripts: 'outside-only', pretendToBeVisual: true});
  const w = dom.window;
  const $ = require('jquery')(w);
  w.$ = w.jQuery = $;
  loadBootstrapDropdown(w);
  $('.dropdown-toggle').trigger('click');
  assert.strictEqual($('.dropdown-backdrop').length, 1, 'control: Bootstrap should create a backdrop on a touch device');
  console.log('ok  control: the Bootstrap dropdown creates a touch backdrop (why we use our own toggle)');
  w.close();
}

(async () => {
  backdropControl();
  for (const mode of ['plain', 'relocate', 'late-relocate']) { await adminScenario(mode); }
  await overviewScenario();
  await deepLinkScenario('#requests', ($, calls) => {
    assert(calls.some((c) => c.startsWith('animate:')), '#requests should scroll to the requests');
    assert($('#group_detail').hasClass('hidden'), '#requests must not open a group');
  });
  await deepLinkScenario('#group=' + 'g1', ($, calls) => {
    assert(OVERVIEW['/api/parentalcontrol/service/usage'].rows.length > 0);
  });
  await deepLinkScenario('#group=nothing', ($) => {
    assert($('#group_detail').hasClass('hidden'), 'an unknown group link must be ignored');
  });
  process.exit(0);
})().catch((err) => { console.error('FAIL', err.message); process.exit(1); });

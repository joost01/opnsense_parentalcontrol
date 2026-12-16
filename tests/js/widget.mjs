// Runs the dashboard widget in jsdom with a stub of OPNsense's BaseWidget and the ajax helpers.
// OPNsense loads BaseWidget.js with a plain script tag: it defines a global class without
// module exports, and the dashboard manager instantiates widgets with a config and hands the
// metadata translations over with setTranslations(). The stub below mirrors exactly that, so
// this test fails if the widget ever imports BaseWidget as a module again.
import { JSDOM } from 'jsdom';
import { createRequire } from 'module';
import { pathToFileURL, fileURLToPath } from 'url';
import assert from 'assert';
import fs from 'fs';
import os from 'os';
import path from 'path';

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
const widgets = path.join(here, '..', '..', 'src', 'opnsense', 'www', 'js', 'widgets');

// the strings of the widget come from its metadata file, exactly as OPNsense hands them to the widget
const meta = fs.readFileSync(path.join(widgets, 'Metadata', 'ParentalControl.xml'), 'utf8');
const block = meta.match(/<translations>([\s\S]*?)<\/translations>/)[1];
const translations = {};
for (const m of block.matchAll(/<(\w+)>([^<]*)<\/\1>/g)) { translations[m[1]] = m[2]; }

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'widget-'));
fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
fs.copyFileSync(path.join(widgets, 'ParentalControl.js'), path.join(tmp, 'ParentalControl.js'));

const dom = new JSDOM('<body></body>', { pretendToBeVisual: true });
const $ = require('jquery')(dom.window);
globalThis.$ = $;
globalThis.document = dom.window.document;
globalThis.BaseWidget = class BaseWidget {
    constructor(config) { this.config = config; this.translations = {}; }
    setTranslations(translations) { this.translations = translations; }
};
const { default: Widget } = await import(pathToFileURL(path.join(tmp, 'ParentalControl.js')).href);

const USAGE = { running: true, dates: ['2026-10-20', '2026-10-21'], rows: [
  { uuid: 'g1', name: 'Kids', enabled: true, state: 'exhausted', kind: 'standard', limit: 3600, extra: 900,
    history: { '2026-10-21': 3000 } },
  { uuid: 'g2', name: 'Teens', enabled: true, state: 'active', kind: 'standard', limit: null, extra: 0, history: {} },
  { uuid: 'g3', name: 'Smart home', enabled: true, state: 'inactive', kind: 'iot', limit: null, extra: 0, history: {} },
  { uuid: 'g4', name: 'Old', enabled: false, state: 'inactive', kind: 'standard', limit: 600, extra: 0, history: {} }] };
const REQUESTS = { rows: [
  { id: 'abc123', name: 'Kids', minutes: 30, kind: 'bedtime', status: 'pending' },
  { id: 'def456', name: 'Teens', minutes: 15, kind: 'time', status: 'pending' },
  { id: 'old001', name: 'Kids', minutes: 15, kind: 'time', status: 'approved' }] };

function setup(usage, requests, failing) {
  const calls = [];
  const reply = (url) => (url.endsWith('/usage') ? usage : url.endsWith('/requests') ? requests : { status: 'ok' });
  globalThis.ajaxGet = (url, data, cb) => { calls.push('GET ' + url); cb(failing ? null : reply(url), failing ? 'error' : 'success'); };
  globalThis.ajaxCall = (url, data, cb) => { calls.push('POST ' + url + ' ' + JSON.stringify(data)); cb(reply(url), 'success'); };
  // exactly how the dashboard manager builds a widget: config in the constructor,
  // metadata translations via setTranslations() right after
  const widget = new Widget({});
  widget.setTranslations(translations);
  $('body').empty().append(widget.getMarkup());
  return { widget, calls };
}

// 1. normal data
{
  const { widget, calls } = setup(USAGE, REQUESTS);
  assert.strictEqual(widget.tickTimeout, 10);
  assert.strictEqual(widget.getGridOptions().sizeToContent, 450);
  await widget.onWidgetTick();
  const rows = $('tbody tr').map((i, el) => $(el).text()).get();
  assert.strictEqual(rows.length, 4);
  assert(/Kids.*Time is up \(blocked\)/.test(rows[0]), rows[0]);
  assert(/25m$/.test(rows[0]), 'remaining = 3600 + 900 - 3000 = 1500 s = 25m, got: ' + rows[0]);
  assert(/Teens.*Active.*unlimited/.test(rows[1]), rows[1]);
  assert(/Smart home.*No internet \(IoT\).*-/.test(rows[2]), rows[2]);
  assert(/Old.*Disabled/.test(rows[3]), rows[3]);
  assert.strictEqual($('tbody a').first().attr('href'), '/ui/parentalcontrol/overview#group=g1');
  assert.strictEqual($('.pc-w-warning').hasClass('hidden'), true);
  assert.strictEqual($('.pc-w-request').length, 2, 'only open requests are listed');
  assert(/Open requests \(2\)/.test($('.pc-w-requests').text()));
  assert(/Kids.*30 min \(Stay online longer\)/.test($('.pc-w-request').first().text()));
  assert(/Teens.*15 min \(Extra time\)/.test($('.pc-w-request').last().text()));
  assert.strictEqual($('.pc-widget a').last().attr('href'), '/ui/parentalcontrol/overview#requests');
  // approving and rejecting call the API with the request id
  calls.length = 0;
  $('.pc-w-approve').first().trigger('click');
  assert(calls.includes('POST /api/parentalcontrol/service/resolve_request {"id":"abc123","decision":"approve"}'), calls.join(' | '));
  $('.pc-w-reject').last().trigger('click');
  assert(calls.includes('POST /api/parentalcontrol/service/resolve_request {"id":"def456","decision":"deny"}'), calls.join(' | '));
  console.log('ok  widget: groups, open requests and decisions');
}
// 2. no requests, daemon down, empty list
{
  const { widget } = setup({ running: false, dates: [], rows: [] }, { rows: [] });
  await widget.onWidgetTick();
  assert.strictEqual($('.pc-w-request').length, 0);
  assert(/The daemon is not running\./.test($('.pc-w-warning').text()) && !$('.pc-w-warning').hasClass('hidden'));
  assert(/No groups created yet\./.test($('tbody').text()));
  console.log('ok  widget: daemon down and no groups');
}
// 3. failing API
{
  const { widget } = setup(null, null, true);
  await widget.onWidgetTick();
  assert(/Could not load the data\./.test($('.pc-w-warning').text()), 'load failure must be visible');
  console.log('ok  widget: failing API is reported');
}
// 4. names are text, never markup
{
  const evil = { running: true, dates: ['d'], rows: [{ uuid: 'g1', name: '<img src=x onerror=alert(1)>', enabled: true, state: 'active', kind: 'standard', limit: null, extra: 0, history: {} }] };
  const { widget } = setup(evil, { rows: [{ id: 'a1', name: '<b>x</b>', minutes: 15, kind: 'time', status: 'pending' }] });
  await widget.onWidgetTick();
  assert.strictEqual($('.pc-widget img').length, 0, 'group names must not be rendered as HTML');
  assert.strictEqual($('.pc-w-request b').length, 1, 'only our own <b> exists, not the one from the name');
  console.log('ok  widget: names are escaped');
}
process.exit(0);

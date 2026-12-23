# os-parentalcontrol

Parental control for OPNsense: device groups, bedtime schedules, daily time budgets, requests for extra
time, DNS enforcement and website profiles with SafeSearch.

> **Status: community plugin, under active development.** Packages target OPNsense 26.1 and 26.7
> (FreeBSD 14.3 / 15.1) and are tested on the author's OPNsense VM. Try it on a test machine (VM) first:
> blocking features can lock devices out of the network. Issues and pull requests are welcome.

## Quick install

Add the plugin's signed package repository once (OPNsense shell — console option 8 — or SSH):

```sh
mkdir -p /usr/local/etc/pkg/keys
fetch -o /usr/local/etc/pkg/repos/ParentalControl.conf \
  https://joost01.github.io/opnsense_parentalcontrol/ParentalControl.conf
fetch -o /usr/local/etc/pkg/keys/parentalcontrol.pub \
  https://joost01.github.io/opnsense_parentalcontrol/parentalcontrol.pub
pkg update -f
```

Then install **os-parentalcontrol** under **System > Firmware > Plugins**; updates arrive through the
normal OPNsense update check. Migration from the older `os-parentalcontrol-devel` package and details:
[Install and update through the OPNsense GUI](#install-and-update-through-the-opnsense-gui).

## Features

| Feature | Status |
|---|---|
| Groups with one or more devices (by MAC address), also selectable from DHCP reservations, leases and ARP/NDP | done |
| Flexible bedtime schedules per day/week, one schedule for several groups | done |
| Daily device time per group (simultaneous use counts once), per weekday, one rule for several groups | done |
| Block a group for the rest of the day, open it for the whole day, reset the counters of today | done |
| IoT groups: devices that get no internet access at all, while the local network stays reachable | done |
| Block page ("time is up" / bedtime / blocked by a parent) in the language of the browser, with requests for extra time or to stay online longer during a bedtime (one per period), approval in the GUI, notification through ntfy or webhook | done |
| Parent can extend a bedtime by 15/30/60 minutes from the overview | done |
| DNS enforcement: all port 53 traffic (also hard-coded 8.8.8.8 and the like) is sent to your DNS filter; DoT and well-known DoH resolvers are blocked | done |
| Website profiles per age: SafeSearch, adult filter, categories, own domains | done (AdGuard Home) |
| Filter backends: AdGuard Home (full), Unbound on this firewall (SafeSearch, categories, own domains; no external DNS filter needed), Pi-hole v6 (groups and own domains, experimental) | done |
| Overview with a detail panel per group: time per day, most used apps, most visited sites, block history, recent activity (day/week/month) | done (apps and sites need the AdGuard Home query log) |
| Emergency stop (GUI and `configctl parentalcontrol emergency`), clean-up of backend items when disabling, and before removal of the package | done |
| Backup and restore of all plugin data (configuration and usage history) on the Administration page, next to the generic OPNsense backup | done |

## Pages

Under **Services > Parental Control**:

* **Overview**: status per group, day controls, requests, details per group (click a group) and the **Emergency stop**. The page is responsive and meant to be used on a phone as well (see below).
* **Administration**: General, Groups, Devices, Bedtimes, Time budgets, Website profiles and **Backup & Restore**.
* **Log File**: the log of the daemon (standard OPNsense log viewer).

## How it works

* The plugin registers a pf anchor `parentalcontrol` (filter, rdr and nat). The daemon `parentalcontrold`
  (Python) loads the rules and one pf table per group into it, so the firewall does not have to be
  reloaded for every block. Existing connections are broken when an address is blocked (`pfctl -k`).
* Devices are identified by MAC address; the daemon maps them to the current IPv4/IPv6 addresses through
  ARP/NDP.
* Time counting: every tick the elapsed time is added once per group if at least one device had more traffic
  than the activity threshold (bytes delta over the pf states). Short pauses count thanks to a grace period.
* Block page: for blocked devices pf redirects DNS and HTTP (port 80) to a small web server in the daemon
  that only listens on 127.0.0.1/::1. This also triggers the captive portal detection of Android, iOS and
  Windows. Everything else is rejected. If pf cannot load the redirect rules, the daemon falls back to
  blocking only, and logs why.
* Requests: when the time is up, a child can ask for 15/30/60 minutes of extra device time; during a bedtime it can
  ask to stay online 15/30/60 minutes longer (at most one request per configurable period, for both). An approved
  bedtime request opens a window of that length from the moment of approval; it adds no device time, a used-up
  budget still blocks, and a parent can also extend a bedtime from the Actions menu (extensions add up). The parent approves or rejects in the OPNsense GUI (behind the login) and is notified
  through ntfy or a webhook.
* DNS enforcement: on the selected interfaces (never WAN!) all DNS traffic is redirected to the first DNS
  server you enter; that server itself is excluded. If it is in the same subnet as the clients, the daemon adds
  a nat rule automatically so the replies come back through the firewall (the DNS filter then sees the firewall
  address for redirected queries; clients that use it through DHCP keep their own address).
  Devices in a group with a profile may not use their own DNS server at all (default), so the profile cannot
  be bypassed.

### IoT groups

A group with the type **IoT (no internet access)** is blocked from the internet permanently, for as long as the plugin
is enabled. The devices of the group are tracked like any other group (by MAC address), but the rule is different:
they may only reach local destinations (private, link-local, unique-local and multicast addresses), so a hub or Home
Assistant on your network keeps working while cloud access, updates and telemetry stop. Packets are dropped silently.
Bedtimes, time budgets, requests, day controls, the block page and website profiles do not apply to IoT groups.
Limitations: IPv6 global addresses count as internet (also on your own LAN), and so does the 100.64.0.0/10 range;
a device that needs the cloud to work stops working, as intended; names resolve through your local DNS server (with
DNS enforcement also for hard-coded external DNS servers).

### Filter backends

| | AdGuard Home | Unbound (this firewall) | Pi-hole v6 |
|---|---|---|---|
| Own group/client per plugin group | yes | yes (a view per group) | yes |
| SafeSearch per group | yes | yes (CNAME rewrites) | no (not available per client) |
| Adult content filter | yes | no (add a blocklist to Unbound) | through your own blocklist in a Pi-hole group |
| Categories (social, games, ...) | yes (services) | yes (built-in domain lists) | no |
| Extra blocked/allowed domains | yes | yes | yes |
| Point to existing groups in the backend | no | no | yes |
| Query log statistics | yes | no | yes (experimental) |
| External server needed | yes | no | yes |

Unbound: the plugin writes `/usr/local/etc/unbound.opnsense.d/parentalcontrol.conf` (a `view` per group, selected
by the device addresses), validates the complete configuration with `configctl unbound check` and only then
restarts Unbound. If validation fails the previous file is restored, so a mistake cannot break DNS. Clients must
use this firewall as their DNS server; with DNS enforcement enter the firewall address of the LAN as DNS server.
Unbound restarts briefly whenever the device addresses of a group change (at most once per ten seconds).

The plugin only manages its own items (clients and groups named `PC: <group>`, and a marked block of user
rules). Everything you configured yourself stays untouched. The Pi-hole integration is experimental: it is
tested against a simulated API, not yet against a real Pi-hole. To add a backend, write a module with an API
class (`__enter__`/`__exit__`, `describe()`, `test()`) and a `sync(api, desired)` function (see `pc_pihole.py`),
register it in `pc_backends.py` and add it as an option to the model.

## Finding out where the time went

When a group's time is used up, the Overview shows which device did it:

* under each group name the devices of today, most time first (for example `iPad 1h 30m · Laptop 20m`);
* in the details (click a group): **Time per device** (time, traffic and the average rate while active), the
  devices per day next to **Time used per day**, and in **Most recent activity** the sessions of each device
  (`iPad was active from 14:02 to 14:45 (43m, 1.2 GB)`) and, when the time ran out, which devices used it.

How the numbers are made: the time of a group is counted once per check, as before. That time is attributed to the
devices that caused it; when several devices are active at the same time they share it equally, so the shares add up
to the group time. The *rate while active* is the average speed of a device during the time it counted as active.
If that rate is close to the **activity threshold** (General), background traffic (updates, sync, a game that stays
connected) is probably what counts as use: raise the threshold or the grace period. Traffic below the threshold is
shown as traffic, not as time. Data is kept for 35 days and starts when you install this version.

## Use on a phone

Approvals and quick changes usually happen on a phone, so the Overview adapts to small screens:

* groups, requests and block history become cards with labelled values instead of wide tables;
* buttons and menu items are large tap targets, and Approve/Reject sit side by side;
* open requests move to the top, the page title shows their number (for example `(2) Parental Control`);
* the Emergency stop moves to the bottom of the page, away from where thumbs scroll;
* the **Actions** menu opens by tap and does not rely on Bootstrap's dropdown plugin: on touch devices that plugin
  adds a full-screen backdrop layer which swallowed the taps on the menu items;
* the data refreshes when the browser returns to the foreground.

**Shortcuts.** Open the page once on your phone (you have to be logged in to OPNsense, so reach the firewall
through your VPN or on your home network) and use "Add to Home Screen" in the browser menu. Two direct links exist:

* `https://<firewall>/ui/parentalcontrol/overview#requests` scrolls to the open requests;
* `https://<firewall>/ui/parentalcontrol/overview#group=<uuid>` opens the details of one group. Clicking a group
  updates the address, so you can bookmark exactly that view.

Notifications use the link from **General > Link to the overview page**. The plugin appends `#requests`
automatically when the link has no `#` part, so tapping a notification opens the page at the open requests.

## Dashboard widget

The plugin adds a widget **Parental Control** to the OPNsense dashboard (Lobby: Add widget). It shows the open
requests with **Approve** and **Reject** buttons, and every group with its status and remaining time; a group links
to its details and the footer to the overview. It refreshes every 10 seconds, so the Lobby is also a quick way to
approve a request from a phone. The widget uses the framework of the current dashboard (`BaseWidget`, metadata in
`www/js/widgets/Metadata/`), talks to the same API as the Overview and needs no extra permissions.

## Logging

The daemon logs to syslog as `parentalcontrold`; the **Log File** page shows `/var/log/parentalcontrol/`.
The local syslog-ng definition for that file (`syslog-local.conf`) defines **only the filter**: OPNsense's
`syslog-ng-local.conf` template generates the destination and log path for every file in `Syslog/local/`
itself. It is **not** installed blindly, because newer OPNsense versions or other files may already define it,
and a duplicate object stops syslog-ng from starting (`duplicate destination definition`). `syslog_setup.sh`
(run by the package, by `install-dev.sh` and as `configctl parentalcontrol syslogsetup`) therefore removes our
definition, regenerates the configuration, installs ours only if nothing else defines
`d_local_parentalcontrol`, validates the complete configuration with `syslog-ng --syntax-only` and rolls back
if it is rejected. Repair by hand: `configctl parentalcontrol syslogsetup`, or remove
`/usr/local/opnsense/service/templates/OPNsense/Syslog/local/parentalcontrol.conf` and run
`configctl template reload OPNsense/Syslog && service syslog-ng restart`.

## Emergency stop and clean-up

* **Emergency stop** (Overview page, or `configctl parentalcontrol emergency` from a shell): disables the plugin,
  releases every block and stops the daemon. Settings are kept; enable the plugin again on the Administration page.
* **Remove items from filter backend** (Administration, General): removes everything the plugin created in the
  backend (clients, groups, rules, the Unbound file). Your own items are not touched. This also happens when you
  disable the plugin and apply, and before the package is removed (`scripts/pre-deinstall.sh`).

## Backup and restore

On the Administration page (tab **Backup & Restore**) you can download a backup of all plugin data and restore
it later, independently of the generic OPNsense backup:

* **The backup** is a `.tar.gz` with the complete plugin configuration (the `OPNsense/ParentalControl` section
  of `config.xml`: groups, devices, bedtimes, time budgets, website profiles and general settings) and the
  persistent state from `/var/db/parentalcontrol`: the usage history (`usage.json`), extra time requests
  (`requests.json`) and the event log (`events.jsonl`). System logs, DHCP leases and the firewall state are
  not part of it; queued commands are deliberately left out so they cannot run twice.
* **Restoring** replaces the plugin section of the configuration and the state files, and restarts the plugin.
  Everything is validated first (archive structure, XML, JSON); an invalid backup changes nothing. Before any
  change, a copy of the current configuration and state is kept in `/var/backups/parentalcontrol`
  (`config-prev.xml` and `state-prev/`), so a restore can be undone by hand.
* The same works from a shell: `configctl parentalcontrol backupcreate` prints the archive path; restore with
  `pc_backup.py restore <archive>` (as root).

## Limitations

* Devices with a random (private) MAC address must use a fixed address for your network.
* A new IPv6 privacy address is only blocked at the next check (10 seconds by default).
* HTTPS sites cannot show the block page, by design. A browser requires a TLS handshake with a valid certificate
  for the site first, and never shows a plain HTTP reply on an HTTPS connection. Serving the page anyway would need
  a certificate warning that children learn to click away, so HTTPS connections of blocked devices are simply
  rejected and the browser shows a clear connection error. The block page appears for http:// addresses and through
  the automatic captive portal check of Android, iOS, Windows and macOS.
* The firewall only sees network traffic, not screen time; the threshold and grace period are approximations.
* Gambling has no category (AdGuard has no service for it): use "extra blocked domains" or a blocklist.
* The backend password is stored in the OPNsense configuration; use a dedicated user or app password.
  AdGuard's adult filter sends hashed domain prefixes to the AdGuard service.
* Most used apps, most visited sites and recent queries depend on the query log of the backend (AdGuard Home
  keeps it for a limited time; the page reads at most the most recent 5000 queries per request).

## Install (testing)

On an OPNsense test machine, as root:

```sh
fetch https://github.com/<user>/os-parentalcontrol/archive/refs/heads/main.tar.gz
tar xzf main.tar.gz && cd os-parentalcontrol-main
./install-dev.sh
```

This copies `src/` to `/usr/local/`. It is a development method: an OPNsense upgrade may remove the files.

## Building a package

Packages are built by GitHub Actions (`.github/workflows/build-pkg.yml`): it checks out the OPNsense plugins tree, copies
`src/`, `scripts/`, `Makefile` and `pkg-descr` to `net/parentalcontrol` and runs `make package` in a FreeBSD VM, for the
OPNsense versions of the build matrix. A push to `main` or a manual run uploads the `.pkg` files as artifacts; a tag that
starts with `v` (for example `v0.4.0`) also creates a GitHub release with the packages attached and publishes them to a
pkg repository on GitHub Pages (<https://joost01.github.io/opnsense_parentalcontrol/>, one directory per FreeBSD ABI).
The repository catalogue is generated inside the same VM that built the package and is signed with an RSA key: the private
key lives in the CI secret `PC_REPO_SIGNING_KEY` (backup: `~/.config/opnsense-pc-repo/signing.key`), the public key is
committed and ships with the package.

The package hooks are plain scripts in `scripts/`: `post-install.sh` (restarts configd and sets up the log definition),
`pre-deinstall.sh` (stops the daemon, releases all blocks, removes what the plugin created) and `post-deinstall.sh`.
The `Makefile` expects the plugins tree (`.include "../../Mk/plugins.mk"`), so building by hand means copying the
directory to `net/parentalcontrol` of a clone of <https://github.com/opnsense/plugins>.

## Install and update through the OPNsense GUI

The plugin registers its own package repository: the package installs
`/usr/local/etc/pkg/repos/ParentalControl.conf` together with the public key used to verify the repository catalogue.
OPNsense then offers the plugin under **System > Firmware > Plugins** and includes it in the update checks.

### One-time setup

On a machine where the plugin was not installed from the repository yet — or when coming from the older
`os-parentalcontrol-devel` package — run as root in the OPNsense shell (console option 8, or SSH):

```sh
mkdir -p /usr/local/etc/pkg/keys
fetch -o /usr/local/etc/pkg/repos/ParentalControl.conf \
  https://joost01.github.io/opnsense_parentalcontrol/ParentalControl.conf
fetch -o /usr/local/etc/pkg/keys/parentalcontrol.pub \
  https://joost01.github.io/opnsense_parentalcontrol/parentalcontrol.pub
pkg update -f
```

If the old development package is still installed, move to the new name (plugin configuration and device state are kept):

```sh
pkg delete -y os-parentalcontrol-devel
pkg install -y os-parentalcontrol
```

From then on everything happens in the GUI: **System > Firmware > Plugins** (install/remove, with the repository shown
as "ParentalControl") and **Check for updates** (upgrades). A major firmware upgrade can drop the repository
registration; if the plugin no longer shows updates, run the two `fetch` commands above again.

## Development

```sh
python3 -m unittest discover -s tests -v          # Python standard library only
cd tests/js && npm install && npm test            # browser test of the GUI pages (jsdom)
```

The tests simulate `pfctl`, `arp`, `ndp`, `ifconfig`, AdGuard Home and Pi-hole (see `tests/helpers.py`). They do
not prove that pf accepts the rules on a real OPNsense: always test on a VM. GitHub Actions
(`.github/workflows/ci.yml`) also runs `php -l`, `xmllint` and a shell syntax check.

## Translations

* Source strings are English. In the GUI they use the standard OPNsense mechanisms (`lang._()` in Volt,
  `gettext()` in PHP, labels and help in the form XML), so OPNsense's own translation process (gettext/POEditor)
  can pick them up when the plugin is part of the official plugins repository.
* The block page uses the language of the child's browser (`Accept-Language`), then the OPNsense system language,
  then English. A small language switcher under the message (`?pc_lang=xx`) lets anyone change it. Every language that
  has a `.po` file is offered automatically, so adding a translation also adds a block page language.
* Text rendered outside the GUI (the block page, notifications, backend messages) is translated by
  `pc_i18n.py` from `src/opnsense/scripts/OPNsense/ParentalControl/lang/<locale>.po`; the locale is the OPNsense
  system language. Dutch (`nl_NL.po`) is included and complete.
* `tools/make_pot.py` extracts all strings into `lang/parentalcontrol.pot`; `tools/make_pot.py --merge` adds new
  strings to every `.po` file. A test fails if the template is out of date or a translation is incomplete.
* To add a language: copy `parentalcontrol.pot` to `<locale>.po` (for example `de_DE.po`), translate it, keep the
  `%s`/`%d` placeholders, and run the tests.

## Directory structure

```
Makefile, pkg-descr          package definition
src/etc/inc/plugins.inc.d/   plugin hooks (service, boot, firewall anchors, syslog)
src/etc/pkg/                 pkg repository registration (conf + verification key)
src/opnsense/mvc/app/        model, controllers, forms, views (Overview, Administration), menu, ACL
src/opnsense/scripts/        daemon, backends, statistics, helper scripts, translations (lang/)
src/opnsense/service/        configd actions
scripts/                     package hooks (post-install, pre-deinstall, post-deinstall)
.github/workflows/           CI (tests) and the package build
tests/, tools/               unit tests, browser test, string extraction
```

## License

BSD 2-Clause, see [LICENSE](LICENSE).

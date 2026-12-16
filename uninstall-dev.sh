#!/bin/sh
#
# Reverse of install-dev.sh: remove a dev-installed parental control plugin
# from an OPNsense test machine. Run as root, from inside the repo (after a
# git pull), exactly like install-dev.sh.
#
# Why this is needed: install-dev.sh copies src/* to /usr/local and creates NO
# pkg record, so `pkg delete` has nothing to remove. This script reverses that
# copy, removes the log definition syslog_setup.sh installed and reloads the
# services, mirroring what the package hooks (scripts/pre-deinstall.sh and
# scripts/post-deinstall.sh) do for a real install.
#
# Usage:
#   ./uninstall-dev.sh           # uninstall, keep /var state (like pkg removal)
#   ./uninstall-dev.sh --purge   # also wipe /var/db, /var/log and /var/run state
#
# Best effort: every step is tolerant, so one failure never aborts the cleanup.

cd "$(dirname "$0")" || exit 1

PURGE=0
[ "$1" = "--purge" ] && PURGE=1

# 1) Runtime cleanup FIRST, while the installed scripts still exist.
#    - "parentalcontrol uninstall": stops the daemon, flushes the pf anchor,
#      removes plugin items from the filter backend (AdGuard/Pi-hole/Unbound)
#      and the unbound include file (what scripts/pre-deinstall.sh calls).
#    - "syslog_setup.sh remove": removes the log definition from the Syslog
#      template directory, re-renders and restarts syslog-ng.
configctl parentalcontrol uninstall >/dev/null 2>&1 || true
/bin/sh /usr/local/opnsense/scripts/OPNsense/ParentalControl/syslog_setup.sh remove >/dev/null 2>&1 || true

# 2) Remove every file install-dev.sh copied (src/X -> /usr/local/X).
#    A safe 1:1 mapping because the plugin ships no .in/.shadow files.
if [ -d src ]; then
    (cd src && find . -type f) | while read -r f; do
        rm -f "/usr/local/${f#./}"
    done
    # Remove directories that are now empty, deepest first. rmdir is a no-op
    # on anything non-empty, so shared/core directories are never touched.
    (cd src && find . -type d -depth) | while read -r d; do
        rmdir "/usr/local/${d#./}" 2>/dev/null || true
    done
fi

# 3) Version file (only present if a real .pkg was installed at some point).
rm -f /usr/local/opnsense/version/parentalcontrol

# 4) Optional: wipe runtime state and logs (dev/test machines only).
if [ "$PURGE" = "1" ]; then
    rm -rf /var/db/parentalcontrol /var/log/parentalcontrol
    rm -f /var/run/parentalcontrold.pid /var/run/parentalcontrold.supervisor.pid
fi

# 5) Drop caches and reload services so the plugin disappears from the web UI
#    and configd (mirrors install-dev.sh).
rm -f /tmp/opnsense_menu_cache.xml /tmp/opnsense_acl_cache.json
service configd restart
/usr/local/etc/rc.configure_plugins 2>/dev/null || true
configctl filter reload >/dev/null 2>&1 || true

# 6) Safety net: if syslog_setup.sh was missing at step 1, the log definition
#    it installed may still sit in the template directory; remove it so no
#    stale filter is left behind.
TPL=/usr/local/opnsense/service/templates/OPNsense/Syslog/local/parentalcontrol.conf
if [ -f "$TPL" ]; then
    rm -f "$TPL"
    configctl template reload OPNsense/Syslog >/dev/null 2>&1 || true
    /usr/sbin/service syslog-ng restart >/dev/null 2>&1 || true
fi

echo "Done. Parental control removed. Reload the web interface to confirm."

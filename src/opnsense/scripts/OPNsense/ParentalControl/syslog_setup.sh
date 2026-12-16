#!/bin/sh
# Keeps exactly ONE local syslog-ng log definition for the plugin and never leaves syslog-ng broken.
#
#   setup (default)  Remove our definition, regenerate the syslog-ng configuration and look whether a definition
#                    d_local_parentalcontrol exists anyway (newer OPNsense versions or another file may provide
#                    it). Only if not, install ours; then validate the whole configuration with
#                    'syslog-ng --syntax-only' and roll back if it is rejected.
#   remove           Remove our definition (used before the package is removed).
#
# The paths and commands can be overridden with environment variables (used by the tests).
TPL_DIR=${PC_TPL_DIR:-/usr/local/opnsense/service/templates/OPNsense/Syslog/local}
SRC=${PC_SYSLOG_SRC:-/usr/local/opnsense/scripts/OPNsense/ParentalControl/syslog-local.conf}
GEN_DIR=${PC_GEN_DIR:-/usr/local/etc/syslog-ng.conf.d}
CONF=${PC_SYSLOG_CONF:-/usr/local/etc/syslog-ng.conf}
CONFIGCTL=${CONFIGCTL:-/usr/local/sbin/configctl}
SYSLOGNG=${SYSLOGNG:-/usr/local/sbin/syslog-ng}
SERVICE=${SERVICE:-/usr/sbin/service}
TPL="$TPL_DIR/parentalcontrol.conf"

regenerate() { "$CONFIGCTL" template reload OPNsense/Syslog >/dev/null 2>&1; }
restart() { "$SERVICE" syslog-ng restart >/dev/null 2>&1; }
defined() { grep -qs 'destination d_local_parentalcontrol' "$GEN_DIR"/*.conf; }
valid() { [ -x "$SYSLOGNG" ] && "$SYSLOGNG" --syntax-only -f "$CONF" >/dev/null 2>&1; }

setup() {
    rm -f "$TPL"
    regenerate
    if defined; then
        echo "OK: the log definition is already provided (by OPNsense or another file); nothing to install"
        return 0
    fi
    mkdir -p "$TPL_DIR" && cp "$SRC" "$TPL"
    regenerate
    if valid; then
        restart
        echo "OK: log definition installed"
        return 0
    fi
    rm -f "$TPL"
    regenerate
    echo "ERROR: syslog-ng did not accept the log definition (or cannot be checked); it was removed again"
    return 1
}

remove() {
    rm -f "$TPL"
    regenerate
    restart
    echo "OK: log definition removed"
}

case "${1:-setup}" in
    setup) setup ;;
    remove) remove ;;
    *) echo "usage: $0 setup|remove"; exit 2 ;;
esac

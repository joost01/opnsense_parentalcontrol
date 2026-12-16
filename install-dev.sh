#!/bin/sh
# For testing on an OPNsense test machine only (as root): copies src/ to /usr/local.
set -e
cd "$(dirname "$0")"
cp -R src/* /usr/local/
chmod +x /usr/local/opnsense/scripts/OPNsense/ParentalControl/*.py \
         /usr/local/opnsense/scripts/OPNsense/ParentalControl/*.sh
rm -f /tmp/opnsense_menu_cache.xml /tmp/opnsense_acl_cache.json
service configd restart
# the log definition for the "Log File" page: only installed when nothing else provides it, validated first
/bin/sh /usr/local/opnsense/scripts/OPNsense/ParentalControl/syslog_setup.sh setup || true
/usr/local/etc/rc.configure_plugins 2>/dev/null || true
echo "Done. Reload the web interface: Services > Parental Control."

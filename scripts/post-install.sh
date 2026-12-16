#!/bin/sh
echo "restarting configd..."
if /usr/local/etc/rc.d/configd status > /dev/null; then
    /usr/local/etc/rc.d/configd restart
fi
# set up the local log definition (only installed when nothing else provides it; validated, rolled back on error)
/bin/sh /usr/local/opnsense/scripts/OPNsense/ParentalControl/syslog_setup.sh setup || true

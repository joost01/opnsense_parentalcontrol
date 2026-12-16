#!/bin/sh
# stop the daemon, release all blocks and remove what the plugin created in the filter backend
/usr/local/sbin/configctl parentalcontrol uninstall > /dev/null 2>&1 || true

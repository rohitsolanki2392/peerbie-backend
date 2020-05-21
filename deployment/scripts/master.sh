#!/bin/bash
echo "Enter postgresql version:"
read version

sudo -u postgres /usr/lib/postgresql/$version/bin/repmgr standby promote -f /etc/repmgr.conf
sudo -u postgres -c " /usr/lib/postgresql/$version/bin/repmgr -f /etc/repmgr.conf cluster show"
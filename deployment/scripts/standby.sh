#!/bin/bash
/etc/init.d/postgresql stop
echo "Enter master IP:"
read master_ip
echo "Enter postgresql version:"
read version
rm -rf /var/lib/postgresql/$version/main

sudo -u postgres repmgr -h $master_ip -U repmgr -d repmgr -D /var/lib/postgresql/$version/main -f /etc/repmgr.conf standby clone

/etc/init.d/postgresql start
sudo -u postgres -c " /usr/lib/postgresql/$version/bin/repmgr -f /etc/repmgr.conf cluster show"
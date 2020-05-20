#!/bin/bash
sudo apt-get update
sudo apt-get install -y build-essential python-dev 
sudo apt-get install -y python-setuptools
sudo apt-get install -y libevent-dev
sudo apt-get install -y libxml2-dev libxslt1-dev
sudo apt-get install -y zlib1g-dev
sudo apt-get install -y libjpeg-dev
sudo apt-get install -y libgeos-dev
sudo apt-get install -y postgresql9.5 postgresql-contrib
sudo apt-get install -y postgresql9.5-postgis-2.2
sudo apt-get install -y nginx
sudo apt-get install -y rabbitmq-server
sudo apt-get install -y libpq5 libpq-dev
sudo apt-get install -y libmemcached5
sudo apt-get install -y libmemcached-dev memcached
sudo apt-get install -y glusterfs-server
sudo apt-get install -y git
sudo apt-get install haproxy
sudo apt-get install -y ufw
sudo easy_install -U pip
sudo pip install virtualenv

# setup project environment
mkdir /home/bula/.venv
cd .venv
virtualenv backend
source /home/bula/.venv/backend/bin/activate
cd /home/bula/
git clone git@bitbucket.org:bulabula/andone-backend.git
cd andone-backend
/home/bula/.venv/backend/bin/pip install -r requirements

# Install -y celery
sudo mkdir /var/log/celery/
sudo chown celery /var/log/celery/
sudo chgrp bula /var/log/celery/
sudo adduser --disabled-login celery

cd /home/bula/andone-backend/deployment

# # Install -y services
cp init.d/* /etc/init.d/
update-rc.d celeryd defaults

cp system/* /etc/systemd/system/

# Install -y nginx configuration
sudo cp nginx/* /etc/nginx/sites-available/


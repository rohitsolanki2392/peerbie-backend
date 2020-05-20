#!/bin/bash
sudo apt-get update
sudo apt-get install -y build-essential python-dev 
sudo apt-get install -y python-setuptools
sudo apt-get install -y libevent-dev
sudo apt-get install -y libxml2-dev libxslt1-dev
sudo apt-get install -y zlib1g-dev
sudo apt-get install -y libjpeg-dev
sudo apt-get install -y libgeos-dev
sudo apt-get install -y postgresql-9.5 postgresql-contrib
sudo apt-get install -y postgresql-server-dev-9.5 postgresql-9.5-postgis-2.2
sudo apt-get install -y libpq5 libpq-dev
sudo apt-get install -y git
sudo apt-get install -y ufw
sudo easy_install -U pip


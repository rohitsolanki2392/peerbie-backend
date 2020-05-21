#!/usr/bin/python
import os

os.system('sh setup_db_server.sh')

with open('pg_hba.conf') as infile, open('pg_hba.conf.tmp', 'w') as outfile:
    for line in infile:
    	if ('postgres' in line ) and ('peer' in line ) and ('all' in line ):
        	line = line.replace('peer', 'trust')
        outfile.write(line)
os.system('mv pg_hba.conf pg_hba.conf.original')
os.system('mv pg_hba.conf.tmp pg_hba.conf')

#os.system('sh create_db.sh')
os.system('rm pg_hba.conf; mv pg_hba.conf.original pg_hba.conf')

ip = raw_input("Enter private IP: ")
with open('postgresql.conf') as infile, open('postgresql.conf.tmp', 'w') as outfile:
    for line in infile:
    	if ('listen_addresses' in line ):
        	line = line.replace("#listen_addresses = 'localhost'", "listen_addresses = '%s'"%ip)
        outfile.write(line)

os.system('rm postgresql.conf')
os.system('mv postgresql.conf.tmp postgresql.conf')

# Create a database using the new template
POSTGIS_SQL_PATH=`pg_config --sharedir`/contrib/postgis-2.2

sudo -u postgres createdb -E UTF8 template_postgis
sudo -u postgres psql -d postgres -c "UPDATE pg_database SET datistemplate='true' WHERE datname='template_postgis';"
sudo -u postgres psql -d postgres -c "UPDATE pg_database SET datistemplate='true' WHERE datname='template_postgis';"
sudo -u postgres psql -d template_postgis -f $POSTGIS_SQL_PATH/postgis.sql   
sudo -u postgres psql -d template_postgis -f $POSTGIS_SQL_PATH/spatial_ref_sys.sql   
sudo -u postgres psql -d template_postgis -c "GRANT ALL ON geometry_columns TO PUBLIC;"   
sudo -u postgres psql -d template_postgis -c "GRANT ALL ON geography_columns TO PUBLIC;"
sudo -u postgres psql -d template_postgis -c "GRANT ALL ON spatial_ref_sys TO PUBLIC;"

echo "Enter DB user ('bula') password:"
read pwd
sudo -u postgres psql -c "CREATE USER bula with PASSWORD '$pwd';"
sudo -u postgres createdb -T template_postgis bula
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE bula to bula;" 
echo "Created database: 'bula', username:'bula', password:$pwd"
echo "Path for DB backup file to restore it to bnew db:"
read db_path
pg_restore -d bula -U bula -f $db_path
echo "DB restored successfully"

#!/usr/bin/env bash
set -eu

owner_password="$(cat /run/secrets/owner_password)"
writer_password="$(cat /run/secrets/writer_password)"
reader_password="$(cat /run/secrets/reader_password)"

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set ON_ERROR_STOP=1 \
  --set owner_password="$owner_password" \
  --set writer_password="$writer_password" \
  --set reader_password="$reader_password" <<'SQL'
CREATE ROLE woc_geo_owner LOGIN PASSWORD :'owner_password';
CREATE ROLE woc_geo_writer LOGIN PASSWORD :'writer_password';
CREATE ROLE woc_geo_reader LOGIN PASSWORD :'reader_password';
SQL

unset owner_password writer_password reader_password

for database in woc_geo_dev woc_geo_test; do
  createdb --username "$POSTGRES_USER" --template=template0 --owner=woc_geo_owner "$database"
  psql --username "$POSTGRES_USER" --dbname "$database" \
    --set ON_ERROR_STOP=1 \
    --command='CREATE EXTENSION postgis;'
done

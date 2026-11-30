#!/bin/sh
set -eu

export PGPASSWORD="$(cat /run/secrets/owner_password)"
exec osm2pgsql "$@"

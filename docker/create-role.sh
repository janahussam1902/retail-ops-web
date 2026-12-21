#!/bin/sh
# the API connects with a role that is not a superuser
set -e
psql -v ON_ERROR_STOP=1 -v password="$POSTGRES_PASSWORD" -U "$POSTGRES_USER" <<'SQL'
CREATE ROLE retail_ops LOGIN PASSWORD :'password';
CREATE DATABASE retail_ops OWNER retail_ops;
SQL

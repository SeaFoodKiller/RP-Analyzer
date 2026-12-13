#!/bin/sh
# Execute in a private scratch directory. Only the generated disposable container is a target.
set -eu
umask 077
mkdir "$1"
cd "$1"
export POSTGRES_PASSWORD="$(openssl rand -hex 32)"
login=$(openssl rand -hex 32)
container=$(docker run --pull never -d --rm --security-opt=no-new-privileges \
    --label rp-analyzer=m22-ephemeral -e POSTGRES_PASSWORD -e POSTGRES_DB=rp_analyzer_recovery \
    -p 127.0.0.1::5432 postgres:18.6)
unset POSTGRES_PASSWORD
trap 'docker stop "$container" >/dev/null' EXIT
for n in $(seq 1 60); do
    if docker exec "$container" pg_isready -q -h 127.0.0.1 -U postgres -d rp_analyzer_recovery; then break; fi
    sleep 1
done
port=$(docker port "$container" 5432/tcp | cut -d: -f2)
# Keep the role password off the command line and out of diagnostics.
docker exec -i "$container" psql -qX -v ON_ERROR_STOP=1 -U postgres -d rp_analyzer_recovery <<SQL
SET log_statement = 'none';
SET log_min_error_statement = 'panic';
REVOKE ALL ON DATABASE rp_analyzer_recovery FROM public;
REVOKE ALL ON SCHEMA public FROM public;
CREATE ROLE analyzer_recovery LOGIN PASSWORD '$login';
GRANT CONNECT ON DATABASE rp_analyzer_recovery TO analyzer_recovery;
CREATE SCHEMA analyzer AUTHORIZATION analyzer_recovery;
ALTER ROLE analyzer_recovery IN DATABASE rp_analyzer_recovery SET search_path TO analyzer;
SQL
printf 'export PGHOST=127.0.0.1 PGPORT=%s PGDATABASE=rp_analyzer_recovery PGUSER=analyzer_recovery PGPASSWORD=%s\n' "$port" "$login" > pg.env
printf '%s\n' "$container" > container
trap - EXIT

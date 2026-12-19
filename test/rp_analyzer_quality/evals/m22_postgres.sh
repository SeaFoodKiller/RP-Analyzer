#!/bin/sh
# Use only the local daemon and resources created under this run's random labels.
set -eu
umask 077

owned_containers() {
    docker container ls --all --quiet --no-trunc --filter "label=rp-analyzer=$1" \
        --filter "label=rp-analyzer-run=$owner" --filter "name=^/rp-$1-$owner$"
}

remove_owned() {
    id=$(owned_containers "$1") || return 1
    test -n "$id" || return 0
    if test -s "$2"; then test "$id" = "$(cat "$2")" || return 1; fi
    docker container rm -fv "$id" >/dev/null || return 1
    remaining=$(owned_containers "$1") || return 1
    test -z "$remaining"
}

cleanup_store() {
    # Revoke local access even if the daemon is unavailable. Keep ownership proof for retry.
    failed=0
    if test -e pg.env; then unlink pg.env || failed=1; fi
    if ! test -s owner; then
        test ! -e container && test "$failed" = 0
        return
    fi
    owner=$(cat owner) || return 1
    test "${#owner}" = 32 && printf '%s\n' "$owner" | grep -Eq '^[0-9a-f]{32}$' || return 1
    daemon=$(docker info --format '{{.ID}}') || return 1
    test -n "$daemon" && test "$daemon" = "$(cat daemon)" || return 1
    # The job can be cancelled before docker run returns its ID.
    remove_owned m22-worker worker || failed=1
    remove_owned m22-ephemeral container || failed=1
    test "$failed" = 0
}

if test "$1" = --cleanup; then
    cd "$2"
    cleanup_store
    exit
fi

command -v openssl >/dev/null
case "${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}')}" in
    unix://*) ;;
    *) echo "Local Docker required" >&2; exit 1 ;;
esac
docker image inspect postgres:18.6 >/dev/null
mkdir "$1"
cd "$1"
docker info --format '{{.ID}}' > daemon
test -s daemon
openssl rand -hex 16 > owner
owner=$(cat owner)
trap cleanup_store EXIT
trap 'exit 143' TERM HUP
trap 'exit 130' INT
POSTGRES_PASSWORD=$(openssl rand -hex 32)
export POSTGRES_PASSWORD
login=$(openssl rand -hex 32)
case "${2:-}" in
    --loopback-only) set -- --network=none ;;
    '') set -- -p 127.0.0.1::5432 ;;
    *) exit 2 ;;
esac
docker run --pull never -d --rm --security-opt=no-new-privileges \
    --label rp-analyzer=m22-ephemeral --label "rp-analyzer-run=$owner" --name "rp-m22-ephemeral-$owner" \
    -e POSTGRES_PASSWORD -e POSTGRES_DB=rp_analyzer_recovery "$@" postgres:18.6 > container
container=$(cat container)
unset POSTGRES_PASSWORD
for n in $(seq 1 60); do
    if docker exec "$container" pg_isready -q -h 127.0.0.1 -U postgres -d rp_analyzer_recovery; then break; fi
    test "$n" -lt 60 || exit 1
    sleep 1
done
if test "$1" = --network=none; then
    port=5432
else
    address=$(docker port "$container" 5432/tcp)
    printf '%s\n' "$address" | grep -Eq '^127\.0\.0\.1:[0-9]+$'
    port=${address##*:}
fi
version=$(docker exec "$container" psql -qXAt -U postgres -d rp_analyzer_recovery -c 'SHOW server_version_num')
test "$version" = 180006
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
trap - EXIT

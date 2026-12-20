# Resolve context metadata before any engine call. An implicit inspect can show
# DOCKER_HOST even when a named DOCKER_CONTEXT was requested.
pin_local_docker() {
    if test -n "${DOCKER_CONTEXT:-}"; then
        endpoint=$(docker context inspect --format '{{.Endpoints.docker.Host}}' -- "$DOCKER_CONTEXT") || return 1
    elif test -n "${DOCKER_HOST:-}"; then
        endpoint=$DOCKER_HOST
    else
        endpoint=$(docker context inspect --format '{{.Endpoints.docker.Host}}') || return 1
    fi

    case "$endpoint" in
        *[[:cntrl:]]*|*://*://*) ;;
        unix:///[!/]*)
            # Keep this endpoint across context changes, child scripts and traps.
            unset DOCKER_CONTEXT
            export DOCKER_HOST="$endpoint"
            return 0
            ;;
    esac
    echo 'Local Docker required' >&2
    return 1
}

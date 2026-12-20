#!/bin/sh
# A clean checkout, preloaded dependency cache or wheelhouse, and local disposable Docker.
set -eu
umask 077
. "$(dirname "$0")/local_docker.sh"
mode=${1:-all}
case "$mode" in
    all|linux) ;;
    build|offline|native|guest) : "${M2_A_WORK:?set M2_A_WORK to a fresh private directory for split runs}" ;;
    *) exit 2 ;;
esac
work=${M2_A_WORK:-$(mktemp -d)}
work=$(cd "$work" && pwd -P)
case "$work/" in
    "$(pwd -P)/"*) echo 'Use a private directory outside the checkout' >&2; exit 1 ;;
esac
py="$work/replay/bin/python"
q=test.rp_analyzer_quality.evals
i=test.rp_analyzer_quality.integration
pg=test/rp_analyzer_quality/evals/m22_postgres.sh
store=
child=
step=checkout

finish() {
    status=$?
    trap - EXIT
    trap '' HUP INT TERM
    if test -n "$child"; then kill -TERM "$child" 2>/dev/null || :; fi
    cleanup_failed=0
    if test -n "$store" && test -d "$store"; then
        sh "$pg" --cleanup "$store" || cleanup_failed=1
    fi
    if test -n "$child"; then wait "$child" 2>/dev/null || :; fi
    if test -z "${M2_A_WORK:-}" && test "$cleanup_failed" = 0; then
        rm -rf "$work"
    fi
    if test "$cleanup_failed" != 0; then status=1; step=cleanup; fi
    if test "$status" -ne 0; then echo "Regression stopped at $step" >&2; fi
    exit "$status"
}
trap finish EXIT
trap 'exit 143' HUP TERM
trap 'exit 130' INT

locked_uv() {
    env -i PATH="$PATH" HOME="$HOME" UV_CACHE_DIR="${UV_CACHE_DIR:-$HOME/.cache/uv}" \
        UV_PROJECT_ENVIRONMENT="$work/replay" UV_PYTHON=3.12 \
        uv --no-config --offline --no-python-downloads "$@"
}

build() {
    test ! -e "$work/replay"
    test ! -e "$work/dist"
    locked_uv lock --check
    locked_uv build --wheel --out-dir "$work/dist"
    if test -n "${M2_A_WHEELS:-}"; then
        locked_uv export --frozen --no-dev --no-emit-project --extra recovery \
            --output-file "$work/recovery.txt" >/dev/null
        locked_uv venv "$work/replay"
        locked_uv pip install --python "$py" --no-index --find-links "$M2_A_WHEELS" \
            --only-binary :all: --require-hashes -r "$work/recovery.txt"
    else
        locked_uv sync --frozen --no-dev --no-install-project --no-editable --no-build --extra recovery
    fi
    locked_uv pip install --python "$py" --no-index --no-deps "$work"/dist/*.whl
    locked_uv pip check --python "$py"
}

offline() {
    case "$(uname -s)" in
        Linux) set -- "$py" -IBS test/rp_analyzer_quality/evals/linux_isolation.py build "$py" "$@" ;;
        Darwin) set -- /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$py" "$@" ;;
        *) exit 1 ;;
    esac
    env -i PATH="$PATH" TMPDIR="$work" "$@"
}

verify() {
    offline -B -m ci.regression "$1" "$work" "${CI_COMMIT_SHA:-}" 2>>"$work/verify.log"
}

native() {
    # No inherited libpq settings, site, model or telemetry credentials.
    env -i PATH="$PATH" TMPDIR="$work" sh -ec '. "$1"; shift; exec "$@"' \
        native "$login_file" "$py" -B -m "$@" &
    child=$!
    wait "$child"
    child=
}

# Run Linux on a networkless local engine. The worker receives neither the Docker
# socket nor host credentials. Only it and PostgreSQL share a loopback device.
linux_job() {
    : "${M2_A_WHEELS:?set M2_A_WHEELS to a read-only Linux wheel directory}"
    step=docker
    pin_local_docker
    image=${M2_A_IMAGE:-local/rp-m20:py312-arm}
    docker image inspect --format '{{.Id}}' "$image" > "$work/runtime-image"
    mkdir "$work/linux"
    # Bind files as this unprivileged uid. pwd.getpwuid must resolve to a guest-only home.
    uid=$(id -u)
    gid=$(id -g)
    test "$uid" -ne 0
    printf 'regression:x:%s:%s:Regression:/tmp/home:/bin/sh\n' "$uid" "$gid" > "$work/passwd"
    git clone --quiet --no-local --single-branch --no-tags --depth=1 . "$work/source"
    revision=$(git rev-parse HEAD)
    test "$revision" = "${CI_COMMIT_SHA:-$revision}"
    test "$revision" = "$(git -C "$work/source" rev-parse HEAD)"
    step=postgres
    test ! -e "$work/pg"
    store="$work/pg"
    sh "$pg" "$store" --loopback-only >"$work/store.log" 2>&1
    owner=$(cat "$store/owner")
    step=linux
    docker run --pull never --rm --cap-drop ALL --security-opt=no-new-privileges \
        --user "$uid:$gid" -v "$work/passwd:/etc/passwd:ro" --network="container:$(cat "$store/container")" \
        --name "rp-m22-worker-$owner" --label rp-analyzer=m22-worker --label "rp-analyzer-run=$owner" \
        --cidfile "$store/worker" -e HOME=/tmp/home -e CI_COMMIT_SHA="$revision" \
        -e M2_A_WORK=/work -e M2_A_WHEELS=/wheels \
        -v "$work/source:/source:ro" -v "$M2_A_WHEELS:/wheels:ro" \
        -v "$work/linux:/work" --mount "type=bind,src=$store/pg.env,dst=/pg.env,readonly" \
        "$image" sh -ec 'mkdir "$HOME"; cp -R /source /tmp/repo; cd /tmp/repo; exec sh ci/regression.sh guest' &
    child=$!
    wait "$child"
    child=
    step=cleanup
    sh "$pg" --cleanup "$store"
    store=
    cp "$work/linux/guest.json" artifacts/m2-a.json
}

changes=$(git status --porcelain)
test -z "$changes"
case "$mode" in
    all|linux) test ! -e artifacts/m2-a.json && test ! -L artifacts/m2-a.json || exit 1 ;;
esac
if test "$mode" = linux; then
    linux_job
    exit
fi
case "$mode" in
    guest|all|build)
        step=build
        build >"$work/build.log" 2>&1
        verify build
        ;;
esac
case "$mode" in
    guest|all|offline)
        step=prepare
        verify install
        offline -B -m "$q.m1" prepare >"$work/prepare.log" 2>&1
        step=controls
        offline -B -m ci.regression_checks >"$work/controls.log" 2>&1
        step=checks
        offline -B -m "$q.checks" --inventory "$work/methods.json" >"$work/checks.log" 2>&1
        verify offline
        ;;
esac
case "$mode" in
    guest|all|native)
        step=inventory
        verify install
        offline -BS -m "$q.datasets.dev.m22.fix04" --out "$work/fix04.json"
        step=postgres
        test ! -e "$work/pg"
        test ! -e "$work/demo"
        test ! -e "$work/native"
        if test "$mode" = guest; then
            login_file=/pg.env
        else
            pin_local_docker
            store="$work/pg"
            sh "$pg" "$store" >"$work/store.log" 2>&1
            login_file="$store/pg.env"
        fi
        step=migration
        native unittest "$i.m22_storage.Storage.test_wrong_schema_and_incompatible_migrations_are_not_repaired" \
            >"$work/storage.log" 2>&1
        step=duplicate
        native "$q.m22_process" "$work/demo" >"$work/demo.log" 2>&1
        step=fix04
        native "$i.m22_fix04" --inventory "$work/fix04.json" --folder "$work/native" >"$work/native.log" 2>&1
        step=cleanup
        if test -n "$store"; then
            sh "$pg" --cleanup "$store"
            store=
        fi
        verify "$mode"
        ;;
esac

#!/usr/bin/env bash
# Restore a trusted plain pg_dump from scripts/backup-database.sh.
# See docs/deployment-hardening.md for integrity and target selection.
set +x
set -euo pipefail
umask 077

die() { printf 'Restore stopped. %s\n' "$*" >&2; exit 1; }
[[ $# -ge 1 && $# -le 2 ]] || die "Usage: $0 BACKUP.sql[.gz] [docker|kubernetes]"
BACKUP_FILE=$1
TARGET=${2:-${AURORA_RESTORE_TARGET:-}}
NAMESPACE=${NAMESPACE:-aurora-nav}
[[ -f $BACKUP_FILE && -s $BACKUP_FILE ]] || die "A nonempty SQL dump is required."
[[ $BACKUP_FILE == *.sql || $BACKUP_FILE == *.sql.gz ]] || die "Expected .sql or .sql.gz."

# Stage a private snapshot so replacement of the original path cannot change
# the bytes after inspection. Verify the whole stream before opening psql.
PRIVATE_DIR=$(mktemp -d)
trap 'rm -rf -- "$PRIVATE_DIR"' EXIT
snapshot="$PRIVATE_DIR/input"
cp -- "$BACKUP_FILE" "$snapshot"
if [[ -n ${AURORA_BACKUP_SHA256:-} ]]; then
    [[ $AURORA_BACKUP_SHA256 =~ ^[a-f0-9]{64}$ ]] || die "Invalid expected SHA-256."
    digest=$(sha256sum < "$snapshot")
    [[ ${digest%% *} == "$AURORA_BACKUP_SHA256" ]] || die "Backup SHA-256 mismatch."
fi
sql="$PRIVATE_DIR/restore.sql"
if [[ $BACKUP_FILE == *.gz ]]; then
    # gzip checks the trailer and CRC, including for a truncated final member.
    gzip -dc -- "$snapshot" > "$sql"
    rm -f -- "$snapshot"
else
    mv -- "$snapshot" "$sql"
fi
head -n 10 "$sql" | grep -Fx -- '-- PostgreSQL database dump' >/dev/null \
    || die "Missing pg_dump header."
tail -n 10 "$sql" | grep -Fx -- '-- PostgreSQL database dump complete' >/dev/null \
    || die "Truncated dump or missing pg_dump footer."
grep -Fq 'CREATE TABLE public.users (' "$sql" && grep -Fq 'CREATE TABLE public.alembic_version (' "$sql" \
    || die "Expected a full AURORA-NAV database dump including users and migration state."

# Never choose a Kubernetes cluster merely because kubectl is installed.
if [[ -z $TARGET && -t 0 ]]; then
    read -r -p 'Restore target (docker/kubernetes) ' TARGET
fi
case "$TARGET" in
    kubernetes)
        context=$(kubectl config current-context)
        [[ -n $context ]] || die "No Kubernetes context selected."
        kubectl --context "$context" -n "$NAMESPACE" wait pod/aurora-postgres-0 \
            --for=condition=Ready --timeout=30s
        destination="cluster $context, namespace $NAMESPACE, pod aurora-postgres-0"
        executor=(kubectl --context "$context" -n "$NAMESPACE" exec -i aurora-postgres-0 -c postgres --)
        ;;
    docker)
        context=$(docker context show)
        container=$(docker inspect --type container --format '{{if .State.Running}}{{.Id}}{{end}}' aurora-postgres)
        [[ -n $container ]] || die "The aurora-postgres container must be running."
        destination="Docker container aurora-postgres (${container:0:12}), context $context"
        executor=(docker exec -i "$container")
        ;;
    *) die "Explicitly select docker or kubernetes." ;;
esac
printf 'This replaces aurora_nav on %s using %s.\n' "$destination" "$BACKUP_FILE"
read -r -p 'Confirm by entering "restore aurora_nav" ' confirm
[[ $confirm == "restore aurora_nav" ]] || die "Cancelled."
# A failing statement aborts the transaction. No copy of the dump is left on
# the server and psql cannot consume operator input or load a local startup file.
"${executor[@]}" psql -X -w --single-transaction --set=ON_ERROR_STOP=1 \
    --set=VERBOSITY=terse -U aurora -d aurora_nav --file=- < "$sql" >/dev/null
printf 'Database restore transaction completed. Verify application data before resuming traffic.\n'

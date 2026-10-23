#!/usr/bin/env bash
set -euo pipefail

# Bounded, one-way, additive push for the local-only CPC EXPLOSION V2
# experiment matrix (ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007). Pushes
# exactly the bounded index and the three frozen manifest candidate files by
# their exact filename -- never a directory glob, on either side of the
# transfer -- so a stray or unexpected file under
# research_lab/runtime/cpc_explosion_v2_experiments/ can never be pushed.
# Does not read or write V1 ledgers, the single-cohort evaluator's own file
# (cpc_explosion_v2_cohort_latest.json), or any CPC/V4/Collector/exchange
# path. No trading/runtime authority crosses this boundary. This is a local,
# undeployed artifact: it is not installed, enabled, or run by this change.

root=${CPC_EXPLOSION_ROOT:-/srv/ai-server/trading}
remote=${CPC_EXPLOSION_TRUENAS:-Selcuk@192.168.100.197}
remote_root=${CPC_EXPLOSION_TRUENAS_ROOT:-/mnt/SlotEng/Project/trading}
key=${CPC_EXPLOSION_SYNC_KEY:-/home/ollama/.ssh/id_ed25519_cpc_explosion_sync}
ssh_opts=(-i "$key" -o BatchMode=yes -o ConnectTimeout=8 -o ServerAliveInterval=5 -o ServerAliveCountMax=2)

# Fixed, ADR-007-frozen filenames. Updated only in lockstep with an approved
# new manifest version/ADR revision -- never inferred from directory contents.
NAMES=(
    index_latest.json
    v2_c0_baseline_latest.json
    v2_c1_risk_floor_50_latest.json
    v2_c2_cost_stress_15_latest.json
)
SOURCE_DIR="$root/research_lab/runtime/cpc_explosion_v2_experiments"
DEST_DIR="$remote_root/research_lab/runtime/cpc_explosion_v2_experiments"
MAX_BYTES=1048576

push_experiments() {
    local staging="/tmp/cpc-explosion-v2-experiments-sync-$$"
    local staging_created=0

    cleanup_remote_staging() {
        if [[ $staging_created -eq 1 ]]; then
            ssh "${ssh_opts[@]}" "$remote" "rm -rf '$staging'" >/dev/null 2>&1 || true
        fi
    }
    trap cleanup_remote_staging RETURN

    # Fail closed before opening a network connection. A partial four-file
    # snapshot can mix index/candidate generations and is not a valid read
    # model, so every frozen artifact must exist and stay within the API's
    # one-MiB per-file bound.
    for name in "${NAMES[@]}"; do
        [[ -f "$SOURCE_DIR/$name" ]] || {
            echo "missing required experiment read model: $SOURCE_DIR/$name" >&2
            return 1
        }
        local size
        size=$(wc -c < "$SOURCE_DIR/$name")
        (( size <= MAX_BYTES )) || {
            echo "experiment read model exceeds ${MAX_BYTES} bytes: $SOURCE_DIR/$name ($size)" >&2
            return 1
        }
    done

    ssh "${ssh_opts[@]}" "$remote" "mkdir -p '$staging' '$DEST_DIR'"
    staging_created=1
    for name in "${NAMES[@]}"; do
        scp "${ssh_opts[@]}" "$SOURCE_DIR/$name" "$remote:$staging/$name"
    done
    # The remote install step iterates the exact list of names passed as
    # positional arguments -- not a `staging/*` glob -- so an unrelated file
    # that somehow landed in the staging directory can never be installed.
    ssh "${ssh_opts[@]}" "$remote" sh -s -- "$staging" "$DEST_DIR" "$MAX_BYTES" "${NAMES[@]}" <<'REMOTE'
set -eu
staging=$1
destination=$2
max_bytes=$3
shift 3
for name in "$@"; do
    source="$staging/$name"
    [ -f "$source" ] || { echo "missing staged read model: $source" >&2; exit 1; }
    size=$(wc -c < "$source")
    [ "$size" -le "$max_bytes" ] || {
        echo "staged read model exceeds $max_bytes bytes: $source ($size)" >&2
        exit 1
    }
    incoming="$destination/.$name.incoming.$$"
    sudo install -m 0644 "$source" "$incoming"
    sudo mv -f "$incoming" "$destination/$name"
done
rm -rf "$staging"
REMOTE
    staging_created=0
}

push_experiments

#!/usr/bin/env bash
set -euo pipefail

# Bounded, one-way bridges for the zero-authority EXPLOSION research worker.
# No trading/runtime authority crosses this boundary: TrueNAS supplies read-only
# context, and receives only the three bounded UI/status read models.

mode=${1:?usage: cpc_explosion_host_sync.sh pull-inputs|push-read-models}
root=${CPC_EXPLOSION_ROOT:-/srv/ai-server/trading}
remote=${CPC_EXPLOSION_TRUENAS:-Selcuk@192.168.100.197}
remote_root=${CPC_EXPLOSION_TRUENAS_ROOT:-/mnt/SlotEng/Project/trading}
key=${CPC_EXPLOSION_SYNC_KEY:-/home/ollama/.ssh/id_ed25519_cpc_explosion_sync}
ssh_opts=(-i "$key" -o BatchMode=yes -o ConnectTimeout=8 -o ServerAliveInterval=5 -o ServerAliveCountMax=2)

atomic_pull() {
    local remote_path=$1 local_path=$2 tmp="${2}.incoming.$$"
    mkdir -p "$(dirname "$local_path")"
    scp "${ssh_opts[@]}" "$remote:$remote_path" "$tmp"
    mv -f "$tmp" "$local_path"
}

pull_inputs() {
    atomic_pull "$remote_root/research_lab/runtime/cpc_feature_snapshot.json" \
        "$root/research_lab/runtime/cpc_feature_snapshot.json"
    atomic_pull "$remote_root/research_lab/runtime/cpc_decision_snapshot.json" \
        "$root/research_lab/runtime/cpc_decision_snapshot.json"
    atomic_pull "$remote_root/execution_layer_v4/runtime/exchange_info.json" \
        "$root/execution_layer_v4/runtime/exchange_info.json"

    # The reader itself is bounded to two partitions / 24 MiB.  Mirror exactly
    # that bounded tail instead of copying the full multi-gigabyte OI lake.
    mapfile -t oi_files < <(ssh "${ssh_opts[@]}" "$remote" \
        "find '$remote_root/data_lake/market_state/binance_usdm/open_interest_5m' -maxdepth 2 -type f -name observations.jsonl -print | sort | tail -2")
    for remote_path in "${oi_files[@]}"; do
        [[ -n "$remote_path" ]] || continue
        date_dir=$(basename "$(dirname "$remote_path")")
        local_dir="$root/data_lake/market_state/binance_usdm/open_interest_5m/$date_dir"
        tmp="$local_dir/observations.jsonl.incoming.$$"
        mkdir -p "$local_dir"
        # Compress the bounded tail on the TrueNAS side.  The accepted
        # Tailscale subnet route is intentionally not a bulk-data path; JSONL
        # compresses well and this keeps the 5-minute research cycle from
        # spending most of its budget on transport.
        ssh "${ssh_opts[@]}" "$remote" \
            "tail -c 25165824 '$remote_path' | gzip -1 -c" | gzip -dc > "$tmp"
        mv -f "$tmp" "$local_dir/observations.jsonl"
    done
}

push_read_models() {
    local staging="/tmp/cpc-explosion-sync-$$"
    local names=(
        cpc_explosion_telemetry_latest.json
        cpc_explosion_telemetry_status.json
        cpc_explosion_target_path_latest.json
    )
    ssh "${ssh_opts[@]}" "$remote" "mkdir -p '$staging'"
    for name in "${names[@]}"; do
        [[ -f "$root/research_lab/runtime/$name" ]] || continue
        scp "${ssh_opts[@]}" "$root/research_lab/runtime/$name" "$remote:$staging/$name"
    done
    ssh "${ssh_opts[@]}" "$remote" sh -s -- "$staging" "$remote_root/research_lab/runtime" <<'REMOTE'
set -eu
staging=$1
destination=$2
for source in "$staging"/*.json; do
    [ -f "$source" ] || continue
    name=$(basename "$source")
    incoming="$destination/.$name.incoming.$$"
    sudo install -m 0644 "$source" "$incoming"
    sudo mv -f "$incoming" "$destination/$name"
done
rm -rf "$staging"
REMOTE
}

case "$mode" in
    pull-inputs) pull_inputs ;;
    push-read-models) push_read_models ;;
    *) echo "unknown mode: $mode" >&2; exit 2 ;;
esac

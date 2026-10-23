#!/usr/bin/env bash
set -u
root=${CPC_EXPLOSION_ROOT:-/srv/ai-server/trading}
sync="$root/research_lab/alpha_program_v1/cpc_explosion_host_sync.sh"

exec 9>"$root/research_lab/runtime/cpc_explosion_host_cycle.lock"
flock -n 9 || exit 0

python3 -m research_lab.alpha_program_v1.run_cpc_explosion_target_tracker_once \
    --root "$root" --enabled
rc=$?
if [[ "$rc" -eq 75 ]]; then
    exit 0
fi
if [[ "$rc" -ne 0 ]]; then
    exit "$rc"
fi
"$sync" push-read-models || exit 1
exit 0

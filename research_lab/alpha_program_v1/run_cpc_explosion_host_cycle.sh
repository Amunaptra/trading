#!/usr/bin/env bash
set -u
root=${CPC_EXPLOSION_ROOT:-/srv/ai-server/trading}
sync="$root/research_lab/alpha_program_v1/cpc_explosion_host_sync.sh"

# Cover the bounded input pull and read-model push as well as the Python
# writer.  The in-process ledger lock starts only after input sync, so it
# cannot by itself prevent the minute tracker from competing for the same
# Tailscale bridge during that phase.
exec 9>"$root/research_lab/runtime/cpc_explosion_host_cycle.lock"
flock -n 9 || exit 0

"$sync" pull-inputs || exit 1
python3 -m research_lab.alpha_program_v1.run_cpc_explosion_telemetry_once \
    --root "$root" --enabled
rc=$?
"$sync" push-read-models || exit 1
exit "$rc"

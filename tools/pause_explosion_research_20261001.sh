#!/usr/bin/env bash
# Operator-authorized research pause; never stop AI/Nomic or delete audit data.
set -euo pipefail
cd /srv/ai-server/trading
task_backup="/srv/ai-server/trading/backups/explosion_paused_$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$task_backup"
units=(cpc-explosion-remote cpc-explosion-target-tracker cpc-explosion-v2-cohort
       cpc-explosion-v2-experiment-matrix cpc-explosion-v2-experiments-host-sync)
files=()
timers=()
for unit in "${units[@]}"; do
  timers+=("$unit.timer")
  files+=(".config/systemd/user/$unit.timer" ".config/systemd/user/$unit.service")
  systemctl --user show "$unit.timer" -p Id -p UnitFileState -p ActiveState >> "$task_backup/timer_state_before.txt"
done
tar -cf "$task_backup/units.tar" -C /home/ollama "${files[@]}"
tar -cf "$task_backup/docs.tar" docs/ops/CURRENT_PROJECT_HANDOFF.md docs/ops/RESEARCH_TELEMETRY_LIFECYCLE.md CHANGELOG_AFTER_FULL_BACKUP.md
# Disable scheduling persistently, but do not interrupt atomic in-flight jobs.
systemctl --user disable --now "${timers[@]}"
echo "BACKUP=$task_backup"
for unit in "${units[@]}"; do
  systemctl --user show "$unit.timer" -p Id -p UnitFileState -p ActiveState
  systemctl --user show "$unit.service" -p Id -p ActiveState -p SubState -p MainPID
done
echo 'Audit files remain in place. No service process was killed.'

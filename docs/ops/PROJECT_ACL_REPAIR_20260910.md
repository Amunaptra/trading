# Project ACL repair — 2026-09-10

Operator authorized only Selcuk and Sinan as full-access SMB users while
preserving required application service access.

Root cause: Project was NFSv4 but four child datasets were POSIX. Trading
root also had changed to UID 3001/GID 3004 with no access for service UID
1000; collector logs showed Permission denied. The actor/time of that owner
change was not established. No attribution to the operator is assumed.

Saved root/child ACLs and share ACL under
`/var/tmp/project-acl-before-20260910`, plus scoped Project/dataset snapshots
`@before-acl-repair-20260910`. Dataset properties are saved separately;
restoring a snapshot alone does not restore dataset property settings.

Applied through TrueNAS APIs: all Project datasets NFSv4, child aclmode
PASSTHROUGH. Named Selcuk 3001 and Sinan 3002 have inherited FULL_CONTROL,
local root retained; no Everyone/group grants. Trading UID1000 and Stream
Hub UID568 have MODIFY only in their own project trees and traversal at
Project root. Existing numeric ownership was preserved. Machine Track and
Merit run as root. SMB share ACL allows FULL only for Selcuk and Sinan.

Verification: write/delete temporary probe succeeded for UID3001 and
UID3002; UID3000 probe was denied. Temporary probes were removed. SMBPath
source check returned [] twice; stale prior alert was dismissed only after
this passed. Three failed Trading collector/feature services restarted and
became healthy; collector connected=true with message age 1.719 seconds.
Other project containers remain running. No Data share modification/reboot.

Helper: `deploy/truenas/project_acl_repair_20260910.py`.

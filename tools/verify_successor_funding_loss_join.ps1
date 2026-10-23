# Independent Decimal/DateTimeOffset verification. Reads frozen local files only.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$pack = Join-Path $root 'data_lake/research/successor_funding_loss_join_20261017_v1'
$receipt = Get-Content (Join-Path $pack 'funding_receipt.json') -Raw | ConvertFrom-Json -DateKind String
$snapshot = Get-Content (Join-Path $pack 'closures_snapshot.json') -Raw | ConvertFrom-Json -DateKind String
$analysis = Get-Content (Join-Path $pack 'analysis_v2.json') -Raw | ConvertFrom-Json -DateKind String
$owners = @{}
foreach ($owner in $receipt.owners) {
    if ($owners.ContainsKey($owner.candidate_id)) { throw 'duplicate owner' }
    $owners[$owner.candidate_id] = $owner
}
$transactions = [System.Collections.Generic.HashSet[string]]::new()
$checked = foreach ($trade in $snapshot.new_rows) {
    $owner = $owners[$trade.successor_candidate_id]
    if (!$owner -or $owner.status -ne 'CLOSED_RECONCILED' -or $owner.state -ne 'CLOSED' -or
        $owner.symbol -cne $trade.symbol -or $owner.plan_hash -cne $trade.plan_hash -or
        [decimal]$owner.entry_quantity -ne [decimal]$trade.qty) { throw 'identity mismatch' }
    $entryMs = [DateTimeOffset]::Parse($trade.opened_at).ToUnixTimeMilliseconds()
    $exitMs = [DateTimeOffset]::Parse($trade.closed_at).ToUnixTimeMilliseconds()
    if (($entryMs -ne $owner.start_ms -and $entryMs -ne $owner.entry_update_ms) -or
        $exitMs -ne $owner.end_ms) { throw 'clock mismatch' }
    [decimal]$cash = 0
    foreach ($event in $owner.transactions) {
        if (!$transactions.Add([string]$event.tran_id) -or $event.symbol -cne $trade.symbol -or
            $event.time_ms -lt $owner.start_ms -or $event.time_ms -gt $owner.end_ms) { throw 'income identity/interval mismatch' }
        $cash += [decimal]$event.income_usdt
    }
    if ($cash -ne [decimal]$owner.funding_cash_flow_usdt -or
        -$cash -ne [decimal]$owner.funding_fee_usdt) { throw 'funding sign mismatch' }
    [decimal]$net = $trade.net_pnl_usdt
    if ([decimal]$trade.realized_pnl_usdt - [decimal]$trade.commission_usdt -ne $net) { throw 'cash mismatch' }
    [pscustomobject]@{Id=$trade.successor_candidate_id; Net=$net; Funding=$cash; Total=($net+$cash)}
}
foreach ($name in 'whole14', 'subsequent357') {
    $expected = $analysis.$name
    $ids = @($expected.rows.candidate)
    $group = @($checked | Where-Object Id -in $ids)
    if ($group.Count -ne $expected.summary.count -or $expected.summary.unknown_count -ne 0) { throw 'cohort mismatch' }
    [decimal]$net=0; [decimal]$funding=0; [decimal]$total=0
    foreach ($item in $group) {
        $net += $item.Net; $funding += $item.Funding; $total += $item.Total
        $row = @($expected.rows | Where-Object candidate -CEQ $item.Id)
        if ($row.Count -ne 1 -or [decimal]$row[0].canonical_net -ne $item.Net -or
            [decimal]$row[0].funding_cash -ne $item.Funding -or [decimal]$row[0].net_with_funding -ne $item.Total) {
            throw 'per-owner projection mismatch'
        }
    }
    if ($net -ne [decimal]$expected.summary.canonical_net_excluding_funding -or
        $funding -ne [decimal]$expected.summary.verified_subset_funding_cash -or
        $total -ne [decimal]$expected.summary.whole_cohort_net_including_funding) { throw 'aggregate mismatch' }
    $culture = [System.Globalization.CultureInfo]::InvariantCulture
    [pscustomobject]@{Cohort=$name; Count=$group.Count; Net=$net.ToString($culture);
        Funding=$funding.ToString($culture); Total=$total.ToString($culture); PerOwnerComparison='PASS'} | ConvertTo-Json -Compress
}

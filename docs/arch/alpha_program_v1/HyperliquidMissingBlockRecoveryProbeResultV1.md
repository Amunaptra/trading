# Hyperliquid Missing-Block Recovery Probe Result V1

Date: 2026-08-28  
Status: `SOURCE_RECOVERY_BLOCKED_AUTHORIZATION_REQUIRED`  
Authority: `RESEARCH_ONLY_SOURCE_RECOVERY`  
Runtime authority: `NONE`

## Decision

The two missing official blocks cannot be reconstructed honestly from the
Hyperliquid explorer or from a currently available free, independent public
dataset. The imported mirror therefore remains non-canonical and no outcome,
strategy, signal or V4 work is authorized from it.

This is a source-integrity block, not a strategy-performance verdict.

## Explorer probe

The frozen probe selected one successful `Alo` and one successful `Ioc`
transaction from block `676713999`. For both transaction classes,
`txDetails` returned only submitted-transaction fields under:

```text
action, block, error, hash, time, user
```

Neither response contained `response`, `fills`, `events` or any equivalent
fill-result payload. A successful submitted order does not prove whether it
filled, partially filled, who the counterparty was, or whether a liquidation
object existed. Synthesizing fill envelopes from these actions is forbidden.

Machine report:
`research_lab/reports/hyperliquid_explorer_recovery_probe_v1_20260827.json`

- Payload SHA-256:
  `3515ae5cc1b99e3e0b15202ee8680bb6a3d63721e2f388257a0502e6b6d1abe4`
- File SHA-256:
  `74ca7bd38f76d69b31437fa7799f7ff6f55d643a09e2bc4c1ff6c56ced329aa8`
- Decision: `INSUFFICIENT_FOR_FILL_ENVELOPE_RECONSTRUCTION`

## Free independent-source search

The Hugging Face Hub returned 14 datasets for the broad `hyperliquid` query.
The plausible recovery candidates were checked through Hub metadata and the
Dataset Viewer APIs without bulk download.

| Candidate | What it contains | Target-date result | Decision |
|---|---|---|---|
| `craftify2221/hyperliquid-fills-raw` | Independent raw fill Parquet | Earliest observed partition is `2025-07-29`; target is `2025-07-27` | Reject: no target coverage |
| `craftify2221/hyperliquid-builder-liquidation-panel` | Derived account-day panel | Documented window starts `2025-07-29` | Reject: derived and no target coverage |
| `gionuibk/hyperliquid-node-trades` | Trade rows and two-sided participant JSON | Does not expose canonical block/liquidation/fee/builder semantics; same publisher as incomplete mirror | Reject: schema insufficient and not independent |
| `asiletto81/hyperliquid` | Daily asset-context files | Has `asset_ctxs/20250727.csv.lz4`, not fills | Reject: wrong data class |
| `GregM/hyperliquid-perp-open-data` | Planned chain-derived feed | Manifest contains zero files | Reject: empty |

The `node-trades` schema observed through Dataset Viewer was:

```text
coin, side, time, px, sz, hash, trade_dir_override, side_info, _src
```

It cannot establish the required per-account fill envelope with block
identity, fee/PnL, builder and liquidation metadata. It therefore cannot be
used to certify or silently repair `node_fills_by_block`.

Machine-readable audit:
`research_lab/reports/hyperliquid_free_source_recovery_audit_v1_20260828.json`

Audit file SHA-256:
`6f9800b84044cfa3f941ade45c1213d160bb9bb75e439fa325c59389295b3a5e`

## Remaining authoritative route

The smallest known official target is exactly:

```text
s3://hl-mainnet-node-data/node_fills_by_block/hourly/20250727/11.lz4
```

The bucket is requester-pays. The live host has AWS CLI but no AWS identity.
Acquiring or even issuing a signed requester-pays size request therefore
requires an AWS account/credentials and explicit operator authorization for a
potential charge. No account was created and no paid transfer was started.

## Reopen gate

Source recovery may continue only through one of these paths:

1. the operator explicitly authorizes requester-pays access to the one
   official hourly object; or
2. a new independent source appears that covers `2025-07-27` and proves exact
   parity for the two missing blocks plus their neighboring blocks.

After acquisition, the two heights must be extracted, neighbor identities
must match the current hourly family, the repaired partition must be resealed,
and the canonical partition gate must be rerun. Until all four steps pass,
`canonical=false` remains binding.

## Isolation and rollback

- No raw Parquet file was rewritten.
- No fill was inferred or synthesized.
- No future outcome was read.
- Collector, V4, exchange state and capital were not changed.
- These report/document/card additions are removable without runtime rollback.

Signature: HYPERLIQUID_MISSING_BLOCK_RECOVERY_BLOCKED_AUTHORIZATION_REQUIRED

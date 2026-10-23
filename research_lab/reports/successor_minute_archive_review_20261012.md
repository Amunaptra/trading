# Minute-onset evidence acquired; economic comparison not yet completed

## New cold data ownership

Trading authority remains TrueNAS197 /mnt/SlotEng/Project/trading.
Official public USD-M1m monthly ZIPs now exist under
data_lake/raw/binance_um/monthly/klines/<SYMBOL>/1m/ . Same ten prior symbols,
12months2025-02..2026-01:120files,208,348,104compressed bytes. Each file matches
its official CHECKSUM. Completed manifestec1e4f03...62fa records URLs/digests.
Downloaded directly by NAS, not via this PC. No key/profile/mainnet transaction.
240CDN HTTP requests; ZEROexchange API requests. Download is not zero network IO.
[Official Binance archive documentation](https://github.com/binance/binance-public-data).
Existing5m files retained unchanged; no silent archive replacement. Collector's
configured5m/15m/1h/4h set remains unchanged; raw1m cold files do not imply a live
1m feed, timely receipt, executable price or coverage of all511/current small coins.

## Complete granularity check

All120months streamed:5,256,000contiguous1m rows grouped into1,051,200five-minute
blocks. Compared against prior SHA-pinned5m archives. Seven groups differ ONLY
in OPEN, all at1756449300000UTC-ms: XRP/AVAX/LINK/DOGE/BTC/SUI/ETH, August2025.
Every HIGH/LOW/CLOSE and trade count agrees. No numeric tolerance applied to those
seven opens. Amount sums are separately recorded where not exact; never claim
all volume/quote fields equal. These sparse historic opens do not explain recent
Oct2026Demo losses or prove all earlier studies invalid.

StrictV1 check stopped on first XRP mismatch before producing an alignment report.
V2 enumerated all conflicts rather than silently excluding bad months. A metadata
Counter.update(dict) error stored changed-field detail rather than integer count;
V3 fixes ONLY those counts using ALL seven sealed details, preserving V2. Raw
archives were not rescanned for that correction; price/count/grid results unchanged.
Normalizer records raw_archives_reverified=false. Regression for repeated same-field
conflicts added. Eight tests PASS Windows/NAS. Local full metadata check retains
all120files and allsevenOPEN conflicts; not an independent local raw-data replay.
V2 SHA dbce0a8f...560c; V3ac3d2d66...e66b. No economic labels were compared.

## Consequence for next source test

The earlier after-close passive-level test is not a causal before5m-close entry.
Minute history was missing and is now available. New test must arm ALL hour/side
opportunities from past information, not select eventual5m winners/candidates and
backdate their entry. A pre-parent-close stop must not use the containing5m bar's
future low/high. Both earlier and closed5m branches must consume the SAME1m-derived
tape, with these original archive conflicts retained as provenance. Do not mix
new1m opens with old5m opens and attribute that difference to timing. Historical
close-time availability remains an assumption, not actual order/fill evidence.

The detailed next experiment still needs its own frozen causal implementation /
comparison contract before economic results. This data acquisition is NOT a
profitable replacement or live entry fix. No new live gate/subscription/source,
Collector/V4/config/runtime/services/orders/capital changes. Source economic cure
OPEN; goal ACTIVE. Ops/data handoff updated after immutable cold publication.

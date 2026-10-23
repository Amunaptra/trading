# DB Migration Scope Audit - 2026-06-12

## Amaç

Canlı trading akışını bozmadan DB migration'ın gerçek kapsamını kanıtlamak:

- Hangi katmanlar DB/partition mirror kapsamına girdi?
- Hangi UI ve raporlar halen büyük runtime dosyalarını okuyor?
- Hangi katmanlar DB read-model ile çalışmaya hazır?
- Sıradaki en güvenli adım nedir?

## İş Akışı ve Roller

Ana karar ve uygulama sorumlusu Codex'tir.

Yardımcı modeller yalnızca read-only ikinci görüş için kullanılır:

- `opencode/deepseek-v4-flash-free`: mimari ikinci görüş.
- `opencode/north-mini-code-free`: kod inceleme.
- `opencode/mimo-v2.5-free`: Türkçe özet/rapor.
- `opencode/nemotron-3-ultra-free`: geniş alternatif analiz.

OpenCode sadece güvenli wrapper ile çağrılır:

```bash
python3 research_lab/scripts/run_opencode_helper.py ...
```

Wrapper canlı dosya yazmaz, timeout uygular, proje dışı input dosyalarını reddeder.

## Kanıtlanan DB Durumu

DuckDB path:

```text
/srv/ai-server/trading/data_lake/duckdb/trading_research.duckdb
```

DuckDB view sayısı: 13

Mevcut view ve satır sayıları:

```text
lake.shadow_closed_canonical                      1158
lake.shadow_positions_snapshot_raw                1170
lake.signal_shadow_events_raw                   454367
lake.signal_tradeable_plans_raw                 104473
lake.v4_closed_trades_canonical                    669
lake.v4_closed_trades_raw                          669
lake.v4_execution_decision_events_latest          1050
lake.v4_execution_decision_events_raw            25189
lake.v4_execution_quality_events_raw             13094
lake.v4_order_intents_latest                      1026
lake.v4_order_intents_raw                         1071
lake.v4_tradeable_plan_dispositions_latest        4435
lake.v4_tradeable_plan_dispositions_raw           4489
```

## Partition Mirror Durumu

Son partition mirror raporu:

```text
/srv/ai-server/trading/maintenance/reports/latest_jsonl_partition_mirror.json
```

Mirror yakalanmış durumda.

Önemli kaynaklar:

```text
signal_layer/data/decisions.jsonl                         2.18 GB
signal_layer/data/trade_plans.jsonl                       40.8 MB
signal_layer/data/tradeable_plans.jsonl                   33.2 MB
signal_layer/data/signals.jsonl                           45.5 MB
signal_layer/data/shadow_only_plans.jsonl                 33.8 MB
signal_layer/data/shadow_events.jsonl                     66.3 MB
execution_layer_v4/runtime/order_intents.jsonl            21.3 MB
execution_layer_v4/runtime/execution_decision_events.jsonl 36.7 MB
execution_layer_v4/runtime/execution_quality_events.jsonl 12.2 MB
execution_layer_v4/runtime/closed_trades.jsonl             3.9 MB snapshot rewrite
```

## DB Read-Model Kanıtları

Mevcut DB raporları:

```text
research_lab/reports/canonical_duckdb_build_report.json
research_lab/reports/duckdb_parquet_smoke_report.json
research_lab/reports/v4_db_migration_parity_report.json
research_lab/reports/v4_closed_trades_db_read_model.json
research_lab/reports/shadow_closed_db_read_model.json
research_lab/reports/shadow_vs_v4_comparison_db.json
research_lab/reports/v4_decision_reason_db_read_model.json
research_lab/reports/v4_reward_opportunity_db_read_model.json
```

V4 closed trades parity:

```text
ok: true
mode: read_only_compare_file_vs_duckdb
next gate: can_move_ui_closed_trades_to_duckdb
```

Shadow read-model:

```text
ok: true
mode: duckdb_read_model_parallel_not_live_source
source view: lake.shadow_closed_canonical
```

Reward opportunity read-model:

```text
mode: hybrid_db_read_model_closed_and_intents_db_klines_file
not: MFE halen collector kline JSONL dosyalarından okunuyor.
```

## Halen Dosya Okuyan Kritik Noktalar

### V4 UI

Dosya:

```text
/srv/ai-server/trading/execution_layer_v4/ui/app.py
```

Halen okunan büyük/akan dosyalar:

```text
runtime/order_intents.jsonl
runtime/closed_trades.jsonl
runtime/chain_telemetry.jsonl
runtime/positions_state.json
```

Not:

- V4 UI içinde DB read-model karşılaştırması var.
- Ancak kapananlar ve tarihsel performans için `closed_trades.jsonl` halen canlı okunuyor.
- DB parity hazır olduğu için sıradaki düşük riskli UI geçiş adayı budur.

### Shadow Dashboard

Dosya:

```text
/srv/ai-server/trading/signal_layer/dashboard/admin_dashboard_server.py
```

Halen okunan ağır dosyalar:

```text
signal_layer/runtime/shadow_summary.json       43.9 MB
signal_layer/runtime/shadow_positions.json     43.9 MB
```

Shadow DB endpoint mevcut:

```text
/reports/shadow_closed_db_read_model.json
```

Ama ana shadow özet akışı hâlâ `shadow_summary.json` üzerinden dönüyor.

### General Hub

Dosya:

```text
/srv/ai-server/trading/ui_layer/app.py
```

Hub/Data Lake tarafı DB raporlarını okuyor:

```text
canonical_duckdb_build_report.json
duckdb_parquet_smoke_report.json
v4_closed_trades_db_read_model.json
shadow_closed_db_read_model.json
```

Ancak proxy ile shadow runtime summary çağrıları halen UI katmanından geçebiliyor.

## Sistem Sağlığı

Son sağlık raporu:

```text
overall: warn
critical: 0
services: 16/16
files: 9/10
endpoints: 5/5
```

Tek uyarı:

```text
sentiment stale or missing
```

Bu DB migration denetimini engellemez, ama policy freshness için ayrıca ele alınmalıdır.

## Yardımcı Model İkinci Görüş Özeti

OpenCode `deepseek-v4-flash-free` ile read-only mimari ikinci görüş alındı.

Uyumlu bulgular:

- Shadow canonical/read-model promotion eksik.
- Signal lifecycle kanonik view eksik.
- Shadow-V4 eşleştirme semantiği halen güçlendirilmeli.
- Experimental/pro-scalp lane'leri DB karşılaştırma çerçevesinde eksik.
- Research/LLM tarafı DB raporlarını tüketmeye başlamalı, raw dosya parsing azaltılmalı.

## Risk Sıralı Hareket Planı

### Faz 1 - V4 UI closed/performance read source geçiş adayı

Amaç:

`execution_layer_v4/ui/app.py` kapananlar ve tarihsel performans hesabını DB read-model'den okuyabilir hale getirmek.

Güvenlik:

- Eski `closed_trades.jsonl` source fallback olarak kalacak.
- UI response içinde `source=file|db` belirtilecek.
- DB/file parity bozulursa otomatik dosya fallback.
- Canlı emir, risk router, submit, stop/profit lock değişmeyecek.

Neden ilk bu?

- V4 parity `ok=true`.
- Closed-trades UI büyüyen JSONL'i okuyor.
- Etkisi sadece UI/rapor.

### Faz 2 - Shadow UI compact DB read-model promotion

Amaç:

Shadow dashboard ana özetini 43 MB `shadow_summary.json` yerine `shadow_closed_db_read_model.json` ile besleyen paralel endpoint kurmak.

Güvenlik:

- Mevcut `/main_summary.json` bozulmayacak.
- Yeni `/reports/shadow_closed_db_read_model.json` veya `/main_summary_db.json` paralel izlenecek.
- UI switch parity kanıtından sonra yapılacak.

### Faz 3 - Signal lifecycle canonical views

Amaç:

`decisions.jsonl`, `trade_plans.jsonl`, `signals.jsonl`, `tradeable_plans.jsonl` için canonical DuckDB view/read-model oluşturmak.

Neden önemli?

- Sinyal üretim zinciri ve V4'e düşme senkronu DB üzerinden kanıtlanmalı.
- 2.18 GB `decisions.jsonl` canlı/rapor tarafında doğrudan okunmamalı.

### Faz 4 - Shadow-V4 matching semantiğini DB'de güçlendirme

Amaç:

DB comparison sadece strict identity değil, zaman/giriş yakınlığı ve demo-availability gibi reason telemetry ile açıklamalı hale gelmeli.

### Faz 5 - Research/LLM raporlarını DB-backed artifact tüketicisi yapmak

Amaç:

LLM context/evidence pack'leri raw dosya değil, kanıtlanmış DB read-model raporlarını özetlesin.

## Karar

Sıradaki en güvenli uygulama:

```text
Faz 1: V4 UI kapananlar/tarihsel performans için DB read-model kaynak seçici eklemek.
```

Bu değişiklik canlı trading davranışını değiştirmez; sadece UI okuma maliyetini ve dosya büyümesi riskini azaltır.

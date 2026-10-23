## 2026-06-04 04:30 - Data Lake Risk Router Impact Report

- Data Lake partition mirror kaynaklarına `execution_layer_v4/runtime/closed_trades.jsonl` yeniden eklendi.
- Canlı V4 kapanış dosyasına dokunulmadan sadece türetilmiş Data Lake partition kopyası temiz yeniden üretildi.
- Yeni rapor scripti eklendi: `/srv/ai-server/trading/research_lab/scripts/build_data_lake_risk_router_impact_report.py`.
- Çıktı dosyası: `/srv/ai-server/trading/research_lab/reports/data_lake_risk_router_impact_report.json`.
- Rapor V4 `order_intents` ile `closed_trades` kayıtlarını `plan_hash` üzerinden eşleştirir.
- İlk doğrulama: intents 507, closed 281, matched_closed 281, unmatched_closed 0, pnl_candles 48.
- Hub Data Lake Lab sayfasına Risk Router Etki Raporu eklendi: `http://192.168.8.61:8740/data-lake`.
- Görsel olarak 60 dakikalık kümülatif PnL OHLC mum grafiği eklendi.
- Tablolar: risk sınıfı, fingerprint nedeni, engine, risk çarpanı ve son eşleşen kapanış örnekleri.
- API eklendi: `GET /api/data-lake` içinde `risk_router`, `POST /api/data-lake/risk-router/start` manuel üretim.
- `trading-duckdb-parquet-smoke.service` artık DuckDB smoke ve Risk Router raporunu birlikte üretir; timer 30 dakikada bir çalışmaya devam eder.
- Yedekler:
  - `/srv/ai-server/trading/maintenance/scripts/partition_jsonl_incremental.py.bak_risk_router_closed_source_20260604_0425`
  - `/srv/ai-server/trading/ui_layer/app.py.bak_data_lake_risk_router_20260604_0425`
  - `/srv/ai-server/trading/ui_layer/templates/data_lake.html.bak_data_lake_risk_router_20260604_0425`
  - `/srv/ai-server/trading/ui_layer/static/app.css.bak_data_lake_risk_router_20260604_0425`
  - `/home/ollama/.config/systemd/user/trading-duckdb-parquet-smoke.service.bak_risk_router_20260604_0430`
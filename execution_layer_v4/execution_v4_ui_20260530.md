# Execution Layer V4 UI - 2026-05-30

Amaç: V4 için eski dashboardlardan bağımsız, read-only Flask UI kurmak.

Kapsam:
- UI klasörü: `/srv/ai-server/trading/execution_layer_v4/ui`
- Local kaynak: `Y:\STECH\STECH\SELCUK\execute_layer_v3\execution_layer_v4\ui`
- Port: `8094`
- Backend endpoint:
  - `/api/health`
  - `/api/snapshot`
  - `/api/raw/<name>`

Veri kaynakları sadece V4 içindedir:
- `config/settings.json`
- `reports/latest_telemetry_audit.json`
- `reports/latest_decision_report.json`
- `reports/latest_lifecycle_reconcile.json`
- `reports/latest_profit_lock_mirror.json`
- `runtime/entry_submit_result.json`
- `runtime/protect_position_result.json`
- `runtime/latest_order_intent.json`
- `runtime/order_intents.jsonl`
- `runtime/closed_trades.jsonl` varsa okunur.

UI read-only olarak tasarlandı. Emir açma, emir kapama, config değiştirme butonu yok.

Ana paneller:
- Signal Sync
- Execution
- Pozisyonlar
- Candidates
- Son Kapananlar
- Engine Performansi

Not:
- Kapanan kayıtlar ve engine performansı V4 `closed_trades.jsonl` üretmeye başladığında otomatik dolacak.
- Mevcut ilk sürüm Flask/Jinja + vanilla JS/CSS ile tutuldu; tasarım sonradan kolayca değiştirilebilir.

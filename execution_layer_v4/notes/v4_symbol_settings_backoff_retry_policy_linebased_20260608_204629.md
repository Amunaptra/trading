# v4_symbol_settings_backoff_retry_policy_linebased_20260608_204629

Purpose:
- Add line-based retry/backoff policy to symbol_settings_reconcile_once.py.
- Prevent Binance leverage endpoint -1007 timeout from being retried every timer cycle.
- READY olmayan semboller preparation state içinde kalır, ama backoff süresi dolmadan Binance'e tekrar yazma yapılmaz.

Rules:
- READY fresh => reuse
- next_retry_at future => skip write, keep existing state
- margin invalid symbol -1121 => FAILED, next_retry_at +24h
- leverage timeout -1007 => UNKNOWN, retry backoff:
  retry <= 3: 60s
  retry <= 10: 300s
  retry > 10: 900s
- Generic failures same backoff.

Rollback:
cp -a backups/symbol_settings_backoff_retry_policy_linebased/symbol_settings_reconcile_once.py.bak_v4_symbol_settings_backoff_retry_policy_linebased_20260608_204629 symbol_settings_reconcile_once.py
python3 -m py_compile symbol_settings_reconcile_once.py

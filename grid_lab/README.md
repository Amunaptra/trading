# Grid Lab (V0a - Eligibility Only)

Plan: /srv/ai-server/trading/GRID_REGIME_FILTERED_BOT_PLAN.md
Bu kol HICBIR EMIR ACMAZ. Mevcut rapor/runtime verilerini okuyup
runtime/grid_candidates.json uretir (hangi sembol grid rejimine uygun).

- scripts/build_grid_candidates.py : eligibility engine (15 dk timer)
- config/grid_lab.json             : esik ayarlari (default merge)
- runtime/grid_candidates.json     : cikti sozlesmesi (plan dokumanindaki sema)

Sonraki faz: V0b grid_shadow_simulator.py (>=200 shadow grid + fee-sonrasi
pozitif beklenti terfi kapisi gecilmeden gercek emir yok).

Imza: Claude (Fable 5) - operator onayi ile, 2026-07-09

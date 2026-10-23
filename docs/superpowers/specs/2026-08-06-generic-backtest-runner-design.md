# Generic Strateji Backtest Runner + Rejim Konsolidasyonu — Faz 1 Tasarim

Tarih: 2026-08-06
Durum: TASLAK — operator onayi bekliyor
Imza: Claude (Fable 5)

## Amac
Kanitli makineyi (PIT parquet load + cost_model + outcome-replay + purged-OOS + fit_no_trade_threshold +
evaluator + leakage/overfit guard) **generic** bir runner'a sarmak; boylece Faz3 (abstention-first yonlu) ve
Faz4 (grid) ayni durust sekilde olculur. Trend-continuation'i tekrar olcmek DEGIL.

## Mimari
### 1. common/ paketi (reuse toplanir)
`research_lab/validation_harness/common/` : data_load (dataset_manifest.load_klines/load_funding/list_symbols/
split_for_time reuse), cost (apply_cost_model reuse), replay_outcome (candidate_replay._replay_outcome'un
strateji-agnostik cikarilmasi: entry_time/entry_price/side/stop/targets -> first-passage/MFE-MAE/exit),
regime (KANONIK tek modul; trend/regime_labeler + alpha/regime_panel duplicate'i birlestir; frozen
MarketRegimeV1 contract'i korunur), evaluate (evaluator.evaluate + write_signed_report reuse),
guards (leakage/threshold-mutation/random-selector/event-time reuse).

### 2. Strateji arayuzu (tak-cikar)
`Strategy.generate_candidates(symbol, bars_by_tf, regime_asof) -> list[Candidate]`
- Candidate: side, entry_time_ms, entry_ref_price, stop, targets/RR, meta.
- **Abstention-first burada:** strateji az/hic candidate donebilir (NO_TRADE birinci-sinif).
- Runner: PIT load + regime as-of + generic replay_outcome + cost + split + evaluate.

### 3. Runner
`run_backtest(strategy, data_root, split_contract, cost_contract, out_dir)` -> imzali validation raporu,
`NOT_PROMOTION_ELIGIBLE` damgali, ayni per-split/per-regime/cost-stress/first-passage ciktisi.

### 4. Regime konsolidasyon (Faz2 koprusu)
Tek `common/regime.py`: compute_regime_features(btc_4h)+fit_train_thresholds+apply_regime_labels+asof_regime;
frozen `MarketRegimeV1` esik contract'i degismez. Iki eski kopya buna delege eder.

## Durust cipalar (korunur)
- NOT_PROMOTION_ELIGIBLE; V4/shadow/sermaye YOK. Cost + purged-OOS + overfit-guard (random-selector) + PIT.
- Frozen contract reuse: CostModelV1, MarketRegimeV1 (kod refactor seal'i bozmaz; seal contract-hash uzerinde).
- **Parity kabul testi:** mevcut trend-continuation'i strateji-plugin olarak sar; generic runner ciktisi
  dogrudan harness ciktisiyla BIREBIR (lossless refactor kaniti).

## Kapsam (YAGNI)
Faz1 = common/ + strateji arayuzu + generic runner + regime konsolidasyon + parity. Grid replay (Faz4) ve
abstention-first strateji (Faz3) HARIC. Canli/V4 dokunulmaz.

## Kabul
(1) parity: trend-continuation plugin == dogrudan harness (metrik birebir). (2) golden/leakage testleri PASS.
(3) regime tek modul; iki eski kopya delege, degerler ayni. (4) NOT_PROMOTION_ELIGIBLE korunur.

## KARAR (operator): B — Tam Seal Seremonisi

Her backtest kosusu `verify_operator_seal` gecmek zorunda (frozen contract-hash + operator-imzali card +
required token'lar). Is akisi: (1) strateji icin spec/card hazirlanir + frozen contract hash'leri sabitlenir,
(2) OPERATOR card'i imzalar (signature token), (3) runner her kosuda seal'i verify eder; spec degisince
re-freeze + re-sign. Parity testi mevcut sealed trend-continuation ile (yeni imza gerekmez). Faz3/4
stratejileri kendi seal'ini alir (operator imzalar). Dev/unsealed mod YOK.

Seal baglamasi fail-closed'dur: stratejinin yalniz `strategy_id` beyan etmesi yeterli degildir. Runner,
izinli plugin modul/sinif kimligini ve `seal_id` degerini kayitli strateji-spesifik verifier ile
eslestirir. Kayitsiz veya baska bir stratejinin muhrunu odunc alan plugin kosamaz. Imzali raporun kod
paketi hash'i generic runner altindaki plugin kaynaklarini da kapsar.

# Generic Backtest Runner + Regime Consolidation — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development veya superpowers:executing-plans. Adimlar `- [ ]`.

**Goal:** Kanitli validation makinesini generic bir runner'a sarmak; strateji tak-cikar (abstention-first NO_TRADE), Faz3/4 icin ayni durust olcum.

**Architecture:** `_replay_outcome` zaten strateji-agnostik (entry_index/side/entry_price/stop/risk_r). Trend'e ozel olan yalniz candidate uretimi. Yeni `common/` + `generic_runner/`: strateji `generate_candidates` verir, runner mevcut replay_outcome+apply_cost_model+evaluate+verify_operator_seal ile olcer. Sealed harness'a DOKUNULMAZ; reuse import.

**Tech Stack:** Python 3, pandas, numpy, pyarrow; research_lab/.venv; ProcessPoolExecutor.

## Global Constraints
- Her kosu `verify_operator_seal` gecmeli (KARAR B). Dev/unsealed mod YOK.
- Cikti `NOT_PROMOTION_ELIGIBLE`; V4/shadow/sermaye/canli YOK.
- Frozen contract reuse: CostModelV1, MarketRegimeV1 degismez.
- Sealed `trend_continuation_pullback_v1` modullerine YAZMA; sadece import.
- Test: `research_lab/.venv/bin/python -m pytest`. Sik commit.

## File Structure
- Create `research_lab/validation_harness/common/__init__.py`
- Create `research_lab/validation_harness/common/replay_outcome.py` — `replay_outcome(one_hour, entry_index, side, entry_price, stop_price, risk_r) -> (dict|None, str|None)` (candidate_replay._replay_outcome mantiginin aynen tasinmasi + OUTCOME_BARS/ONE_HOUR_MS/has_regular_bars).
- Create `research_lab/validation_harness/common/regime.py` — kanonik regime; regime_labeler'dan re-export.
- Create `research_lab/validation_harness/common/strategy.py` — `Candidate` dataclass + `Strategy` Protocol.
- Create `research_lab/validation_harness/generic_runner/{__init__.py,run_backtest.py}`
- Create `research_lab/validation_harness/generic_runner/strategies/trend_continuation_plugin.py`
- Create `research_lab/validation_harness/generic_runner/tests/{test_replay_outcome_parity.py,test_runner_parity.py}`

---

### Task 1: common/replay_outcome.py (strateji-agnostik outcome replay)
**Files:** Create common/replay_outcome.py, common/__init__.py ; Test tests/test_replay_outcome_parity.py
**Interfaces:** Produces `replay_outcome(one_hour: pd.DataFrame, entry_index:int, side:str, entry_price:float, stop_price:float, risk_r:float) -> tuple[dict|None,str|None]`; cikti candidate_replay._replay_outcome ile birebir (first_passage, mfe_r, mae_r, mfe_giveback_r, exit_reason/time/ref).
- [ ] Step 1: Parity failing test: sabit one_hour frame (>=OUTCOME_BARS bar); `_replay_outcome as ref` ve yeni `replay_outcome` ayni girisle birebir esit -> FAIL.
- [ ] Step 2: `research_lab/.venv/bin/python -m pytest .../test_replay_outcome_parity.py -v` -> FAIL.
- [ ] Step 3: candidate_replay._replay_outcome govdesini+sabitleri common/replay_outcome.py'ye AYNEN tasi, public export et.
- [ ] Step 4: pytest -> PASS.
- [ ] Step 5: Commit `feat(backtest): strateji-agnostik replay_outcome (parity)`.

### Task 2: common/regime.py (kanonik re-export)
**Files:** Create common/regime.py ; Test tests/test_regime_reexport.py
**Interfaces:** Produces compute_regime_features/fit_train_thresholds/apply_regime_labels/asof_regime/write_thresholds (regime_labeler ile ayni).
- [ ] Step 1: Test: sabit 4h frame; common/regime.apply_regime_labels+asof_regime == regime_labeler -> FAIL.
- [ ] Step 2: pytest -> FAIL.
- [ ] Step 3: common/regime.py: regime_labeler'dan re-export.
- [ ] Step 4: pytest -> PASS.
- [ ] Step 5: Commit `refactor(backtest): kanonik common.regime`.

### Task 3: common/strategy.py (Candidate + Strategy arayuzu)
**Files:** Create common/strategy.py ; Test tests/test_strategy_interface.py
**Interfaces:** Produces `@dataclass(frozen=True) Candidate(symbol,side,decision_time,entry_time,entry_index,entry_price,stop_price,risk_r,split,market_regime,opportunity_id,meta)`; `class Strategy(Protocol): strategy_id:str; def generate_candidates(self,symbol,bars_by_tf,regimes)->list[Candidate]`.
- [ ] Step 1: Test: AlwaysAbstain -> []; OneCandidate -> [Candidate]; tipler dogru -> FAIL.
- [ ] Step 2: pytest -> FAIL.
- [ ] Step 3: common/strategy.py yaz.
- [ ] Step 4: pytest -> PASS.
- [ ] Step 5: Commit `feat(backtest): Strategy/Candidate arayuzu`.

### Task 4: generic_runner/run_backtest.py (seal-enforced orchestrator)
**Files:** Create generic_runner/{run_backtest.py,__init__.py} ; Test tests/test_runner_smoke.py
**Interfaces:** Consumes common.replay_outcome, common.regime, common.strategy; dataset_manifest.{load_klines,load_funding,list_symbols,build_dataset_manifest,verify_operator_seal,is_stablecoin_pair}; cost_model.apply_cost_model; evaluator.{evaluate,write_signed_report}. Produces `run_backtest(strategy,root,data_root,output_dir,max_symbols=0,symbol_workers=4)->dict`.
- [ ] Step 1: Test: run_backtest(AlwaysAbstain(),...,max_symbols=5) -> 0 candidate, seal PASS, promotion_eligibility=NOT_PROMOTION_ELIGIBLE, cikti dosyalari var -> FAIL.
- [ ] Step 2: pytest -> FAIL.
- [ ] Step 3: run_backtest.py yaz: verify_operator_seal(fail-closed) -> manifest -> BTC4h regime fit+apply -> her symbol bars_by_tf yukle + strategy.generate_candidates + candidate->replay_outcome->replay dict(opportunity_id/symbol/side/split/decision_time/entry_time + market_regime=asof_regime)->apply_cost_model -> evaluate(strategy_id=...) -> write_signed_report (validation_report.json+sig+latest).
- [ ] Step 4: pytest -> PASS.
- [ ] Step 5: Commit `feat(backtest): seal-enforced generic run_backtest`.

### Task 5: trend_continuation_plugin.py (parity plugin)
**Files:** Create generic_runner/strategies/trend_continuation_plugin.py ; Test tests/test_plugin_candidates.py
**Interfaces:** Produces `TrendContinuationPullbackStrategy(Strategy)`; generate_candidates = generate_symbol_replays'in CANDIDATE kismi (outcome/cost cagirmaz). Consumes candidate_replay.{prepare_1h,prepare_direction_4h,_directional_expansion,_asof_direction}, common.regime.asof_regime, dataset_manifest.split_for_time.
- [ ] Step 1: Test: bir sembol icin plugin candidate alanlari (entry_index,side,entry_price,stop,risk_r,decision_time) == generate_symbol_replays replay alanlari -> FAIL.
- [ ] Step 2: pytest -> FAIL.
- [ ] Step 3: plugin yaz (candidate mantigini ayikla).
- [ ] Step 4: pytest -> PASS.
- [ ] Step 5: Commit `feat(backtest): trend-continuation Strategy plugin`.

### Task 6: Full parity (runner+plugin == dogrudan harness)
**Files:** Test tests/test_runner_parity.py
- [ ] Step 1: Test: max_symbols=8 ayni veri; run_backtest(TrendContinuationPullbackStrategy()) raporunun splits.validation.primary_metrics + per_regime + first_passage_R, dogrudan trend harness kucuk kosusuyla birebir -> FAIL/karsilastir.
- [ ] Step 2: pytest -> FAIL.
- [ ] Step 3: Uyumsuzlugu (candidate alan/siralama/split) plugin/runner'da hizala; sealed harness'a dokunma.
- [ ] Step 4: pytest -> PASS (lossless kanit).
- [ ] Step 5: Commit `test(backtest): parity generic==direct`.

## Self-Review
- Spec coverage: common/ + strategy arayuzu + generic runner + regime + parity + seal-enforce = Task 1-6. Grid/directional kapsam disi (dogru).
- Placeholder yok: yeni kod imza+tarif net; reuse icin kaynak dosya:fonksiyon referansi (DRY).
- Tip tutarliligi: Candidate alanlari Task3'te tanimli, Task4/5 ayni alanlari kullanir.

Imza: Claude (Fable 5)

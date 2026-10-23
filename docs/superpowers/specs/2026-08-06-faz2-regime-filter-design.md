# Faz 2 — Rejim Filtresi Tasarimi (RegimeGateV1)

Tarih: 2026-08-06
Durum: ONAYLANDI (operator) — implementasyon plani icin hazir
Imza: Claude (Fable 5)
Referans spec'ler: [[2026-08-05-money-making-foundation-roadmap]], [[2026-08-06-generic-backtest-runner-design]]

## Baglam
Yol haritasi Faz 2: trend / range / chop rejim filtresi; hem abstention-first yonlu kol hem
rejim-filtreli grid kolu buna baglanir; backtest'te valide edilir.

Kritik bulgu: rejim siniflandirici SIFIRDAN degil. Dondurulmus, muhurlu `MarketRegimeV1`
(BTC-4h global) zaten her 4h mumu 9-etiketli izgaraya sokuyor:
- trend ekseni: `up` / `down` / `range` (EMA50 egim + fiyat-vs-EMA50)
- vol ekseni: `low` / `normal` / `high` (rv30 tercilleri, train-fit)
- birlesik etiket: `{trend}_{vol}` + `warmup_undefined`
- PIT-guvenli `asof_regime(decision_time_ms)` okumasi mevcut.

`common/regime.py` bu fonksiyonlari kanonik olarak re-export ediyor. Dondurulmus-kontrat kurali:
MarketRegimeV1 DEGISMEZ. Faz 2 bunun USTUNE ince bir deterministik kapi katmani ekler.

## Karar (operator onayli)
Secim: **Dondurulmus V1 uzerine deterministik adaptor** (global BTC-4h). Yeni sembol-bazi rejim
modeli fit EDILMEZ. Amac siniflandirici icat etmek degil; mevcut 9 etiketi direction/grid
kararlarinin anlayacagi {trend, range, chop} kapisina cevirmek. Sembol-bazi overlay bu fazda YOK,
yalniz ileri faz icin dokumante edilmis extension point birakilir.

## Vizyon / Mimari

```
BTC-4h -> MarketRegimeV1 (frozen) -> 9 etiket (up/down/range x low/normal/high)
                                            |
                                            v
                          RegimeGateV1 adaptor (yeni, saf fonksiyon)
                                            |
              +-----------------------------+-----------------------------+
              v                             v                             v
       gate=trend (+yon)             gate=range                  gate=chop / undefined
       -> directional kol            -> grid kol                 -> her iki kol NO_TRADE
```

### Yeni dosyalar (yalniz common/ + generic_runner/ — MUHURLU pakete YAZILMAZ)
- `common/regime_filter.py` — saf, deterministik adaptor (9-etiket string -> RegimeGateV1).
- `generic_runner/regime_gate_report.py` — costed_rows'u gate'e gore kirip, muhurlu `evaluator`'in
  istatistik yardimcilarini IMPORT ederek per-gate metrik+CI uretir.
- `generic_runner/tests/` — gate esleme golden + PIT + parity testleri.

### Dokunulan tek mevcut dosya
- `generic_runner/run_backtest.py` — her costed_row'a `regime_gate` alani eklenir ve rapora
  `per_regime_gate` blogu iliStirilir. Mevcut ciktinin geri kalani BIREBIR korunur (legacy field parity).

Muhurlu paketler (`trend_continuation_pullback_v1/*`, ozellikle `evaluator.py`) yalniz IMPORT edilir,
ASLA yazilmaz.

## RegimeGateV1 kontrati (adaptorun kalbi)

Cikti — immutable, saf fonksiyon uretimi:

```python
@dataclass(frozen=True)
class RegimeGateV1:
    gate: str          # "trend" | "range" | "chop" | "undefined"
    direction: str     # "up" | "down" | "none"
    map_version: str   # sabit: "RegimeGateV1"
    reason: str        # mapping kararini aciklar (izlenebilirlik)
    source_label: str  # kaynak 9-etiket
```

### Dondurulmus esleme tablosu (GATE_MAP_VERSION = "RegimeGateV1")

| 9-etiket | gate | direction | reason |
|---|---|---|---|
| up_low, up_normal | trend | up | directional_low_or_normal_vol |
| down_low, down_normal | trend | down | directional_low_or_normal_vol |
| range_low, range_normal | range | none | rangebound_low_or_normal_vol |
| up_high, down_high, range_high | chop | none | high_vol_row_maps_to_chop_risk_off |
| warmup_undefined | undefined | none | warmup_undefined_insufficient_history |

Gerekce: yuksek-vol satiri komple chop/risk_off. Yuksek volde whipsaw/likidasyon riski nedeniyle
ne yonlu ne grid; kapi kapali. Bu esleme tablosu bu spec'te DONDURULUR; degisirse map_version
degisir ve re-sign gerekir.

### API (tek kaynak, iki kol buna baglanir)
- `gate_for_label(label: str) -> RegimeGateV1` — saf esleme (bilinmeyen etiket -> undefined, fail-safe).
- `gate_asof(market_regimes, decision_time_ms) -> RegimeGateV1` — V1'in `asof_regime`'i uzerinden PIT-guvenli.
- `is_long_eligible(g)`  -> `g.gate == "trend" and g.direction == "up"`
- `is_short_eligible(g)` -> `g.gate == "trend" and g.direction == "down"`
- `is_grid_eligible(g)`  -> `g.gate == "range"`
- chop / undefined -> her iki kol icin False (abstention-first NO_TRADE).

## per_regime_gate raporu & edge-koşullama kapısı

`regime_gate_report.py`, `costed_rows`'u `regime_gate` uzerinden gruplayip her gate icin
(`trend` / `range` / `chop`) muhurlu `evaluator`'in mevcut metriklerini (PF, cluster-bootstrap CI,
n, first-passage R) IMPORT ederek uretir. Sonuc `validation_report.json` icine `per_regime_gate`
blogu olarak yazilir.

### Kapi — uc durumlu (operator kararli; otomatik promote/canli/V4/sermaye YOK)
1. **FAIL** — mekanik testler (gate golden + PIT + legacy-field parity) yesil DEGILSE. Ilerleme yok.
2. **TELEMETRY_ONLY / SHADOW_ONLY** — mekanik yesil AMA edge ayrismasi belirsiz (trend vs chop ayrimi
   zayif/istikrarsiz). Filtre yalniz telemetri/shadow olarak kalir; karar kolu baglanmaz.
3. **OPERATOR_REVIEW_PASS** — mekanik yesil VE ayrisma dogru yonde ve stabil (trend gate'inde metrik
   daha iyi, chop'ta bozulur/negatife doner; purged-OOS'ta yon tutarli). Rapor + imzali kart operatore
   sunulur; ilerleme operator onayiyla.

Her uc durumda da: otomatik promote YOK, canli YOK, V4 dokunulmaz, sermaye YOK, NOT_PROMOTION_ELIGIBLE.

Sayisal HARD-STOP esigi bu fazda TANIMLANMAZ (operator karari); ayrismanin stabil/dogru-yon yorumu
imzali kart + rapor uzerinden operatore aittir.

## Test, parity, seal, extension point

### Testler (sunucuda unittest; pytest yok)
- **Gate golden:** 10 etiketin (9 + warmup_undefined) tamami icin gate/direction/reason birebir dogrulama.
- **PIT:** `gate_asof` gecmis bar secer, gelecek sizmaz (searchsorted right-1 semantigi V1 ile ayni).
- **Legacy field parity:** `run_backtest` ciktisinin `per_regime_gate` ve satir-ici `regime_gate`
  ALANLARI HARIC her alani (splits.validation/capacity primary_metrics, per_regime, first_passage_R,
  included_count, costed outcome degerleri) Faz 1 sonucuyla BIREBIR ayni. Yeni alanlar eklenebilir;
  mevcut metrik/costed degerleri DEGISMEZ.

### Seal / Karar B
Rapor yalniz seal-enforced `run_backtest` ciktisindan turer; adaptor deterministik saf fonksiyon.
Esleme tablosu spec'te dondurulur; degisirse map_version degisir + re-sign. Dev/unsealed mod yok.

### Cikti disiplini
`NOT_PROMOTION_ELIGIBLE` korunur; V4/canli/sermaye YOK.

### Extension point (YAGNI — yalniz iskele)
`SymbolRegimeOverlay` Protocol imzasi DOKUMANTE edilir (Faz 3+ sembol-bazi ortu icin). Bu fazda
implementasyon YOK, cagrilmaz. Amac: ileride global gate'e sembol-bazi range/chop ortusu eklenebilecegini
mimari olarak isaretlemek.

## Kabul kriterleri (ozet)
1. `common/regime_filter.py` saf/deterministik; 10-etiket golden + PIT testleri yesil.
2. `run_backtest` legacy-field parity yesil; `per_regime_gate` + `regime_gate` alanlari eklenmis.
3. `regime_gate_report.py` per-gate metrik+CI'yi muhurlu evaluator'i IMPORT ederek uretir.
4. `trend_continuation` plugin ile seal'li kosu -> per_regime_gate raporu; kapi durumu (FAIL /
   TELEMETRY_ONLY / OPERATOR_REVIEW_PASS) operatore imzali kart ile sunulur.
5. Muhurlu pakete yazma YOK; NOT_PROMOTION_ELIGIBLE; V4/sermaye YOK.

## Kapsam disi (YAGNI)
- Sembol-bazi rejim overlay (Faz 3+ adayi; yalniz extension point).
- Grid range-fill replay (Faz 4).
- Abstention-first yonlu strateji plugin'i (Faz 3).
- Sayisal HARD-STOP esigi (operator istemedi).
- Canli/shadow/demo entegrasyonu (backtest yesil sonrasi ayri kol).

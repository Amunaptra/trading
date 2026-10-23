# Rejim-Filtreli Grid Bot Plani (Yan Proje)

Tarih: 2026-07-09
Durum: V0a AKTIF (2026-07-09) - eligibility timer calisiyor; sirada V0b shadow simulator
Sahip: operator + asistan ortak tasarimi

## Temel Fikir

Klasik grid bot degil, sistemin mevcut veri avantajini kullanan **rejim secen akilli grid**:
yalniz sistem "range rejimi" gordugunde aktif olur. Trend motorlari ile is bolumu:
trend motoru yonlu islem acar, grid motoru range'de kucuk tekrarlar yakalar.
Ayni sembolde asla kavga etmezler (bkz. sembol arbitraji).

Klasik grid'in olum nedeni: piyasa trend yaparken range sanip ters yonde pozisyon
biriktirmesi. Sistemin rejim/breadth/Chronos/sinyal-yogunlugu verisi bunu engeller.

## Mimari Zincir

```
Signal Layer + Research Raporlari (MEVCUT)
  -> Grid Eligibility Engine   (build_grid_candidates.py - YENI, hafif birlestirici)
  -> Grid Plan Generator       (spacing/count/size - YENI)
  -> Grid Shadow Simulator     (V0 - emir acmaz)
  -> [terfi kapisi gecilirse] Grid Position Manager (YENI, ayri emir yoneticisi)
```

## KRITIK TASARIM KARARLARI (tartismada netlesenler)

1. **Rejim tespiti YENIDEN INSA EDILMEZ, TUKETILIR.** Eligibility engine mevcut
   raporlari okur: meta_regime_forecast, regime_state_machine, market_breadth,
   market_sentiment_advice, chronos consensus (run_forecast_layer ciktisi),
   latest_signals long/short yogunlugu, ATR/likidite verisi. Ayni gercegin ikinci
   kopyasi uretilmez (tek source-of-truth kurali).

2. **Ucret + funding matematigi birinci sinif vatandas.** Grid izgara basina kucuk
   kar uretir; taker ucretle matematiksel olarak olu dogar -> **maker-only limit
   zorunlu**. Biased grid pozisyon tasir -> **funding rate** eligibility kriteri
   (OI/market-flow verisi mevcut). V0 simulator karneleri UCRET+FUNDING SONRASI
   net ile yazilir; aksi 300 shadow ornegi pembe yalan soyler.

3. **Sembol arbitraji: trend motoru HER ZAMAN oncelikli.** V4 one_way_mode_only
   calisiyor; ayni sembolde aktif V4 pozisyonu / bekleyen plan varken grid BLOKE.
   Aksi halde pozisyonlar netlesir, V4 reconcile/koruma zinciri bozulur.

4. **V4 execution yeniden kullanilmaz; grid kendi emir yoneticisini ister.**
   V4 = tek-pozisyon yasam dongusu makinesi; grid = surekli re-quote edilen
   6-12 emirlik envanter yonetimi. V4'ten alinacaklar: binance client katmani,
   symbol_rules, exchange_info cache, telemetri desenleri. Grid Position Manager
   sifirdan yazilir - ANCAK shadow karnesi gecerse (bu yuzden V0 shadow-first).

5. **Binance min-notional kisiti grid granulerligini sinirlar.** Emir basina
   ~5-20 USDT minimum; seviye sayisi ATR'ye degil butceye gore de kisilir.
   Plan generator'a min-notional kontrolu ilk gunden girer (exchange_info hazir).

6. **Bellek dersi (8 Tem OOM):** simulator yalniz eligible top 10-20 sembolde,
   streaming calisir; tum evreni bellege almaz.

## Grid'e Uygunluk Kriterleri

UYGUN: 15m/1h range icinde; ATR yeterli ama patlayici degil; spread dusuk;
long/short sinyalleri dengeli; Chronos neutral/dusuk yonlu; breakout yok;
ust TF tek yonde cok guclu degil; funding makul; sembolde aktif V4 islemi yok.

UYGUN DEGIL: 4h guclu trend; breakout_up20/down20 aktif; Chronos strong_agreement;
tek tarafli sinyal yigilmasi; yuksek slippage / dusuk likidite; haber/pump;
asiri funding; sembolde trend motoru pozisyonu/plani var.

Sinyal yogunlugu esleme: long >> short -> long-biased grid veya kapali;
short >> long -> short-biased veya kapali; dengeli -> neutral grid adayi.

## Grid Turleri

1) Neutral Range Grid (yatay piyasa, cift yon)
2) Long-Biased Grid (diplerde ekle, tepelerde azalt)
3) Short-Biased Grid (yukseliste ekle, dususte azalt)

## Cikti Sozlesmesi

`signal_layer/runtime/grid_candidates.json` - sembol basina:
```json
{
  "symbol": "FIDAUSDT",
  "grid_eligible": false,
  "grid_mode": "blocked",
  "reason": "chronos_strong_direction_conflict_or_breakout",
  "range_low": 0.0235, "range_high": 0.0263,
  "atr_pct": 3.7,
  "suggested_grid_count": 6,
  "suggested_spacing_pct": 0.6,
  "risk_score": 0.82
}
```
range_low/high: Donchian/Bollinger/son swing. spacing: ATR'ye gore.
count: range genisligi + BUTCE/min-notional'a gore. size: volatilite+likidite.
NOT: grid_candidates.json tek basina da urun - "sembol range rejiminde" bilgisi
LLM evidence paketine girdi olarak eklenebilir.

## Risk Kurallari (grid stopsuz CALISMAZ)

max_grid_notional, max_position_count, max_drawdown_per_symbol,
range_break_stop (yapisal/ATR tamponlu - sahte kirilim dersi unutulmasin),
time_stop, trend_stop (rejim degisirse), liquidity_stop,
global kill: sentiment extreme / breadth tek tarafli.
Range kirilim ani envanter kaybi = SINIRLI ve onceden hesapli olmali.

## Fazlar ve Terfi Kapilari

- V0a: build_grid_candidates.py - mevcut raporlari birlestiren salt-okunur
  eligibility scripti, 15 dk timer. Sifir risk. (~1 gunluk is)
- V0b: grid_shadow_simulator.py - eligible top-N sembol, collector 10s fiyat,
  ucret+funding dahil muhasebe. Metrikler: fill sayisi, ort maliyet, MAE,
  net kar, trend-kirilim zarari, "hic islem yapmasaydim" karsilastirmasi.
- Karne: grid_performance_report.json + SAYISAL terfi kapisi BASTAN yazili:
  >=200 shadow grid, ucret-sonrasi pozitif beklenti, range-kirilim kaybi
  butcenin %X'i altinda. (Kapiyi sonuc gorduktan sonra koymak = kendini kandirmak)
- Grid Position Manager tasarimi - ancak karne gecerse.
- Demo real orders: kucuk notional, maker-only, sembol basina butce 200-400 USDT.

## Sonraki Adim

Bu plan shadow tarafi calismasi bittikten sonra V0a ile baslar.

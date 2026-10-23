# Para-Kazandiran Sistem Temeli — Yol Haritasi (Proje Decomposition)

Tarih: 2026-08-05
Durum: ONAYLANDI (operator) — Faz 0'dan baslaniyor
Imza: Claude (Fable 5)

## Baglam
Aylarca yonlu-sinyal ekseninde arandi; sonuc her seferinde maliyet-tabani (platform-floor).
Ama canli kapanis verisi ONLARCA BUGLI motorun cikitisi (gateway leverage, ters-yon, IOC/protection
hatalari) — "edge yok" bu KIRLI veriye guvenle kanitlanamaz. Elimizdeki gercek koz: yuzlerce coin icin
biriktirilmis kline/OI/mum verisi -> canli para yakmadan TEMIZ backtest.

## Vizyon
Tek, temiz, dogru bir TEMEL uzerine iki-kollu portfoy:
- **Abstention-first yonlu sistem:** "hangi isleme GIRELIM" degil "hangi isleme GIRMEYELIM."
  NO_TRADE birinci-sinif. Az islem = dusuk maliyet = yuksek konviksiyon.
- **Rejim-filtreli grid:** trend'de yonlu, range'de grid, belirsizde NO_TRADE. Tek-tarafli gitme.

## Durust cipalar (birakmiyoruz)
- Maliyet tabani gercek (~%0.1-0.26/islem). Buyukluk notr; islem-basi HAREKET buyuklugu belirler.
- Backtest de yalan soyler: harness'a purged-OOS + maliyet-modeli + coklu-test GOMULU olacak
  (compression/EMA/BTC-ATR'i dogru olduren disiplin). Temiz sonuc yesil de kirmizi da OLSA guvenilir.
- Canli paraya gecis YOK; sira: backtest yesil -> shadow -> demo -> belki canli.

## Decomposition + Sira
### Faz 0 — Hijyen (ucuz, hemen)
- Kirli closed-trade kayitlarini ARSIVLE (silme; geri-donulebilir).
- Shadow sistemini emekli et (servis stop+disable).
- Hub/UI temizligi: emekli/calismayan servisleri hub sayfasindan KALDIR; olu linkleri temizle.
- Memory: changelog audit-izini SILME; index'te eski fix-gurultusu icin surfacing/agirlik ayari.

### Faz 1 — TEMEL: Backtest harness
Accumulated kline/OI/mum uzerinde PIT + maliyet-modelli + look-ahead-safe + purged-OOS + coklu-test.
Mevcut `research_lab/validation_harness` (dataset_manifest / cost_model / candidate_replay / evaluator)
reuse-audit; sifirdan degil.

### Faz 2 — TEMEL: Rejim filtresi
trend / range / chop siniflandirici. Hem yonlu hem grid buna baglanir. Backtest'te valide edilir.

### Faz 3 — Abstention-first yonlu sistem
Bilesenler: filtre / rejim secimi / execution kalitesi / hedef-RR geometrisi / NO_TRADE disiplini.
Rejim filtresi uzerinde; backtest'te kanitlanir.

### Faz 4 — Rejim-filtreli grid
Ayni rejim filtresi uzerinde; backtest'te kanitlanir.

## Kapi
Her faz backtest'te (purged-OOS, maliyet-sonrasi, coklu-test) pozitif VE stabil ise ilerler; degilse
HARD-STOP / o kol durur. Canli motor ancak backtest+shadow+demo yesil verirse.

## Referans
[[no-redundant-research-known-failures]] (bu bir tekrar-arastirma degil; ilk TEMIZ olcum),
[[v4-llm-loss-forward-test]], [[grid-bot-plan-next-phase]].

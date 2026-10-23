# Trading Operations Rules

Bu dosya, canli trading altyapisinda degisiklik yaparken uyulacak operasyon kanunlarini tanimlar.

## 1. Tek Canli Hedef

- Canli trading host: TrueNAS `192.168.100.197` (2026-09-10 devir)
- SSH kullanicisi: `Selcuk` (sudo)
- Host dosya koku: `/mnt/SlotEng/Project/trading`
- Container ici kok: `/srv/ai-server/trading` (ayni host dizininin bind mount'u)
- Servis yonetimi: TrueNAS Custom App `trading`; aktif Compose TrueNAS Apps tarafinda yonetilir. Devir tanimi: `.migration/20260910-cutover/compose.active.json`. `deploy/truenas/compose.yaml` eski kaynak mount yolunu iceren referanstir; dogrudan up calistirilmaz.
- Eski `.142` trading servisleri durduruldu, restart=no; yalniz geri donus kopyasidir.
- `192.168.8.61`: AI/Nomic/project-memory; trading deploy hedefi degildir.
- Guncel devir belgesi: `docs/ops/CURRENT_PROJECT_HANDOFF.md` (2026-09-07).

Bunun disindaki tum kopyalar `local`, `archive`, `staging`, `reference` veya `backup` kabul edilir.

## 2. Tek Deploy Yolu

Canli degisiklik su zincirle yapilir:

1. local edit
2. remote backup
3. `scp` ile `/tmp` altina kopya
4. canli path'e tasima
5. compile / syntax verify
6. ilgili script / service / timer calistirma
7. canli runtime veya exchange kaniti alma

Bu adimlardan biri eksikse deploy tamam sayilmaz.

## 3. Tek Source of Truth

Ayni bilgi icin tek guvenilir kaynak belirlenir:

- acik pozisyon gercegi: exchange + `positions_state.json`
- protection gercegi: `profit_lock_mirror.json` + `lifecycle_reconcile.json`
- kapali islemler gercegi: canonical DB read model
- config gercegi: canli `execution_layer_v4/config/settings.json`

UI gostergedir, truth source degildir.

## 4. Canli Kanit Yoksa Fix Yok

Bir duzeltme ancak su uc kosul varsa tamam sayilir:

- canli dosya degisti
- ilgili script / service basariyla calisti
- beklenen runtime veya exchange sonucu goruldu

Sadece local patch, sadece compile veya sadece UI goruntusu yeterli degildir.

## 4A. Once Hafiza Sorgusu

Yeni yapi, duzeltme, karar veya mimari oneriden once proje hafizasina su soru sorulur:

- `bu konuda daha once ne yapildi?`

Karar ancak hafiza/changelog cevabi okunduktan sonra uretilir.
Bu kural local dosya, canli changelog veya Nomic project-memory sorgusu ile kanitlanir.

## 5. Backup Zorunlulugu

Canli dosyaya dokunmadan once timestamp'li backup alinur.

Ozellikle:

- `execution_layer_v4/config/settings.json`
- `execution_layer_v4/submit_entry_once.py`
- `execution_layer_v4/profit_lock_mirror_once.py`
- `execution_layer_v4/protect_position_once.py`
- `execution_layer_v4/run_decision_once.py`

Backup path'i changelog'a yazilir.

## 6. Config Drift Yasagi

Local config ve live config farkli ise:

- once live config okunur
- fark not edilir
- gerekli ise local degil live config baz alinir

`local=true / live=false` surprizi kabul edilmez.

## 7. UI Ikinci, Runtime Birinci

Oncelik sirasi:

1. exchange ack
2. runtime json
3. service log
4. UI

UI tek basina dogrulama sayilmaz.

## 8. Zincir Kaniti

Ozellikle V4 hot path icin her asama ayri ayri kanitlanir:

1. signal uretildi mi
2. candidate oldu mu
3. submit oldu mu
4. fill oldu mu
5. stop / TP yerlesti mi
6. `PROTECTED_OPEN` oldu mu
7. profit lock stop update atti mi
8. closed sync islendi mi

Hata "sistem bozuk" diye degil, hangi adimda kirildigi ile adlandirilir.

## 9. Sessiz Fallback Yasagi

Fallback varsa sistem `ok` degil `degraded` sayilir.

Ornek:

- stale read
- fallback source
- old snapshot
- `no_v4_trace`
- inferred reason

## 10. Trading Guvenlik Kurali

Sunlar kanitsiz sekilde canlida acik birakilamaz:

- stopsuz pozisyon
- TP'siz pozisyon
- `apply_stop_update=false`
- leverage drift
- margin type drift
- cooldown kirigi

Boyle bir durum varsa once guvenlik onarilir, sonra analiz yapilir.

## 11. Tek Changelog

Tek changelog dosyasi:

- TrueNAS host: `/mnt/SlotEng/Project/trading/CHANGELOG_AFTER_FULL_BACKUP.md`
- Container icinde ayni dosya: `/srv/ai-server/trading/CHANGELOG_AFTER_FULL_BACKUP.md`

Yeni ayri changelog dosyalari acilmaz.

Her kritik degisiklikte sunlar yazilir:

- semptom
- kok neden
- degisen dosya
- backup path
- canli kanit
- rollback notu

## 12. Once Hafiza, Sonra Karar

Yeni operasyon karari vermeden once:

- changelog
- ilgili handoff
- onceki benzer fix

kontrol edilir.

## 13. Kritik Is Kapanis Formati

Her kritik is sonunda su format kullanilir:

- canli host
- degisen dosya
- backup
- calistirilan komut
- canli kanit
- kalan risk

## 14. Rollback Hazirligi

Her degisikligin geri alma plani hazir olur:

- geri alinacak dosya
- backup adi
- rollback komutu

Rollback'siz canli patch yapilmaz.

## 15. Ana Hedef Sapmama Kurali

Bu projenin ana hedefi:

- Onayli mimarinin urettigi kaliteli sinyalleri
- V4 uzerinden
- minimum gecikmeyle
- bozmadan
- Binance execute etmek

Mevcut operator karari demo execute testine izin verir; shadow-first zorunlu
degildir. Bu izin research-only modullerin `runtime_authority=NONE` sinirini
kendiliginden kaldirmaz. Gercek para islemine gecis onayi yoktur.

Bu hedefe hizmet etmeyen ek katmanlar ikincil kabul edilir.

## Ozet

Local duzeltme yeterli degildir.
Canlida kanitlanmayan hicbir sey duzelmis sayilmaz.

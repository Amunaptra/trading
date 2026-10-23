# Yeni motor Demo operatör limitleri — 2026-10-04

Onay: kullanıcı aynı anda max10 pozisyon, max100USDT işlem boyutu,
risk durumuna göre5–20x kaldıraç; stop işleme göre strateji tarafından seçilecek.
100USDT önceki açık notional sorusuna yanıttır: toplam pozisyon değeri,
teminat değil.100 bir TAVANDIR; her pozisyonun100 olması şart değildir.
Mevcut ISOLATED ve Demo-only sınırı korunur; mainnet izni yoktur.

Kalıcı kart: research_lab/config/cpc_successor_operator_limits_v2.json.
Pure kontrol: execution_layer_v4/src/successor_operator_limits_v2.py.
STATE: OPERATOR_LIMITS_RECORDED_NOT_DISPATCHED. V4 global settings ve çalışan
servisler değiştirilmedi; yeni kart henüz canlı allocation/submit tüketicisi
tarafından okunmaz. Bunu uygulanmış10-slot portföy kontrolü diye göstermeyin.

## Stop fiyatı ve parasal risk ayrımı

Strateji mevcut signal_plan_v2 içinde original stop/target üretir, ancak
risk_allocation=UNBOUND. Ayrı sabit USDT bütçesi üretmiyor. Kullanıcının
işleme göre risk tercihi: seçilen miktar × original entry-stop mesafesi;
eski1.5USDT target_risk bu motora sessizce uygulanmaz. Formal maximum loss
guarantee değil, stop seviyesinde teorik fiyat kaybı; actual fee/funding/slippage
ayrıca eklenir, stop fill garanti değildir.

geometric_loss = selected_notional × abs(entry-stop)/entry.
100USDT/%1 stop ->1USDT; %2 ->2USDT; %4 ->4USDT (masrafsız).
50USDT/%2 stop ->1USDT. Kaldıraç NOTIONAL100 tavanını katlamaz.
100USDT pozisyonda5x yaklaşık20USDT,20x yaklaşık5USDT initial margin
(ücret ve exchange margin ayarlamaları hariç). Nominal sabitken geometric
loss kaldıraçtan bağımsızdır; liquidation güvenliği bağımsız doğrulanmalıdır.

## Kalan yürütme işleri

- max10 kontrolü yalnız fulfilled positions değil pending reservations/unknown
  order outcomes ile toplam Demo account occupancy üzerinden atomic yapılacak.
- Per-symbol actual Demo bracket/available margin ve stop/liquidation geometrisi
  ile5–20x seçimi bağlanacak; range approval bir otomatik selector değildir.
- Qty/tick/min-notional ve IOC adverse bound sonrası actual notional <=100
  tekrar doğrulanacak; signal stop/TP bütçeye uydurmak için oynatılmayacak.
- Caller-owned reservation max_loss strateji geometrisi + seçilen konservatif
  qty üzerinden üretilecek; durable dispatch/fill/protection/closed test henüz yok.

7yeni limits testi+7binding+4fill-intent=18Windows/Linux doğrulaması. Long/Short,
100 notional cap,5/20x uçları,9/10 doluluk, variable stop risk, değişmeyen
geometry, inert authority, bool/invalid/out-of-range ve eski1.5 rejection.
Tests transactional occupancy, real leverage selection veya actual Demo fill
testi değildir. Live proof successor_operator_limits_v2_live_20261004.json.
Windows18 ve Linux18PASS;23:39:29local canlı proof:9owners/31sealed unchanged,
source HEALTHY_SOURCE,ordersfalse/NONE. Backup:
/mnt/SlotEng/Project/trading/backups/successor_operator_limits_v2_20261004T203818Z/.

Deploy only new inactive files+handoff/changelog; no restart/exchange write.
Backup docs-before.tar + target/owner/seal hashes. Rollback: mevcut dispatch
bu kartı okumadığı için runtime etkisi yoktur; gerekirse card/modül yeni
timestamp archive'a taşınıp yalnız bu fazın dokümanları backup'tan hash
preflight ile geri alınır; V4 settings'e hiçbir restore uygulanmaz.

Binance referansı: https://www.binance.com/en/academy/articles/what-is-the-risk-reward-ratio-and-how-to-use-it
Stop geometrisi ile pozisyon boyutunu ayırmak için kontrol edildi; eşik önerisi
veya strateji kârlılık kanıtı olarak kullanılmadı.

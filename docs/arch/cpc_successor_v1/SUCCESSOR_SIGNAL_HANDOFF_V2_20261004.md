# V2 tam plan yayını ve V4 fill sahiplik adaptörü

Tarih: 2026-10-04. Yetkili host .197:/mnt/SlotEng/Project/trading.

Bu aşama yeni bir Shadow/strateji servisi değil, mevcut Coverage32 beslemesinin
eksik tam-plan yayın bağlantısıdır. Demo dispatch henüz aktif değildir.
Collector, V4 manager/sync/koruma, risk/config ve diğer projeler değiştirilmez.

## Veri ve yetki haritası

```text
Mevcut Public kapalı5m + 1h/4h bağlam + güncel kitap/komisyon
  -> FULL ENTRY_MARKET_WINDOW_OBSERVED join
  -> prepare_signal_plan (original SL/TP, close+15s, stable candidate)
  -> signal_outbox_v2 (existing audit pool, atomic fsync replace, bounded64)
  -> research_lab/runtime/entry_v2_coverage/signal_plans.json (≤256KiB)
  -> [SONRA: yetkili V4 dispatcher + kalıcı risk rezervasyonu/clientID lookup]
  -> [SONRA: Demo IOC submit + gerçek order/position reconciliation]
  -> build_verified_fill_intent (pure; this phase installed but NOT wired)
  -> [SONRA: order_intents.jsonl -> existing V4 protection/lifecycle/profit-lock/closed DB]
```

Köşeli SONRA adımları bu aşamada uygulanmış veya test edilmiş canlı emir
zinciri olarak gösterilemez. Yeni engine cpc_successor_entry_v2/5m; eski
CPC/1h planner veya retired source registry yeniden kullanılmaz.

## Hot-path sözleşmesi

Tam join, consume_market içinde lossy UI/audit projection ÖNCESİ hazırlanır.
UI/status/historical JSONL giriş yetkisi değildir. Outbox en çok64 symbol/side
slot taşır; JSON dosyası256KiB ile sınırlıdır. Tüm plan ve snapshot hash'leri,
membership ve entry policy mühürleri doğrulanır. Reader dosya güncellenmese de
expired kayıtları döndürmez. Publish/restart tarihi original15s süresini uzatmaz.
Aynı close/identity tekrarı ikinci plan yaratmaz; çelişen aynı slot reddedilir.
Audit thread gecikirse publish sırasında süre tekrar kontrol edilir. Atomic
replace öncesi crash eski geçerli dosyayı korur. Diskte expired plan bulunması
giriş izni değildir. Bu bounded snapshot durable execute claim yerine geçmez.

Publication hatası market-network backoff veya read-only feed çökmesine
dönüşmez: signal_publication PUBLICATION_FAILED ve health reason görünür;
sonraki başarılı fresh yayınla toparlanır. Onarım bozuk kayıtları yok sayıp emir
açmaz. Yeni Binance isteği, yeni process/thread/daemon veya App mount yoktur.

## V4 sahiplik sözleşmesi

successor_v4_intent_v2 yalnız birebir csv2 clientID, symbol/side, LIMIT IOC,
terminal FILLED/EXPIRED/CANCELED ve pozitif executedQty kabul eder. OrderID,
requested/filled miktar, IOC limit, signed position miktarı ve entryPrice
birebir doğrulanır. ACK/NEW/zero fill/mismatched or oversized position reddedilir.
Bu pure adapter exchange verisini kendisi çekmez; authenticated caller ve
önceden flat-symbol doğrulaması son dispatch aşamasında gereklidir.

Gerçek fill entry ile original_entry ayrı saklanır. Stop ve hedef signal
planından aynen kopyalanır; hedef Demo fill'den yeniden2R yapılmaz. Tek tam TP:
partial_tp1_pct=1, tp2=null, partial_tp2_pct=0. Kimlik/engine/timeframe generic
V4 protection ve lifecycle fonksiyonlarınca fixture testinde korunur.
Bu adapter order_intents dosyasına yazmaz; böylece unexecuted draft açık
pozisyonun yanlış sahipliği olarak kaydedilmez.

## Doğrulama / kalan iş

47 test Windows ve Linux üzerinde geçti:12 outbox/hook,4 verified-fill/V4 consumers,7 draft binding,
15 existing coverage worker,9 existing market join. Test fixtures sermaye
onayı değildir. İlk test turundaki2 fixture symbol relabel hatası düzeltildi.
Long/Short, full/partial IOC, hash/tamper, ACK vs fill, restart/deduplication,
expired-before-write, atomic failure, publication recovery, tek TP quantity ve
V4 identity roundtrip ağ/gerçek emir olmadan kontrol edilir.

Deploy: tools/deploy_successor_signal_handoff_v2_20261004.py; exact hash
preflight, files-before.tar, protected container starts/restarts/OOM ve25
sealed file baselines. ONLY existing entry-v2-feed restart, App config unchanged.
Rollback aynı backup ile rollback komutu; worker restore ve aynı feed restart.
Yeni inert dosyalar silinmez, audit için kalır. Tam fazın canlı kanıtı
research_lab/reports/successor_signal_handoff_v2_live_20261004.json içindedir.

Gerçek deploy backup:
/mnt/SlotEng/Project/trading/backups/successor_signal_handoff_v2_20261004T111414Z/.
ONLY feed restart14:15:46local; initial source acceptance iki kontrolde
history warming/DNS gaierror nedeniyle geçmedi. DNS sonraki kontrolde döndü;
başarı, Docker healthy etiketinden çıkarılmadı. Verify raporundaki
source_acceptance_complete gerçek son kontrolü gösterir.
Final14:25:18local doğrulama geçti:32/32 HEALTHY_SOURCE, reasons boş,
pending repairs boş;8 korunan owner ve25 mühür değişmedi. Emulator/PnL değil,
yalnız deployment/source/handoff kabulüdür. Emir yetkisi hâlâ NONE.

İlk NATURAL yayın: BRUSDT short, close14:19:59.999local,
prepared14:20:05.743, publish14:20:05.747 (5748ms). Fixed entry reference
0.47479146057401794, stop0.48185,target0.45905. Candidate51c8510813b2de2e...
plan hash40da15ec02acc7cb...; dosya1768byte.14:20:14.999 original expiry
sonrası reader0 current plan döndürdü. Bu gerçekleşmiş emir/fill değildir;
gözlemin daha sonra stop/TP'ye varması bu fazın doğrulama kapsamı değildir.
Ham kanıt successor_signal_outbox_first_publish_v2_20261004.json.
Nomic incremental index14:19:43local SUCCESS; sorgu handoff + bu belgeyi buldu.

Kalan: açık yeni-engine Demo allocation/policy binding, durable idempotent
dispatcher, shared V4 write lock, unknown outcome recovery, immediate verified
SL/TP ve actual Demo fill→protection→closure kaydı. Mevcut V4 policy kullanım
tercihi kullanıcıya açıkça soruldu ve kullanıcı FARKLI risk değerleri istedi.
Yeni stop-risk/notional/leverage/slot tutarları bekleniyor; mevcut1.5USDT/10x
bu motor için onay sayılmıyor. Test100USDT/emir varsayılanı yapılmadı.
Emir yetkisi NONE/false. Kârlılık veya ekonomik doğrulama iddiası yoktur.

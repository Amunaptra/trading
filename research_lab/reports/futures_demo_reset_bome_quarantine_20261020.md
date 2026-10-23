# 20 Ekim 2026 — Futures Demo sıfırlandı; BOME karantinada, diğer girişler açık

## Sonuç ve kapsam

Kullanıcı iki ayrı onay verdi: yalnız Futures Demo hesabını sıfırlama; ardından
BOME'yi işlem dışında tutup diğer coinlerin Demo girişlerini sürdürme.
Gerçek hesaba ve Spot'a dokunulmadı. Tarayıcıda `demo.binance.com` Futures
cüzdanı / USDⓈ-M / Reset Account kullanıldı; yeni piyasa emri gönderilmedi.

Sıfırlama sonrası kimlik doğrulamalı API gözlemi:

- Açık pozisyon0, normal emir0, koşullu açık emir0.
- USDT Demo cüzdanı5000.00000000. Bu toplam çoklu-varlık USD bakiyesi değildir.
- Eski BOME SL1000000246666931 tam sorguda TRIGGERING/actualOrderId boş kalıyor.
  Bu borsa kaydının kesin terminal olduğu iddia edilmedi.
- BOME karantinası mevcut rezervasyon defterinde kalıcı. Hem yeni rezervasyon
  hem önceden hazırlanmış adayın claim_submit aşaması BOME'yi engeller.
- Diğer semboller ve 10 pozisyonluk kapasite değişmedi. Canlı tüketici
  ACTIVE_DEMO/orders_enabled=true; açık/aktif rezervasyon yok.

Kullanıcı saat diliminde20Ekim; aşağıdaki dosya ve kanıt zamanları UTC19Ekimdir.

## Yedek ve işlem sınıflandırması

Sıfırlama öncesi yedek:
`backups/futures_demo_reset_20261019T210506Z`.
Reservation/attempt SQLite kanıt kopyaları, settings/activation, tüketici durumu,
canonical kapalı işlem read modeli, tam önce/sonra API cevapları korunuyor.
SQLite kopyaları EVIDENCE_ONLY; üretim DB'sini geri yüklemek için kullanılmaz.

`before.json` SHA256
`c589f01cfcb323ca3df42bc2936ada8ae436e3afe6e539cfe3354a0286d1a1f3`.
`after.json` SHA256
`926239fed5ee5822cf6ac91c16ae27a94c7f6785e2d09743e43d789b417036de`.
Tarayıcı kanıtı:
`data_lake/research/futures_demo_reset_20261020_v1/futures_demo_reset_positions.png`.

BOME sahibi95cc0e33…/entry227296804/162919long değiştirilmeden korundu.
İki ayrı taze, kimlik doğrulamalı tüm-hesap flat okuması ve BOME exact V2
positionRisk=0 doğrulandı. Asıl kaynak planı, giriş, stop geçmişi, emergency
claim ve execution_incident tutuldu. FILLED aktif rezervasyonu yalnız bu
operatör sıfırlaması için ACCOUNT_RESET_UNRESOLVED durumuna alındı:

- outcome=UNKNOWN_ACCOUNT_RESET, net_pnl_usdt=null.
- exit_fill_verified=false, strategy_evaluation_eligible=false.
- symbol_quarantine_active=true; unresolved_protection_algo_ids=[1000000246666931].

Sahte kapanış/dolum/PnL oluşturulmadı. Canonical read modelde bu aday CLOSED
olarak yer almıyor. Önceki851/958 gibi tüm dönem toplamları yeni strateji
örneklemi diye sunulmaz: mühürlü delta82CLOSED,2ACCOUNT_RESET_UNRESOLVED,
8EXPIRED_UNSENT,1TERMINAL_ZERO_FILL; yeni kapanış0. Canonical958/958 parityOK.

## Kod, test ve canlı kurulum

Tek finansal kaynak değişikliği:
`execution_layer_v4/src/successor_reservations_v2.py`.
Yeni tablo/config/daemon yok. ACCOUNT_RESET_UNRESOLVED tombstone'undaki açık
operatör karantinası bounded/state-indexed sorguyla okunur. Geçmiş JSONL karar
girdisi yapılmadı; sağlıklı eski reset kayıtları otomatik sembol yasağı değildir.

Testler: gerçek manager imajında **183PASS/0skip/0failure/0error**, ağ ve üretim
yazmaları engelli. Kapsam: BOME-equivalent yeniden rezervasyon/claim engeli,
restart kalıcılığı, diğer sembolde rezervasyon+claim, 10 pozisyon kapasitesi,
resetin sahte CLOSED/PnL olmaması, idempotence, başka owner/pozisyon/emir/
stale/aynı zaman damgası/yanlış eski emir kimliği retleri ve mevcut170regresyon.

Yedek/kurulum:
`backups/reset_quarantine_20261019T211513Z`.

- deployment.json SHA256
  `ba36ed46ef7173ffdbd77746e1e4ea8c5325262e1405d4dd3abd660bf45e8043`.
- live_proof.json SHA256
  `ab2df02b861d8f408eafd7da65ac8342f5e5c50eb8310603a20d14fc374256df`.
- reset_reconciliation.json SHA256
  `979c6c97f851de592ed379cd018cd201251d2ac3a20c43963f4cce0d717272e1`.
- Kurulu ledger SHA256
  `1e0e629691a5351140d485d43588ddd1ef781567de6d0a10cbbbcb110c9a2277`.
- Yalnız canonical consumer child yenilendi: PID1475339 /
  epoch1792444525740. Manager/App/Collector restart edilmedi.
- Settings/activation/evaluation hash'leri aynen kaldı. Emir boyutu/kaldıraç/
  SL-TP eşiği değişmedi. Önceki iki legacy-writer hold düzeltmesi korunuyor.

İlk uzlaştırma denemesi GET ReadTimeout nedeniyle DB değişmeden durdu.
Yalnız salt okunur kanıt toplama yeniden çalıştırıldı; ikinci denemede iki
taze flat gözlemi sonrası atomik CAS commit yapıldı. Reset butonu tekrar
tıklanmadı ve kapanış emri tekrar gönderilmedi.

Canlı doğrulama: kurulu kaynak hash'i, yeni exact süreç, fresh ACTIVE_DEMO,
BOME quarantine=true / ETH quarantine=false, unknown reset sınıflandırması ve
canonical parity kontrol edildi. `/api/cpc/coverage/overview` HTTP200,
demo_execution.available=true/state=ACTIVE_DEMO/orders_enabled=true,
demo diagnostics=[]; WebSocket16/16connected.

Kaynak telemetrisinde ayrıca DEGRADED/context_warming_or_unavailable ve403
değerlendirilemeyen sembol uyarısı gözlendi. Bu kaynak-veri uyarısı bu işte
değiştirilmedi; emir tüketicisinin tekrar açılmış olması bütün kaynak evreninin
sağlıklı/eksiksiz veya ekonomik olarak başarılı olduğu iddiası değildir.
Bu yeni süreçte henüz doğal emir/dolum kanıtı yok.

## İzleme devamı, geri dönüş ve kalan risk

Orijinal mühür18–25EkimUTC / rapor26EkimUTC korunuyor; finansal yürütme onarımı
ve insan Demo reseti ayrı, pinli amendment olarak kaydedildi. Teknik testler
kârlılık kanıtı değildir. Genel stop/ekonomik avantaj hedefi tamam sayılmadı.

NEXT host capture:
`/tmp/successor_post_clock_epoch_20261017/heartbeat_reset_20261019T2118_v1.json`,
SHA256 `4aa1167f8373352b6a49eb77e76bec5a3dbc4b52c2e8f60b7ae3aa9d25c5c63d`.
Cold reader host `/tmp/capture_successor_delta_after_evidence_20261019.py`
artık şu dört onayı birlikte gerektirir:
`--approved-capacity-repair --approved-execution-repair --approved-management-hold --approved-bome-reset`.
Yalnız sonraki YENİ kapanışlar okunur; kazananlar, iki bilinmeyen reset ve
ilerideki açık/teknik kayıtlar korunur. Eski stopun TRIGGERING kaydı netleşmeden
BOME karantinası sessizce kaldırılmaz.

Rollback: aynı V4 lock altında yalnız yedek kaynak preimage'i geri yüklemek ve
aynı consumer child'ı yenilemek teknik olarak mümkündür. Ancak yeni ledger
karantinasını anlamayan eski koda, girişler açıkken dönülmez. Önce girişlerin
kapalı olduğu doğrulanmalı; reset/quarantine owner kaydı ve sonraki işlem DB'si
asla geri sarılmaz. Otomatik rollback/DB restore yapılmadı.

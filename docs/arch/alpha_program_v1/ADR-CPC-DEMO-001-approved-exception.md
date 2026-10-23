# ADR-CPC-DEMO-001 — CPC demo mühendislik istisnası

Tarih: 2026-09-08. Durum: KABUL — operatörün açık istisna sorusuna
verdiği `uygulayalım` yanıtı. Referans: STRATEGY_IMPLEMENTATION_DECISION_20260908.md.

Yalnız coordinated_participation_continuation_v1 için demo mühendislik
implementasyonu ve risk/adapter kabulü sonrası Binance Futures Demo gözlemi
izinlidir. Bu, Research PASS veya gerçek para izni değildir.

İstisna üç hükmü yalnız bu kapsamda değiştirir: CPC ValidationResultV1'in
demo binding yasağı; ExpertMechanismRegistryV1 CPC reusable_as_new_expert=false
sınırı; ADR-057'nin demo öncesi Research PASS koşulu. Eski sonuç, hash,
FALSIFIED_VALIDATION etiketi ve diğer expert yasakları değişmez.

Collector/Shared Feature/Context/Expert/Cost/Portfolio/Intent/V4 sahiplikleri
korunur. Eski pilot motoru yeniden açılmaz; CPC eski strategy_id ile gizlenmez.
Rejim sadece telemetry; stop 1.25 ATR, hedef 2R, 24h horizon/cooldown ve
frozen momentum/taker/participation/OI/funding eşikleri değişmez.

Momentum frozen kaynak uygulamasındaki üç rank'in ortalamasıdır:
multi_horizon_momentum_rank, relative_btc_12_rank, relative_universe_12_rank.
Yalnız ilk terimi kullanmak CPC'yi değiştirir. Kapsam >=50 membership symbol
ve rank başına >=50 tanımlı gözlemdir; >=50 sinyal şartı değildir.

Karar zamanı kapanmış bar event-time; değerlendirme as-of ayrı receipt
cutoff'udur. Geç ulaşan veri geçmişte biliniyormuş gibi kullanılamaz. Online
snapshot rank evreni ve cutoff'u dondurur; yeni veri eski intent'i değiştirmez.

İlk implementasyon saf karar çekirdeğidir; dışarıdan doğrulanmış rank snapshot
tüketir. Ham veri materializer'ı, kalıcı state, risk kartı, V4 adapter'ı veya
emir servisi yerine geçmez. Bunlar tamamlanmadan exchange write açılmaz.

Risk/evren/TTL/maliyet üst sınırı mevcut live config'ten incelenir; CPC'ye
uygun olduğu varsayılmaz. Eksik değerler uydurulmaz ve operatöre sunulur.

Geri dönüş: yeni giriş kapatılır; açık exposure'ın koruma/reconcile sahibinin
V4 olarak çalışması sürer. Yalnız CPC release dosyaları geri alınır.
Diğer projelere veya NAS depolama yapılandırmasına dokunulmaz.

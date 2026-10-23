# ADR-001: LLM-discretionary yanlışlanması sonrası trading stack mimarisi

**Status:** REVISED & CONVERGED → **Option A+/E** (Claude↔Codex iki tur, 2026-07-24). Aşağıdaki orijinal Option C→D önerisi **geçersiz kılındı**; converge olan karar için bkz. "## REVİZYON 2026-07-24".
**Date:** 2026-07-24
**Deciders:** operatör + asistan (Claude) + Codex (bağımsız ikinci değerlendirme)

## REVİZYON 2026-07-24 (Codex 2. tur sonrası — CONVERGED)

İki bağımsız tur sonunda **Option A+/E** üzerinde mutabık kalındı. Codex'in adversaryal incelemesi (`ADR-001-codex-response.md`) orijinal "yapısal-edge = yeni çekirdek (C→D)" sıçramamı haklı olarak **reddetti**. Kabul ediyorum. Converge olan karar:

- **ÇEKİRDEK = kanıt/falsifikasyon platformu** (bir strateji değil). Codex V2'nin mühendislik omurgası: immutable contracts, point-in-time snapshot, event-time replay, sealed evaluator, purged walk-forward, promotion state machine, monolit strangler, no-moving-START, no bypass_gate.
- **Stratejiler = rakip hipotezler**, aynı paper kanıt-sözleşmesinden geçer: funding/basis carry, maker/spread, grid (tam tail/envanter muhasebeli), LLM'siz deterministik directional/event-driven. **Hiçbiri kanıt gelmeden çekirdek ilan edilmez.**
- **Her strateji sınıfı için PEŞİN kapı (Codex'in kör-nokta bulgusu):** "Bu edge mevcut veri + demo ortamında gerçekten falsifiye edilebilir mi?" — özellikle mikroyapı (maker/funding) edge'leri paper'da yönlü swing'den DAHA ZOR kanıtlanır (queue/adverse-selection/legging demo'da gözlenmez). Cevap hayırsa: daha çok örnek değil, ölçüm düzeneği değişmeli.
- LLM yön seçiminden tamamen çıkar; **LLM Lab soyu (deterministik watch/reversal dahil) emekli**; grid promotion almaz; edge kanıtlanana kadar paper/demo + sıfır sermaye; D (V4 execution) yalnız bir hipotez promotion'ı geçerse.

**Benim orijinal ADR'ımdaki hatalar (Codex haklı, kabul):** (1) kanıtsız yapısal-edge'i "çekirdek" ilan ettim — LLM'de eleştirdiğim günahın aynısı; (2) "hiçbir yerde edge yok" fazla kesin (eski 204 shadow snapshot pozitif lead, cavatlı); (3) source-ownership ayrımını kaçırdım (kayıp deterministik watch/reversal'da yoğun, saf-model gross POZİTİF +8.23); (4) Z1 input-context clipping'i (prompt 8191 tavanına dayanmış) savunmam düştü; (5) yapısal-edge execution-yeteneği açığını (V4 futures-only, spot/iki-bacak yok) hafife aldım; (6) "yapısal = daha ölçülebilir" varsayımım TERS.

Codex'in benimsediği katkım: reconcile turunda portföyü Codex'in yalnız-yönlü Faz-3'ünden genişletip yapısal edge'leri + grid'i rakip hipotez olarak ekletmek — A+/E'de entegre.

## Context

**Amaç (operatör, Faz 0):** Ciddi kâr girişimi — AMA edge kanıtlanana kadar yalnız paper/demo, sermaye yok. LLM yön seçiminden **tamamen çıkar**. Sabit altyapı: ws_collector (demo) + data_lake + V4 execution. Atılabilir: LLM signal trader labı, grid.

**Kanıt (Faz 1 — stack'te HİÇBİR yerde kanıtlanmış edge YOK):**
- **LLM yönlü seçim:** 452 işlem (source_label=LLM), net −73.45 USDT, beklenti −0.1625/işlem, **gross ücret öncesi bile −38.24**, güçlenerek kötüleşiyor (W30 −0.72, win %14). Gemma 16k fix sonrası 5/5 kayıp → bağlam düzeldi, edge yok. **Kanıtlı −EV.**
- **Deterministik shadow sinyaller:** 38 kapanış, expectancy +0.189% ≈ 1 standart hata → **gürültü, kanıt değil.**
- **Grid v2:** 6/200 shadow → kanıtsız.

**Kök tanı (strategy-critique):** LLM de, deterministik sinyal de aynı sınıf — **yönlü tahmin.** Verimli piyasaya karşı, öngörü içeriği yok, karşı tarafta "kaybetmeye razı" kimse yok; karşı taraf = verimli piyasa + ücret toplayan borsa. Ücret brütün %92'si. **Sorun tuning değil, sınıf seçimi:** yönlü-tahmin ailesinin yapısal edge'i yok.

## Decision (önerilen)

Stack'i **"sinyal üretici → execution"** modelinden **"edge-hipotez laboratuvarı → proof-gate → execution"** modeline çevir. Sistemin birinci sınıf işi: **karşı tarafı tanımlı, yapısal edge hipotezlerini** ucuza üretip paper/shadow'da peşin kill-kriteriyle test etmek; yalnız hak edeni terfi ettirmek. Yönlü-tahmin (LLM ve saf kural) profit-motoru olarak **emekli**.

## Options Considered

### Option A: Araştırma/ölçüm laboratuvarı (geri çekilme)
| Dimension | Assessment |
|---|---|
| Complexity | Düşük |
| Edge hipotezi | Gerekmez (kâr amacı yok) |
| Faz-0 uyumu | ❌ "ciddi kâr"la çelişir |

**Pros:** Dürüst, sıfır risk, mevcut zengin veriyi değerlendirir. **Cons:** Kâr hedefini terk eder. → **Reddedilir (birincil olarak); ama hiçbir yapısal edge paper'da kanıtlanmazsa DÜRÜST TABAN budur.**

### Option B: Deterministik yönlü çekirdek (LLM → kural)
| Dimension | Assessment |
|---|---|
| Complexity | Orta |
| Edge hipotezi | Zayıf — deterministik shadow da edge göstermedi (n=38 gürültü) |
| Faz-0 uyumu | Kısmi |

**Pros:** LLM'i çıkarır, deterministik/tekrarlanır. **Cons:** Aynı yönlü-tahmin sınıfı; karşı taraf yok. LLM hatasını deterministik kılıkta tekrarlama riski yüksek. → **Zayıf.**

### Option C: Yapısal edge hasadı (mikroyapı öncelikli)
| Dimension | Assessment |
|---|---|
| Complexity | Orta-Yüksek |
| Edge hipotezi | **Güçlü — karşı taraf tanımlı** |
| Faz-0 uyumu | ✅ ciddi kâr + gerçek edge hipotezi |

Karşı tarafında rasyonel olarak "spread/funding ödemeye razı" biri olan edge'ler:
- **Funding hasadı** (delta-nötr: spot long / perp short, funding pozitifken) — karşı taraf: funding ödeyen kaldıraçlı long'lar.
- **Maker-rebate / spread yakalama** (grid bunun özel hali) — karşı taraf: acele için spread ödeyen taker'lar.
- **Basis/carry** (perp-spot / takvim) — karşı taraf: kaldıraç talebi.

**Pros:** Yapısal (biri rasyonel olarak öder), ücret-farkında (maker-first) doğası gereği, collector+V4 kullanır, grid v2 zaten bu ailenin peşinatı. **Cons:** delta-nötr/basis için funding-basis veri + iki-bacaklı execution gerekir (V4 tek-yön tek-pozisyon → genişletme/ayrı yönetici, grid gibi).

### Option D: Hibrit — yapısal çekirdek + araştırma "risk-overlay"
| Dimension | Assessment |
|---|---|
| Complexity | Yüksek |
| Edge hipotezi | Güçlü (C) + araştırma katmanı DOĞRU yerde |
| Faz-0 uyumu | ✅ en eksiksiz |

Option C'nin yapısal hasadı = profit motoru. Mevcut araştırma sinyalleri (regime/breadth/Chronos) **alpha üretici değil, RİSK KAPISI** olarak (ne zaman hasadı KAPAT — breakout/rejim-kırılımına likidite sağlama) — yani başarısız oldukları yerde (yönlü alpha) değil, değer katabilecekleri yerde (rejim risk-off). LLM (kalırsa) yalnız özet/açıklama, asla karar.

**Pros:** Yapısal edge'e kâr kaynağı + araştırma katmanına dürüst rol. **Cons:** En çok parça; risk-overlay'in gerçekten kayıp azalttığı da kanıtlanmalı (yoksa gereksiz karmaşa).

## Trade-off Analysis

Faz-0 "ciddi kâr + edge zorunlu + kanıtsız canlı yok" ile: A kâr hedefini terk eder, B yanlışlanmış sınıfı tekrarlar. **Yalnız C/D karşı-tarafı-tanımlı gerçek edge hipotezi sunar.** D, C'ye araştırma katmanını doğru rolde ekler ama önce risk-overlay'in faydası kanıtlanmalı — o yüzden **C çekirdek, D'ye kademeli** (önce saf yapısal hasadı kanıtla, risk-overlay'i ancak ölçülen fayda gösterirse ekle).

## Consequences

- **Kolaylaşan:** dürüst edge hipotezleri (karşı taraf belli), ücret-farkında (maker-first) doğası gereği, grid v2 + collector + V4 yeniden kullanılır, her şey paper/shadow proof-gate'li.
- **Zorlaşan:** funding/basis veri hattı + iki-bacaklı (delta-nötr) execution (V4 tek-yön → grid gibi ayrı yönetici).
- **Yeniden gözden geçirilecek:** hiçbir yapısal edge paper'da kanıtlanmazsa → dürüstçe Option A (araştırma labı). Bu, kabul edilen tabandır, başarısızlık değil.

## Action Items (kademeli, hepsi paper/demo)

1. [ ] LLM yönlü trading'i emekliye ayır (paper-freeze, veri saklanır) — grid v1 gibi.
2. [ ] Grid v2 proof'unu bitir (zaten akışta) = yapısal-edge örneği #1; kill-kriteri peşin.
3. [ ] Funding-hasadı shadow'unu spec'le (örnek #2): delta-nötr, maker-first, funding verisi collector'dan; edge hipotezi + karşı taraf + peşin kill-kriteri.
4. [ ] Araştırma katmanını risk-overlay rolüne al (rejim-kırılım = hasat-kapat kapısı); faydasını ölç.
5. [ ] Her örnek: falsifiable edge hipotezi + karşı taraf + peşin kill-kriteri + paper proof-gate → ancak geçerse küçük canlı.
6. [ ] **Codex mutabakatı:** bu ADR'ı Codex'e ver (tercihen benim sonuçlarımı görmeden, aynı Faz-0 kısıtlarıyla); bağımsız ADR/karşı-görüş üretsin; ayrışan noktalar reconcile edilsin.

## Kill-criteria (bu mimarinin kendisi için)
Eğer 2 yapısal edge örneği (grid + funding-hasadı) paper/shadow'da **hak ettiği örneklemde net-of-fee pozitif** çıkmazsa → yapısal-edge tezi de bu stack'te yanlışlanmış demektir; Option A (araştırma labı) tabanına in, ciddi-kâr hedefini gözden geçir.

— İmza: Claude (Fable 5) — operatör onayı ile, 2026-07-24

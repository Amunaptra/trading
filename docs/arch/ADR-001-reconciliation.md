# ADR-001 ↔ Codex "LLM Research Stack V2" — Mutabakat / Reconciliation

**Date:** 2026-07-24
**Girdi:** ADR-001 (Claude) + Codex "yaşayabilirlik denetimi" + Codex "Research Stack V2 planı" (changelog 2026-07-24).

## 1. Güçlü örtüşme (ikisi bağımsız aynı hükme vardı)
- LLM yönlü/karar-motoru tezi **başarısız** — yeni prompt/model/patch ile canlı authority savunulamaz.
- Altyapı **korunur** (collector, canonical ledger, V4 order/protection/reconcile, UI/read-model, shadow replay).
- LLM **yön/fiyat/execution authority taşımaz**; en fazla yapılandırılmış context/sınıflandırma.
- Sermaye öncesi **deterministic kontrat + proof-gate**; evaluator START bir daha ileri taşınmaz; `bypass_quality_gate` yeni yolda yok.

## 2. Codex'in benim ADR'ımdan DAHA GÜÇLÜ olduğu yerler (benimsiyorum)
- **İstatistiksel titizlik:** n=454, expectancy −0.1661, **%95 CI [−0.3311, −0.0010] → sıfır üst sınırın dışında** (anlamlı negatif, "örnek az" değil); PF 0.80; rolling-60 pencerelerin yalnız %14.7'si pozitif; fee-öncesi yön PnL de −40.65. Benim −0.16 gözlemimi **istatistiksel kanıta** yükseltti.
- **proof=pass ayrımı işe yaramaz:** pass n=301 exp −0.181 vs fail n=98 exp −0.213 → validator kazanan edge'i ayrıştırmıyor. (Benim memory'deki −0.164 proof=pass bulgusunu doğruladı + anlamsızlaştırdı.)
- **Ölçüm-aparatı eleştirisi (benim ADR'ın en zayıf noktası):** 9.105 satırlık monolit; `paper_only` moda rağmen wrapper her cycle V4 zincirini uyandırıyor; decision-memory + operational_research_policy 2-3 kapanışı hot-path'e geri sokuyor (online tuning + kohort kirlenmesi); mutable JSON + büyüyen JSONL + mutable START reproducibility'yi bozuyor. **"Mevcut sistemle hiçbir hipotez dürüstçe test edilemez" — haklı.** Benim ADR "hangi edge" diye atladı; önce ölçüm aparatı düzelmeli.
- **Purged walk-forward + sealed-OOS + zorunlu baseline'lar + cost-stress + promotion state machine** — benim "proof-gate" el-savurmamı operasyonel titizliğe çevirdi (backtest-hijyeni ders kitabı).

## 3. Tek gerçek ayrışma — ve dürüst geri adımım
**Codex'in Faz 3'ü YÖNLÜ setup'ları yeniden kuruyor** (`trend_continuation_pullback_v1`, `breakout_reclaim_v1`). Bu, benim ADR'daki **Option B (deterministik yönlü çekirdek)** — ki ben onu "aynı yanlışlanmış sınıf, karşı taraf yok" diye ZAYIF işaretlemiştim ve **Option C/D (yapısal/carry edge: funding/maker/basis)**'yi önermiştim.

**Kısmi geri adımım (entelektüel dürüstlük):** "Yönlü tahminin karşı tarafı yok" argümanım **verimli piyasalar** için geçerli; **kripto altcoin perp'leri verimli DEĞİL** — sistematik kaybeden davranışsal katılımcılar (retail FOMO, likidasyon kaskadları) var; momentum/breakout tam da bunları avlamayı hedefler. Yani yönlü edge kripto'da teorik olarak imkânsız değil. **Dürüst hakem, sealed-OOS'tur** — ki Codex'in tüm tezi bu: *edge sınıfını peşin yargılama, dürüst test aparatını kur, kanıt karar versin.* Bu epistemik olarak benim ADR'ımdan daha disiplinli; ben peşin yargıladım.

**Ama Codex'in planında GERÇEK bir boşluk var:** Faz 3 **yalnız yönlü setup'ları** listeliyor. **Yapısal/carry edge'ler (funding-hasadı, maker/spread, basis) tamamen yok** — hâlbuki bunlar (a) ucuz-test-edilebilir, (b) karşı-tarafı-tanımlı (yüksek prior), (c) grid v2 zaten bu ailenin çalışan bir örneği. Aynı sealed-OOS harness'ından geçmeliler. Not: funding-hasadı sürekli delta-nötr carry pozisyonudur, "entry/stop/TP'li yönlü setup" değil — Codex'in harness'ı bunu da kapsayacak şekilde genişlemeli.

## 4. Süreç kaygım (ayrışma değil, sıralama)
Codex "önce 8-12 hafta mühendislik (monolit strangler + tam harness), sonra edge testi". Paper-only, edge-kanıtsız bir bağlamda bu **ağır**: kanıtın düşük-prior olduğu (yönlü) bir sınıf için güzel bir ölçüm katedrali riski. **Daha yalın alternatif:** minimum-titiz replay/sealed-eval harness'ı önce kur, **en ucuz-yanlışlanabilir hipotezleri** (birkaç yapısal + birkaç yönlü) ilk test et → erken go/no-go; tam monolit-strangler'ı ancak bir şey umut verirse yap. (Codex'in immutable-contract + replay çekirdeği bu yalın yolda da aynen gerekli — yani boşa gitmez.)

## 5. Sentez — önerilen ortak karar
1. **Codex'in mühendislik/ölçüm omurgasını bütünüyle benimse** (immutable contracts, point-in-time snapshot, event-time replay, sealed evaluator, purged walk-forward, promotion state machine, monolit strangler, no-moving-START, no bypass_gate). ADR-001'in en büyük güncellemesi budur.
2. **Edge sınıfını peşin yargılama** (Codex haklı) — ama **Faz 3 setup portföyünü genişlet:** yönlü setup'lar (Codex) + **yapısal/carry setup'lar (funding/maker/basis, ben)** + **grid v2** (mevcut yapısal aday) → hepsi aynı harness ve promotion kapısından.
3. **Harness'ı carry/mikroyapı stratejilerini de kapsayacak şekilde tasarla** (sadece entry/stop/TP'li yönlü setup değil).
4. **Sıralamayı operatör seçsin:** (a) Codex'in tam 8-12 hafta titiz yolu, yoksa (b) yalın "minimum harness → en ucuz hipotezleri önce yanlışla → erken go/no-go" yolu.
5. Bu mimarinin kill-kriteri: hiçbir edge sınıfı (yönlü VEYA yapısal) sealed-OOS + shadow'da net-of-fee pozitif çıkmazsa → ADR-001 Option A (araştırma labı) tabanı; ciddi-kâr hedefi gözden geçirilir.

## 6. Operatör için karar noktaları
- **K1 — Sıralama:** Codex'in tam titiz yolu mu (8-12 hafta), yoksa yalın-MVP-önce mi?
- **K2 — Edge portföyü:** Faz 3'e yapısal/carry setup'ları + grid v2'yi ekliyor muyuz (öneri: evet)?
- **K3 — Kim yürütür:** mühendislik omurgasını (contracts/replay/strangler) Codex mi, ben mi, bölüşerek mi?

— İmza: Claude (Fable 5) — operatör onayı ile, 2026-07-24

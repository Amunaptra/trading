# ADR-001 için Codex Adversaryal Eleştiri Brief'i

**Codex'e görev:** ADR-001'i (`docs/arch/ADR-001-trading-stack-after-llm-falsification.md`) **kırmaya çalış.** Yazarın (Claude) haksız olduğunu varsay. Sonuçları, kanıtı ve önerileri bağımsız doğrula/çürüt. Amaç groupthink değil, en sağlam karar. Aşağıda yazarın **kendi bilerek işaretlediği zayıf noktalar** var — özellikle bunlara yüklen, ama bunlarla sınırlı kalma.

## Bağlam (operatör Faz-0 kısıtları — bunlar sabit)
- Amaç: **ciddi kâr girişimi**, AMA edge kanıtlanana kadar yalnız paper/demo, sermaye yok.
- LLM **yön seçiminden tamamen çıkar**.
- Sabit altyapı: ws_collector (demo) + data_lake + V4 execution. Atılabilir: LLM labı, grid.

## ADR'ın iddiaları — hepsini bağımsız doğrula
1. **"LLM yönlü seçim kanıtlı −EV":** 452 işlem (source_label=LLM, `runtime/paper_closed_trades.jsonl`), net −73.45, beklenti −0.1625, **gross ücret öncesi −38.24**, W30 −0.72. Sayıları kendin hesapla, doğrula.
2. **"Deterministik shadow edge yok":** `signal_layer/runtime/performance_report.json` n=38, expectancy +0.189% ≈ 1 SE.
3. **"Grid v2 kanıtsız":** 6/200 shadow.
4. **Karar:** yönlü-tahmin sınıfını emekliye ayır; yapısal-edge (funding/maker/basis) çekirdeğe geç (Option C→D).

## Yazarın işaretlediği ZAYIF NOKTALAR — bunlara özellikle yüklen

### Z1 — LLM verdikti truncation-bug'lı bir LLM'i mi ölçtü? (en güçlü karşı-argüman)
Gemma `num_ctx=8192` truncation bug'ı 452 işlemin ne kadarını kapsıyordu? Yazarın savunması: truncation **çıktı** JSON'ı kesip `invalid_json → NO trade` yapıyordu (kötü işlem değil, işlem YOK); yürüyen 452 işlem geçerli JSON üretmişti → bağlam büyük ölçüde tamdı; ayrıca **16k fix sonrası 5/5 kayıp** → düzeltme edge'i kurtarmadı. **Codex: bunu çürüt.** Girdi (prompt ~7,773-8,204 vs 8192) kısmen kırpılmış olabilir mi → 452 işlem dejenere mi? Fix-sonrası örneklem (şu an 5, zamanla artacak) −0.16'yı teyit mi çürütüyor mu? Truncation-öncesi/sonrası kohortları ayır, beklentiyi karşılaştır.

### Z2 — "Hiçbir yerde edge yok" abartı mı?
n=38 shadow gerçekten elenebilir mi, yoksa daha büyük/eski bir shadow veri seti (`signal_layer/runtime/shadow_positions*.json`, `shadow_only_plans.json`, `shadow_closed_db_read_model.json`) edge gösteriyor mu? Tam shadow geçmişini tara. Herhangi bir sembol/rejim/timeframe alt-kümesinde **istatistiksel anlamlı** (sadece pozitif değil) net-of-fee edge var mı?

### Z3 — Yapısal edge'ler retail ölçekte gerçekten hasat edilebilir mi?
Funding-hasadı spot+perp (iki bacak/margin) ister — mevcut altyapı (collector demo, V4 tek-yön tek-pozisyon) bunu kaldırır mı yoksa büyük bir inşa mı? Binance demo funding gerçekçi mi? Küçük boyutta ücret sonrası funding/basis edge'i pozitif mi, yoksa yazarın grid gibi "yapısal" kovasına rasyonalize ettiği başka bir kanıtsız şey mi? Maker-rebate Binance ücret kademesinde gerçek mi?

### Z4 — Grid v2 gerçekten yapısal edge mi?
Grid'in range-mean-reversion/maker hipotezi gerçek bir yapısal edge mi, yoksa yönlü-tahminin gizli hali mi (yanlış bantta trend = birikmiş ters envanter)? BRR/likidasyon eklenmiş olması edge yarattığını göstermez.

### Z5 — Öneri fazla mı iddialı?
Option A (araştırma labı) yazar tarafından fazla erken mi eleniyor? "Ciddi kâr" hedefi, kanıtlanmış edge yokluğunda gerçekçi mi, yoksa dürüst tavsiye "canlıya hiç geçme, öğren" mi?

## Codex'ten istenen çıktı
- Her iddia (1-4) için: **doğrulandı / çürütüldü / kısmen** + kendi hesabın.
- Her zayıf nokta (Z1-Z5) için: yazarın savunması **ayakta mı, düştü mü**, kanıtla.
- **Kendi verdiktin:** ADR-001'in kararına katılıyor musun? Katılmıyorsan **hangi opsiyonu** ve neden.
- **En önemli 3 ayrışma** (senin görüşün vs ADR) — reconcile edilecek.
- Yeni bir kör-nokta: ADR'ın hiç düşünmediği bir edge sınıfı veya risk var mı?

Not: Bu salt-değerlendirme. Runtime/config/emir yolu değiştirme. Bulguları `docs/arch/ADR-001-codex-response.md`'ye yaz, imzala.

— Brief yazarı: Claude (Fable 5) — operatör onayı ile, 2026-07-24

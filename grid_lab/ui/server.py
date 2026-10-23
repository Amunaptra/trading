#!/usr/bin/env python3
"""Grid Lab UI v2 - grid tavsiye sinyalleri paneli (salt-okunur, emir yok).

0.0.0.0:8750 - LAN ve Tailscale uzerinden erisilebilir.
Uretici: Claude (Fable 5) - operator onayi ile, 2026-07-09
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA = Path("/srv/ai-server/trading/grid_lab/runtime/grid_candidates.json")
PERF = Path("/srv/ai-server/trading/grid_lab/runtime/grid_advice_performance.json")
PORT = 8750

HTML = """<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8">
<title>Grid Lab — Tavsiye Sinyalleri</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{--bg:#0d1117;--panel:#161b22;--line:#30363d;--dim:#8b949e;--txt:#c9d1d9;--bright:#e6edf3;
--blue:#58a6ff;--green:#3fb950;--red:#f85149;--amber:#d29922}
body{background:var(--bg);color:var(--txt);font-family:system-ui,sans-serif;margin:0;padding:16px 18px}
h1{font-size:19px;margin:0} .sub{color:var(--dim);font-size:12px;margin:4px 0 14px}
.stats{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:8px}
.stat{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 16px;min-width:110px}
.stat .v{font-size:22px;font-weight:700;color:var(--bright)} .stat .l{font-size:11px;color:var(--dim)}
.ctx{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 14px}
.chip{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:5px 10px;font-size:12px;color:var(--dim)}
.chip b{color:var(--bright)}
table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{border-bottom:1px solid #21262d;padding:7px 8px;text-align:right;white-space:nowrap}
th{color:var(--dim);position:sticky;top:0;background:var(--bg);cursor:pointer;user-select:none}
th:hover{color:var(--bright)} th.sorted{color:var(--blue)}
td:first-child,th:first-child{text-align:left}
.mode-neutral{color:var(--blue)} .mode-long_biased{color:var(--green)} .mode-short_biased{color:var(--red)}
.geo{color:var(--amber)} .ok{color:var(--green)} .warn{color:var(--amber)} .bad{color:var(--red)}
.scorebar{display:inline-block;width:46px;height:7px;background:#21262d;border-radius:4px;vertical-align:middle;margin-left:6px}
.scorebar i{display:block;height:100%;background:var(--blue);border-radius:4px}
.tablo-kutu{overflow-x:auto;border:1px solid var(--line);border-radius:10px;padding:0 8px;background:#0e1420}
details{margin-top:14px;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 14px}
summary{cursor:pointer;color:var(--bright);font-size:13px;font-weight:600}
.guide{font-size:13px;line-height:1.65;color:var(--txt);max-width:1000px}
.guide b{color:var(--bright)} .guide .k{color:var(--blue)}
.blocked{color:var(--dim);font-size:12px;line-height:1.8}
.uyari{margin-top:12px;font-size:11.5px;color:var(--dim);border-left:3px solid var(--amber);padding-left:10px}
</style></head><body>
<h1>Grid Lab — Tavsiye Sinyalleri</h1>
<div class="sub" id="meta">yükleniyor…</div>

<div class="stats" id="stats"></div>
<div class="ctx" id="ctx"></div>

<div class="tablo-kutu"><table id="tbl">
<thead><tr>
<th data-k="symbol">Sembol</th><th data-k="grid_mode">Mod</th><th data-k="risk_score">Skor ▾</th>
<th data-k="last_price">Fiyat</th><th data-k="a.grid_lower">Alt Bant</th><th data-k="a.grid_upper">Üst Bant</th>
<th data-k="a.grid_count">Grid</th><th data-k="a.step_type">Adım</th><th data-k="a.spacing_pct">Adım %</th>
<th data-k="a.per_step_net_pct_maker">Net/Adım %</th><th data-k="a.suggested_leverage">Kaldıraç</th>
<th data-k="a.suggested_notional_usdt">Notional</th><th data-k="a.stop_lower">Stop Alt</th>
<th data-k="a.stop_upper">Stop Üst</th><th data-k="trail">Trail</th>
<th data-k="a.est_max_loss_usdt">Maks Zarar $</th><th data-k="a.est_open_days">Thm. Gün</th>
<th data-k="notes">Notlar</th>
</tr></thead><tbody id="rows"></tbody></table></div>

<details open><summary>📈 Tavsiye Karnesi — top-5 listesinin gerçek piyasadaki başarı takibi</summary>
<div class="guide" style="font-size:12px;color:var(--dim);margin:6px 0 10px">
Top-5'e giren her tavsiye, o anki bandıyla takibe alınır. 15 dakikalık mumlardan bant tutma,
stop delme ve seviye dokunuşları (simüle fill) ölçülür; stop delinince veya 7 gün dolunca takip kapanır
ve karneye işlenir. <b>Başarı</b> = simüle net kârı pozitif kapanan takip oranı.
</div>
<div class="stats" id="perfStats"></div>
<div class="tablo-kutu"><table>
<thead><tr><th>Sembol</th><th>Mod</th><th>Skor</th><th>Yaş (gün)</th><th title="grid seviye sayisi">Grid</th><th title="acik LONG pozisyon sayisi (entry alti dolu)">Açık Long</th><th title="acik SHORT pozisyon sayisi (entry ustu dolu)">Açık Short</th><th title="tamamlanan al-sat / short-kapat turu">Tamamlanan (RT)</th><th title="tamamlanan al-sat turlarindan gerceklesmis kar">Grid Kârı $</th><th title="acik pozisyonlarin su anki fiyatta gerceklesmemis PnL i">Gerçekleşmemiş $</th><th title="Grid Kari + Gerceklesmemis = gercek durum">Toplam $</th><th>Açık Env. $</th><th>Risk $</th><th>Bant</th></tr></thead>
<tbody id="perfActive"></tbody></table></div>
<div class="tablo-kutu" style="margin-top:8px"><table>
<thead><tr><th>Kapanan</th><th>Skor</th><th>Neden</th><th>Yaş</th><th>RT</th><th>Grid $</th><th>Envanter $</th><th>Net $</th></tr></thead>
<tbody id="perfClosed"></tbody></table></div>
</details>

<details><summary>🚫 Engellenen semboller ve nedenleri</summary><div class="blocked" id="blocked"></div></details>

<details>
<summary>📖 Bu sayfa nasıl okunur?</summary>
<div class="guide">
<p><b>Bu sayfa nedir:</b> Sistem her 15 dakikada bir tüm izlenen sembolleri tarar ve
<b>"şu anda grid stratejisine uygun mu?"</b> sorusunu cevaplar. Uygun bulunanlar için hazır bir
grid planı önerir. <span class="k">Hiçbir emir otomatik açılmaz</span> — bu bir tavsiye ekranıdır.</p>

<p><b>Sıralama:</b> Tablo varsayılan olarak <b>Skor</b>'a göre büyükten küçüğe sıralıdır.
Skor (0–1) dört bileşenin ağırlıklı ortalamasıdır:
<b>%40</b> fiyatın bant içindeki merkeziliği (ortada = ideal, kenarda = kırılım riski),
<b>%30</b> volatilite uygunluğu (ATR ne ölü ne patlayıcı),
<b>%15</b> funding maliyeti düşüklüğü,
<b>%15</b> long/short sinyal dengesi. Herhangi bir kolon başlığına tıklayarak sıralamayı değiştirebilirsin.</p>

<p><b>Kolonlar:</b><br>
<span class="k">Mod</span> — <span class="mode-neutral">nötr</span>: çift yönlü klasik grid (altta al, üstte sat).
<span class="mode-long_biased">long eğilimli</span> / <span class="mode-short_biased">short eğilimli</span>:
sinyal motorları o yönde yoğunlaşmış; grid tek yöne ağırlık vermeli.<br>
<span class="k">Alt / Üst Bant</span> — grid'in çalışacağı fiyat aralığı (son 48 saatin 1h Donchian kanalı).<br>
<span class="k">Grid</span> — önerilen seviye sayısı.
<span class="k">Adım</span> — <span class="geo">geo</span>metrik (bant genişse, oransal adım) veya aritmetik (eşit adım).<br>
<span class="k">Adım %</span> — iki seviye arası mesafe. <span class="k">Net/Adım %</span> — maker komisyonu düşüldükten
sonra adım başına kalan kâr; <b>pozitif olmak zorunda</b>, kırmızıysa o grid komisyona çalışır.<br>
<span class="k">Kaldıraç</span> — volatiliteye göre öneri (sakin 3x → oynak 1x).
<span class="k">Notional</span> — önerilen toplam bütçe (USDT); seviye başı pay = notional / grid sayısı.<br>
<span class="k">Stop Alt / Üst</span> — bant kırılırsa grid'in tamamen kapatılacağı seviyeler (ATR tamponlu).
<b>Grid stopsuz çalıştırılmaz.</b><br>
<span class="k">Trail</span> — eğilimli modlarda bandın lehte yönde kaydırılacağı tetik fiyatı; nötr modda yoktur.<br>
<span class="k">Maks Zarar</span> — <b>en önemli risk sayısı:</b> fiyat stopa kadar yürürse dolan envanterin
tahmini toplam kaybı (kaldıraç dahil, USDT). Bu rakamı görmeden grid açma.<br>
<span class="k">Thm. Gün</span> — bandın volatiliteye göre ne kadar süre "iş üretebileceğinin" kaba tahmini (1–14 gün).</p>

<p><b>Neden bazı semboller listede yok:</b> Aşağıdaki "Engellenenler" bölümünde her sembolün
elenme nedeni yazar: aktif trend işlemi var (motorlarla kavga etmesin), Chronos güçlü yön veriyor
(trend'de grid tehlikeli), ATR çok düşük/çok yüksek, fiyat bant kenarında (kırılım riski),
4h güçlü trend, aşırı funding.</p>

<p><b>Tavsiye Karnesi nasıl okunur:</b><br>
<span class="k">Başarı Oranı</span> — tamamlanan takiplerin % kaçı simüle net kârı pozitif kapattı (karnenin ana notu).
<span class="k">Bant Tutma</span> — % kaçında fiyat 7 gün bandın içinde kaldı; "rejim tespiti doğru muydu?" sorusunun cevabı.<br>
<span class="k">Grid</span> — grid seviye sayısı. <span class="k">Açık Long / Açık Short</span> — şu an açık bekleyen (round-trip beklemeyen) long ve short pozisyon sayısı; entry altı dolu=long, entry üstü dolu=short. <span class="k">Tamamlanan (RT)</span> — kapanmış al-sat / short-kapat turu sayısı (kârın asıl kaynağı).
<span class="k">Fill</span> — dokunuşlardan kaçının gerçek maker doluma dönüştüğü (boş→dolu geçiş sayısı).
<span class="k">Sim RT</span> — tamamlanmış al-sat turu (fill + karşı seviyeden çıkış); kârın asıl kaynağı budur, dokunuş değil.<br>
<span class="k">Açık Envanter $</span> — şu an dolu (round-trip bekleyen) seviyelerin toplam notional'i.
<span class="k">Risk $</span> — o açık envanter şu anda stop'a çarparsa oluşacak kayıp tahmini.<br>
<span class="k">Sim/Grid $</span> — turlardan gelen komisyon-düşülmüş simüle kâr.
<span class="k">Envanter $</span> — bant kırıldıysa elde kalan dolu seviyelerin stopta kapanma maliyeti.
<span class="k">Net $</span> — Grid $ − Envanter $; nihai hüküm.<br>
<span class="k">Neden</span> — <code>stop_*_break</code>: bant kırıldı (tespit yanıldı) · <code>max_track_days_band_held</code>: 7 gün tuttu (tespit doğru).<br>
<span class="k">Terfi Kapısı</span> — 200 tamamlanmış örnek + ücret-sonrası pozitif beklenti görülmeden gerçek grid emri açılmaz.</p>
</div>
</details>

<div class="uyari">Bu ekran bir <b>tavsiye sinyalidir</b>; otomatik emir açmaz. Varsayımlar: maker-only limit emirler
(%0.04 gidiş-dönüş komisyon), 200 USDT bütçe. "Maks Zarar" ve "Tahmini Gün" modellenmiş kaba tahminlerdir,
garanti değildir. Veriler 15 dakikada bir yenilenir; sayfa 60 saniyede bir kendini günceller.</div>

<script>
let DATA=null, sortKey="risk_score", sortDir=-1;
function get(c,k){if(k==="trail"){const a=c.advice||{};return a.trail_up?2:a.trail_down?1:0}
 if(k==="notes")return (c.notes||[]).length;
 if(k.startsWith("a."))return (c.advice||{})[k.slice(2)];return c[k]}
function f(x,d){if(x===null||x===undefined)return "–";
 return typeof x==="number"?x.toLocaleString("tr-TR",{maximumFractionDigits:d===undefined?6:d}):x}
function render(){
 if(!DATA)return;
 const d=DATA;
 const rows=(d.candidates||[]).filter(c=>c.grid_eligible);
 rows.sort((x,y)=>{const a=get(x,sortKey),b=get(y,sortKey);
  if(a===b)return 0;if(a===null||a===undefined)return 1;if(b===null||b===undefined)return -1;
  return (a<b?-1:1)*sortDir});
 const modes={neutral:0,long_biased:0,short_biased:0};
 rows.forEach(c=>modes[c.grid_mode]=(modes[c.grid_mode]||0)+1);
 document.getElementById("meta").textContent=
  "Son güncelleme: "+(d.generated_at||"").replace("T"," ").slice(0,19)+" UTC · "+
  (d.producer||"")+" · "+(d.signed_by||"");
 document.getElementById("stats").innerHTML=
  "<div class=stat><div class=v>"+rows.length+"</div><div class=l>UYGUN GRİD ADAYI</div></div>"+
  "<div class=stat><div class=v>"+f(d.universe_count,0)+"</div><div class=l>TARANAN SEMBOL</div></div>"+
  "<div class=stat><div class=v class=mode-neutral>"+(modes.neutral||0)+"</div><div class=l>NÖTR</div></div>"+
  "<div class=stat><div class=v>"+(modes.long_biased||0)+" / "+(modes.short_biased||0)+"</div><div class=l>LONG / SHORT EĞİLİMLİ</div></div>";
 const g=d.global_context||{};
 document.getElementById("ctx").innerHTML=
  "<span class=chip>piyasa yönü: <b>"+f(g.market_bias)+"</b></span>"+
  "<span class=chip>breadth: <b>"+f(g.breadth_state)+"</b></span>"+
  "<span class=chip>rejim: <b>"+f(g.regime_forecast)+"</b></span>"+
  "<span class=chip>chronos yaşı: <b>"+f(g.chronos_forecast_age_seconds,0)+" sn</b></span>"+
  "<span class=chip>trend motoru bloğu: <b>"+(d.blocked_by_trend_engine||[]).length+" sembol</b></span>";
 document.getElementById("rows").innerHTML=rows.map(c=>{
  const a=c.advice||{};
  const trail=a.trail_up?("↑ "+f(a.trail_up_trigger)):a.trail_down?("↓ "+f(a.trail_down_trigger)):"yok";
  const sc=c.risk_score||0;
  return "<tr>"+
   "<td><b>"+c.symbol+"</b></td>"+
   "<td class=mode-"+c.grid_mode+">"+(c.grid_mode==="neutral"?"nötr":c.grid_mode==="long_biased"?"long eğl.":"short eğl.")+"</td>"+
   "<td><b>"+f(sc,3)+"</b><span class=scorebar><i style=width:"+(sc*100)+"%></i></span></td>"+
   "<td>"+f(c.last_price)+"</td>"+
   "<td>"+f(a.grid_lower)+"</td><td>"+f(a.grid_upper)+"</td>"+
   "<td><b>"+f(a.grid_count,0)+"</b></td>"+
   "<td class="+(a.step_type==="geometric"?"geo":"")+">"+(a.step_type==="geometric"?"geo":"arit")+"</td>"+
   "<td>"+f(a.spacing_pct,2)+"</td>"+
   "<td class="+((a.per_step_net_pct_maker||0)>0.1?"ok":(a.per_step_net_pct_maker||0)>0?"warn":"bad")+">"+f(a.per_step_net_pct_maker,2)+"</td>"+
   "<td>"+f(a.suggested_leverage,0)+"x</td>"+
   "<td>"+f(a.suggested_notional_usdt,0)+"</td>"+
   "<td>"+f(a.stop_lower)+"</td><td>"+f(a.stop_upper)+"</td>"+
   "<td>"+trail+"</td>"+
   "<td class=warn><b>"+f(a.est_max_loss_usdt,2)+"</b></td>"+
   "<td>"+f(a.est_open_days,1)+"</td>"+
   "<td style='text-align:left;white-space:normal;max-width:230px;color:var(--dim)'>"+(c.notes||[]).join(", ")+"</td>"+
  "</tr>"}).join("");
 const rs=d.reason_summary||{};
 document.getElementById("blocked").innerHTML=Object.entries(rs)
  .filter(([k])=>k!=="range_regime_ok")
  .map(([k,v])=>"<b>"+v+"×</b> "+k).join("<br>");
 document.querySelectorAll("th").forEach(th=>{
  th.classList.toggle("sorted",th.dataset.k===sortKey)});
}
document.querySelectorAll("th").forEach(th=>th.addEventListener("click",()=>{
 const k=th.dataset.k;
 if(sortKey===k)sortDir*=-1;else{sortKey=k;sortDir=-1}
 render()}));
async function loadPerf(){
 try{
  const r=await fetch("/api/performance");const d=await r.json();
  const sr=d.success_rate_pct, bh=d.band_hold_rate_pct;
  document.getElementById("perfStats").innerHTML=
   "<div class=stat><div class=v>"+(d.active_count??"–")+"</div><div class=l>AKTİF TAKİP</div></div>"+
   "<div class=stat><div class=v>"+(d.completed_count??0)+"</div><div class=l>TAMAMLANAN</div></div>"+
   "<div class=stat><div class=v>"+(sr===null||sr===undefined?"–":"%"+sr)+"</div><div class=l>BAŞARI ORANI</div></div>"+
   "<div class=stat><div class=v>"+(bh===null||bh===undefined?"–":"%"+bh)+"</div><div class=l>BANT TUTMA</div></div>"+
   "<div class=stat><div class=v>"+(d.total_grid_pnl_usdt??"–")+"</div><div class=l>GRİD KÂRI $ (gerçekleşen)</div></div>"+
   "<div class=stat><div class=v"+((d.total_unrealized_pnl_usdt||0)>=0?"":" bad")+">"+(d.total_unrealized_pnl_usdt??"–")+"</div><div class=l>GERÇEKLEŞMEMİŞ $</div></div>"+
   "<div class=stat><div class=v"+((d.total_pnl_active_usdt||0)>=0?"":" bad")+">"+(d.total_pnl_active_usdt??"–")+"</div><div class=l>TOPLAM $ (gerçek durum)</div></div>"+
   "<div class=stat><div class=v>"+(d.total_open_fill_count??"–")+"</div><div class=l>AÇIK FILL (poz)</div></div>"+
   "<div class=stat><div class=v>"+(d.total_open_inventory_usdt??"–")+"</div><div class=l>AÇIK ENVANTER $</div></div>"+
   "<div class=stat><div class=v"+((d.total_open_inventory_risk_usdt||0)>0?" bad":"")+">"+(d.total_open_inventory_risk_usdt??"–")+"</div><div class=l>ENVANTER RİSKİ $</div></div>"+
   "<div class=stat><div class=v>"+(d.promotion_gate?.current??0)+"/"+(d.promotion_gate?.target_samples??200)+"</div><div class=l>TERFİ KAPISI</div></div>";
  document.getElementById("perfActive").innerHTML=(d.active||[]).map(a=>
   "<tr><td><b>"+a.symbol+"</b></td><td class=mode-"+a.mode+">"+(a.mode||"")+"</td>"+
   "<td>"+f(a.risk_score,3)+"</td>"+
   "<td>"+f(a.age_days,2)+"</td><td>"+f(a.grid_count,0)+"</td>"+"<td class="+((a.open_long_count||0)>0?"ok":"")+">"+f(a.open_long_count,0)+"</td>"+"<td class="+((a.open_short_count||0)>0?"bad":"")+">"+f(a.open_short_count,0)+"</td>"+"<td>"+f(a.sim_round_trips,0)+"</td>"+
   "<td>"+f(a.sim_grid_pnl_usdt,2)+"</td>"+
   "<td class="+((a.sim_unrealized_pnl_usdt||0)>=0?"ok":"bad")+">"+f(a.sim_unrealized_pnl_usdt,2)+"</td>"+
   "<td class="+((a.sim_total_pnl_usdt||0)>=0?"ok":"bad")+"><b>"+f(a.sim_total_pnl_usdt,2)+"</b></td>"+
   "<td>"+f(a.open_inventory_usdt,2)+"</td>"+
   "<td class="+((a.open_inventory_risk_usdt||0)>0?"bad":"")+">"+f(a.open_inventory_risk_usdt,2)+"</td>"+
   "<td class=lvl>"+f(a.band_low)+" – "+f(a.band_high)+"</td></tr>").join("")||"<tr><td colspan=11 style='color:var(--dim)'>henüz takip yok</td></tr>";
  document.getElementById("perfClosed").innerHTML=(d.recent_closed||[]).slice().reverse().map(a=>
   "<tr><td><b>"+a.symbol+"</b></td><td>"+f(a.risk_score,3)+"</td><td style='text-align:left'>"+(a.close_reason||"")+"</td>"+
   "<td>"+f(a.age_days,1)+"</td><td>"+f(a.sim_round_trips,0)+"</td><td>"+f(a.sim_grid_pnl_usdt,2)+"</td>"+
   "<td>"+f(a.sim_inventory_loss_usdt,2)+"</td>"+
   "<td class="+((a.sim_net_usdt||0)>=0?"ok":"bad")+"><b>"+f(a.sim_net_usdt,2)+"</b></td></tr>").join("")||"<tr><td colspan=8 style='color:var(--dim)'>henüz kapanan takip yok</td></tr>";
 }catch(e){}
}
async function load(){const r=await fetch("/api/advice");DATA=await r.json();render();loadPerf()}
load();setInterval(load,60000);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/api/performance"):
            try:
                body = PERF.read_bytes()
            except Exception as exc:
                body = json.dumps({"ok": False, "error": str(exc)}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/api/advice"):
            try:
                body = DATA.read_bytes()
            except Exception as exc:
                body = json.dumps({"ok": False, "error": str(exc)}).encode()
            ctype = "application/json"
        elif self.path in ("/", "/index.html"):
            body = HTML.encode("utf-8")
            ctype = "text/html; charset=utf-8"
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()

"use strict";

const state = {dashboard:null, activeTab:"overview", selectedSymbol:null, events:[], eventSymbolFilter:"", eventTypeFilter:""};
const EVENT_META = {
  candidate_admission_accepted:{label:"Canlı kabul geçti",meaning:"Collector ön elemesini geçen V2 planı Binance live mark, spread, funding, depth ve zorunlu çıkış kayması kontrollerini geçti."},
  candidate_admission_rejected:{label:"Canlı kabul reddedildi",meaning:"V2 planı Binance live kabul kanıtlarından en az birini geçemedi ve paper takibe alınmadı."},
  advice_admitted:{label:"Tavsiye takibe alındı",meaning:"Uygun bulunan bir grid planı V2 paper takip kohortuna kabul edildi."},
  order_placed:{label:"Grid emri oluşturuldu",meaning:"Paper emir defterine belirli fiyat ve miktarda yeni bir limit emir eklendi; henüz dolmuş değildir."},
  order_fill:{label:"Grid emri doldu",meaning:"Public Binance trade verisi ve konservatif hacim kuralı bir paper emrin kısmen veya tamamen dolduğunu gösterdi."},
  valuation:{label:"Güncel değerleme yapıldı",meaning:"Açık lotlar mark price ile yeniden hesaplandı; net PnL, unrealized, fee, funding, MFE ve MAE güncellendi. Bu bir alım-satım değildir."},
  funding_applied:{label:"Funding işlendi",meaning:"Funding zamanında net long veya short envantere funding geliri ya da gideri uygulandı."},
  forced_exit_fill:{label:"Zorunlu çıkış gerçekleşti",meaning:"Stop, süre veya rejim politikası nedeniyle açık bir lot slippage ve taker fee varsayımıyla paper olarak kapatıldı."},
  record_closed:{label:"Takip kapandı",meaning:"Sembolün V2 takip yaşam döngüsü sona erdi ve final fee/funding sonrası net sonucu kapananlara taşındı."},
  gap_recovery_failed:{label:"Eksik trade verisi alınamadı",meaning:"Trade sıra numaralarında boşluk bulundu ve REST ile geri alınamadı; bilinmeyen aralık için hiçbir fill üretilmedi."}
};
const CANDIDATE_REASON = {
  collector_evaluation_ok_live_admission_pending:"Collector ön elemesi uygun; Binance canlı kabul kontrolü bekliyor",
  near_15m_range_edge:"Fiyat 15 dakikalık bandın kenarında",
  near_1h_range_edge:"Fiyat 1 saatlik bandın kenarında",
  atr_too_low:"Hareket grid maliyetini karşılayacak kadar güçlü değil",
  atr_explosive:"Volatilite grid için patlayıcı seviyede",
  chronos_strong_direction_short:"Chronos güçlü düşüş yönü görüyor",
  chronos_strong_direction_long:"Chronos güçlü yükseliş yönü görüyor",
  signal_breakout_active:"Sinyal motorunda aktif breakout var",
  collector_price_breakout:"Collector fiyatı son bandı kırmış durumda",
  trend_engine_active_position_or_plan:"Trend motorunda açık pozisyon veya plan var",
  strong_4h_trend:"4 saatlik hareket tek yönde fazla güçlü",
  directional_15m_momentum:"15 dakikalık momentum fazla yönlü",
  directional_1h_momentum:"1 saatlik momentum fazla yönlü",
  spread_too_wide:"Alış-satış farkı fazla geniş",
  insufficient_24h_liquidity:"24 saatlik işlem hacmi yetersiz",
  collector_top_book_capacity_insufficient:"Collector kotasyonunda görünür üst kademe kapasitesi yetersiz",
  collector_slippage_proxy_too_high:"Collector spread tabanlı kayma göstergesi fazla",
  capital_budget_below_exchange_grid_min:"10/20/30 USDT marjinle exchange minimumu karşılanmıyor",
  capital_budget_below_grid_count_min:"Bütçe en az dört grid aralığını kuramıyor",
  symbol_rule_quantization_failed:"Tick veya miktar yuvarlaması exchange minimumunu bozuyor",
  price_tick_collapsed_grid_levels:"Tick size grid seviyelerini birleştiriyor",
  one_sided_signal_density:"Long-short sinyal dağılımı tek taraflı",
  missing_collector_quote:"Collector kotasyonu bulunamadı",
  insufficient_collector_15m_bars:"15 dakikalık collector mum geçmişi yetersiz",
  insufficient_collector_1h_bars:"1 saatlik collector mum geçmişi yetersiz",
  insufficient_collector_4h_bars:"4 saatlik collector mum geçmişi yetersiz",
  required_input_unavailable:"Zorunlu runtime girdilerinden biri eksik veya bayat"
};
const $ = (id) => document.getElementById(id);
const esc = (value) => String(value ?? "-").replace(/[&<>'"]/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[ch]));
const num = (value, digits=4) => value === null || value === undefined || Number.isNaN(Number(value)) ? "-" : Number(value).toLocaleString("tr-TR", {minimumFractionDigits:0, maximumFractionDigits:digits});
const pnlClass = (value) => Number(value) > 0 ? "positive" : Number(value) < 0 ? "negative" : "";
const iso = (value) => value ? new Date(value).toLocaleString("tr-TR", {hour12:false}) : "-";
const age = (value) => value ? Math.max(0, Math.round((Date.now() - new Date(value).getTime()) / 1000)) : null;
const activeRecords = () => state.dashboard?.state?.active || [];
const selected = () => activeRecords().find(row => row.symbol === state.selectedSymbol) || activeRecords()[0];

function toast(message){const el=$("toast");el.textContent=message;el.classList.add("show");clearTimeout(toast.timer);toast.timer=setTimeout(()=>el.classList.remove("show"),5000)}
function metric(label,value,sub="",klass=""){return `<div class="metric" title="${esc(sub)}"><span>${esc(label)}</span><strong class="${klass}">${value}</strong><small>${esc(sub)}</small></div>`}
function detailMetric(label,value,klass=""){return `<div class="detail-metric"><span>${esc(label)}</span><b class="${klass}">${value}</b></div>`}

async function loadDashboard(showSpin=false){
  if(showSpin)$("refreshButton").classList.add("spinning");
  try{
    const response=await fetch("/api/dashboard",{cache:"no-store"});
    if(!response.ok)throw new Error(`HTTP ${response.status}`);
    const payload=await response.json();if(!payload.ok)throw new Error(payload.error||"API hatası");
    state.dashboard=payload;
    if(!state.selectedSymbol || !activeRecords().some(row=>row.symbol===state.selectedSymbol)) state.selectedSymbol=activeRecords()[0]?.symbol||null;
    renderAll();
    if(state.activeTab==="events")await loadEvents();
  }catch(error){setTransport("bad","UI VERİSİ YOK");toast(`V2 snapshot okunamadı: ${error.message}`)}
  finally{$("refreshButton").classList.remove("spinning")}
}

function setTransport(kind,label){const el=$("transportStatus");el.className=`status-pill ${kind}`;el.querySelector("b").textContent=label}

function renderAll(){
  const {state:tracker,performance:perf}=state.dashboard;
  const quality=perf.data_quality||tracker.data_quality||{};
  const degraded=quality.status?.startsWith("degraded") || (quality.degraded_symbols||[]).length;
  setTransport(degraded?"warn":"ok",degraded?"DEGRADED":"AKIŞ SAĞLIKLI");
  $("updatedAt").textContent=`Snapshot ${iso(tracker.updated_at)} · ${age(tracker.updated_at)} sn`;
  renderMetrics(perf,tracker);renderQuality(quality,perf);renderPlainSummary(perf,tracker,quality);renderSources(quality,tracker);renderActive();renderChart();renderDetail();renderSignals();renderSymbolOptions();renderBook();renderEventMeaning();renderClosed();renderLegacy();
}

function renderMetrics(perf,tracker){
  const records=tracker.active||[];
  const fees=records.reduce((sum,row)=>sum+Number(row.fees_paid_usdt||0),0);
  const unrealized=records.reduce((sum,row)=>sum+Number(row.unrealized_pnl_usdt||0),0);
  const roundTrips=records.reduce((sum,row)=>sum+Number(row.completed_round_trips||0),0);
  const fills=records.reduce((sum,row)=>sum+(row.orders||[]).filter(order=>Number(order.filled_qty)>0).length,0);
  const gate=perf.promotion_gate||{};
  $("metrics").innerHTML=
    metric("AKTİF",num(perf.active_count,0),"top_n sınırı")+
    metric("TOPLAM NET",`${num(perf.active_total_net_pnl_usdt,4)} $`,"fee + funding dahil",pnlClass(perf.active_total_net_pnl_usdt))+
    metric("UNREALIZED",`${num(unrealized,4)} $`,"mark-price",pnlClass(unrealized))+
    metric("ÖDENEN FEE",`${num(fees,4)} $`,"paper varsayımı","warning")+
    metric("FILL EMRİ",num(fills,0),"partial dahil")+
    metric("TAMAMLANAN RT",num(roundTrips,0),"lot kapanışları")+
    metric("KAPANAN",num(perf.completed_count,0),`expectancy ${num(perf.closed_expectancy_usdt,3)} $`)+
    metric("TERFİ KAPISI",`${num(gate.current,0)}/${num(gate.target_samples,0)}`,"UI kesimi değil","neutral");
}

function renderQuality(quality,perf){
  const band=$("qualityBand"), degraded=quality.status?.startsWith("degraded")||(quality.degraded_symbols||[]).length;
  band.className=`quality-band ${degraded?"degraded":""}`;
  $("qualityTitle").textContent=degraded?"Kayıt seviyesi gap mevcut":"Public veri hattı sağlıklı";
  $("qualityFacts").innerHTML=`<span>Durum <b>${esc(quality.status)}</b></span><span>Tarihsel gap <b>${num(quality.record_gap_count,0)}</b></span><span>Degraded <b>${esc((quality.degraded_symbols||[]).join(", ")||"yok")}</b></span><span>Invariant <b>${(perf.invariant_errors||[]).length}</b></span>`;
}

function renderPlainSummary(perf,tracker,quality){
  const candidates=state.dashboard?.candidates_v2||{}, eligible=Number(candidates.eligible_count??(candidates.candidates||[]).filter(row=>row.grid_eligible).length), tracked=(tracker.active||[]).length;
  const admission=tracker.admission||{}, accepted=Number(admission.accepted_count||0), rejected=Number(admission.rejected_count||0);
  const net=Number(perf.active_total_net_pnl_usdt||0), degraded=quality.degraded_symbols||[];
  const netText=net>0?`Takip edilen gridler fee ve funding sonrası toplam ${num(net,3)} USDT artıda.`:net<0?`Takip edilen gridler fee ve funding sonrası toplam ${num(Math.abs(net),3)} USDT ekside.`:"Takip edilen gridlerin toplam net sonucu şu anda sıfıra yakın.";
  $("plainSummary").innerHTML=`<div class="plain-item"><i></i><div><b>V2 ön eleme ${eligible} · canlı kabul ${accepted}</b><span>Aktif ${tracked} kayıt yalnız V2 tavsiyesi ve Binance live admission kaynağından gelir. Canlı reddedilen: ${rejected}.</span></div></div><div class="plain-item ${net<0?"negative":""}"><i></i><div><b>V2 paper sonuç: ${net>=0?"artıda":"ekside"}</b><span>${esc(netText)}</span></div></div><div class="plain-item ${degraded.length?"warning":""}"><i></i><div><b>${degraded.length?`${degraded.length} sembolde eksik veri aralığı`:"Veri akışı şu anda sağlıklı"}</b><span>${degraded.length?`${degraded.join(", ")} için bilinmeyen trade aralığında fill üretilmiyor.`:`Tarihsel gap sayısı ${num(quality.record_gap_count,0)}; güncel degraded kayıt yok.`}</span></div></div>`;
}

function renderSources(quality,tracker){
  const admission=tracker.admission||{};
  const rows=[
    ["Trade",quality.trade_source],["Mark",quality.mark_source],["Order book",quality.book_source],
    ["Bağlantı",iso(quality.connected_at)],["Candidate epoch",iso(tracker.last_candidate_generated_at)],
    ["Candidate kaynağı",tracker.candidate_source],["Canlı admission",`${admission.accepted_count||0} kabul / ${admission.rejected_count||0} red`],
    ["Admission zamanı",iso(admission.checked_at)],["Engine",tracker.engine_version]
  ];
  $("sourceList").innerHTML=rows.map(([key,value])=>`<div><dt>${esc(key)}</dt><dd>${esc(value)}</dd></div>`).join("");
}

function renderActive(){
  const rows=activeRecords();$("activeNote").textContent=`${rows.length} aktif · satıra tıklayın`;
  $("activeRows").innerHTML=rows.map(row=>{
    const degraded=String(row.data_quality||"").startsWith("degraded");
    return `<tr data-symbol="${esc(row.symbol)}"><td class="symbol">${esc(row.symbol)}</td><td><span class="status-tag ${degraded?"warn":"ok"}">${esc(row.data_quality)}</span></td><td>${num(row.mark_price,8)}</td><td class="${pnlClass(row.total_net_pnl_usdt)}"><b>${num(row.total_net_pnl_usdt,5)}</b></td><td class="${pnlClass(row.realized_grid_pnl_usdt)}">${num(row.realized_grid_pnl_usdt,5)}</td><td class="${pnlClass(row.unrealized_pnl_usdt)}">${num(row.unrealized_pnl_usdt,5)}</td><td class="warning">${num(row.fees_paid_usdt,5)}</td><td class="${pnlClass(row.funding_pnl_usdt)}">${num(row.funding_pnl_usdt,5)}</td><td><span class="positive">${num(row.mfe_total_pnl_usdt,3)}</span> / <span class="negative">${num(row.mae_total_pnl_usdt,3)}</span></td><td>${num(row.spread_bps,3)} bp</td><td>${num(row.completed_round_trips,0)}</td><td class="${row.gap_count?"warning":""}">${num(row.gap_count,0)}</td></tr>`
  }).join("")||`<tr><td class="empty" colspan="12">Aktif V2 kaydı yok</td></tr>`;
  document.querySelectorAll("#activeRows tr[data-symbol]").forEach(row=>row.addEventListener("click",()=>{state.selectedSymbol=row.dataset.symbol;renderDetail();$("detailPanel").hidden=false;$("detailPanel").scrollIntoView({behavior:"smooth",block:"nearest"})}));
}

function renderChart(){
  const canvas=$("pnlChart"), records=activeRecords(), ratio=window.devicePixelRatio||1;
  const width=Math.max(320,canvas.clientWidth),height=220;canvas.width=width*ratio;canvas.height=height*ratio;
  const ctx=canvas.getContext("2d");ctx.scale(ratio,ratio);ctx.clearRect(0,0,width,height);
  if(!records.length)return;
  const values=records.map(row=>Number(row.total_net_pnl_usdt||0));const bound=Math.max(.01,...values.map(Math.abs));
  const left=82,right=18,top=18,rowH=(height-34)/records.length,zero=left+(width-left-right)/2;
  ctx.font="11px system-ui";ctx.textBaseline="middle";
  records.forEach((row,index)=>{const y=top+index*rowH+rowH/2;ctx.fillStyle="#8997a2";ctx.textAlign="right";ctx.fillText(row.symbol,left-10,y);ctx.strokeStyle="#27313a";ctx.beginPath();ctx.moveTo(left,y+rowH/2-4);ctx.lineTo(width-right,y+rowH/2-4);ctx.stroke();const value=values[index],bar=(width-left-right)/2*Math.abs(value)/bound,end=value>=0?zero+bar:zero-bar;ctx.fillStyle=value>=0?"#4dc47d":"#f06a67";ctx.fillRect(value>=0?zero:end,y-6,bar,12);const clipped=value>=0?end>width-right-58:end<left+58;ctx.fillStyle=clipped?"#08100c":"#e5ebef";ctx.textAlign=clipped?(value>=0?"right":"left"):(value>=0?"left":"right");ctx.fillText(num(value,4),clipped?(value>=0?end-5:end+5):(value>=0?end+6:end-6),y)});
  ctx.strokeStyle="#53616c";ctx.beginPath();ctx.moveTo(zero,8);ctx.lineTo(zero,height-10);ctx.stroke();
}

function renderDetail(){
  const row=selected();if(!row){$("detailPanel").hidden=true;return}$("detailTitle").textContent=row.symbol;
  const longQty=(row.lots||[]).filter(l=>l.side==="LONG").reduce((s,l)=>s+Number(l.quantity),0),shortQty=(row.lots||[]).filter(l=>l.side==="SHORT").reduce((s,l)=>s+Number(l.quantity),0);
  $("detailMetrics").innerHTML=detailMetric("REFERANS",num(row.reference_price,8))+detailMetric("MARK",num(row.mark_price,8))+detailMetric("LONG QTY",num(longQty,8),"positive")+detailMetric("SHORT QTY",num(shortQty,8),"negative")+detailMetric("AÇIK EMİR",num((row.orders||[]).filter(o=>["open","partial"].includes(o.status)).length,0))+detailMetric("SPREAD",`${num(row.spread_bps,3)} bp`)+detailMetric("BAND",`${num(row.band_low,6)} – ${num(row.band_high,6)}`)+detailMetric("STOP",`${num(row.stop_lower,6)} – ${num(row.stop_upper,6)}`)+detailMetric("BUY & HOLD",`${num(row.buy_hold_pnl_usdt,4)} $`,pnlClass(row.buy_hold_pnl_usdt))+detailMetric("NOTIONAL",`${num(row.suggested_notional_usdt,2)} $`)+detailMetric("CANDIDATE",esc(row.candidate_status))+detailMetric("REASON",esc(row.candidate_reason));
  const span=Number(row.stop_upper)-Number(row.stop_lower),position=span>0?(Number(row.mark_price)-Number(row.stop_lower))/span*100:50;$("rangeProgress").value=Math.max(0,Math.min(100,position));
  $("rangeLabels").innerHTML=[row.stop_lower,row.band_low,row.mark_price,row.band_high,row.stop_upper].map(value=>`<span>${num(value,6)}</span>`).join("");
}

function renderSignals(){
  const data=state.dashboard?.candidates_v2||{}, legacy=state.dashboard?.candidates||{}, rows=(data.candidates||[]).filter(row=>row.grid_eligible).sort((a,b)=>Number(b.scores?.opportunity_score||0)-Number(a.scores?.opportunity_score||0)), context=data.global_context||{};
  $("signalUpdated").textContent=`Üretim ${iso(data.generated_at)} · ${age(data.generated_at)} sn`;
  $("candidateNotice").className=`candidate-notice ${data.status==="ok"?"ok":"warn"}`;
  $("candidateNotice").innerHTML=`<b>${data.status==="ok"?"Collector girdileri tam":"Collector girdilerinde kalite uyarısı var"}</b><span>Bu liste collector evreni, demo mumları ve demo kotasyonlarıyla ön eleme yapar. Takip başladığında fiyat, funding, depth ve kayma Binance canlı verisinden doğrulanır.</span>`;
  const admission=state.dashboard?.state?.admission||{};
  $("signalSummary").innerHTML=metric("ÖN ELEME UYGUN",num(rows.length,0),"Binance canlı kabul gerekir")+metric("CANLI KABUL",num(admission.accepted_count,0),`${num(admission.rejected_count,0)} red`)+metric("TARANAN",num(data.universe_count,0),"Collector evreni")+metric("ESKİ V1 UYGUN",num(legacy.eligible_count,0),"Yalnız karşılaştırma")+metric("PAPER TAKİP",num(activeRecords().length,0),"Yalnız V2 kaynağı","neutral");
  $("candidateContext").innerHTML=`<span class="context-chip">Piyasa yönü <b>${esc(context.market_bias)}</b></span><span class="context-chip">Pozitif / negatif <b>${num(context.market_positive_pct,1)}% / ${num(context.market_negative_pct,1)}%</b></span><span class="context-chip">Breadth <b>${esc(context.breadth_state)}</b></span><span class="context-chip">Rejim <b>${esc(context.regime_forecast)}</b></span><span class="context-chip">Global durdurma <b>${esc(context.global_kill||"yok")}</b></span><span class="context-chip">Değerlendirme <b>${esc(data.evaluation_environment)}</b></span><span class="context-chip">Takip <b>${esc(data.tracking_environment)}</b></span>`;
  $("signalRows").innerHTML=rows.map(row=>{const advice=row.advice||{},e=row.evidence||{},score=Number(row.scores?.opportunity_score||0);return `<tr><td class="symbol">${esc(row.symbol)}</td><td><b>${num(score,3)}</b><progress class="score-progress" max="1" value="${Math.max(0,Math.min(1,score))}"></progress></td><td>${num(advice.margin_budget_usdt,0)} $</td><td>${num(advice.suggested_leverage,0)}x</td><td>${num(advice.suggested_notional_usdt,0)} $</td><td>${num(advice.grid_count,0)} / ${num(advice.level_count,0)}</td><td class="positive">${num(advice.expected_net_step_pct,2)}%</td><td>${num(advice.expected_net_per_roundtrip_usdt,3)} $</td><td>${num(advice.roundtrips_for_1_5_usdt,0)} tur</td><td>${num(e.spread_bps,2)} bp</td><td>${num(Number(e.quote_volume_24h_usdt||0)/1e6,1)} M$</td><td>${num(advice.nearest_stop_distance_pct,2)}%</td><td class="warning"><b>${num(advice.estimated_max_loss_usdt,2)} $</b></td><td>${esc(e.collector_quote_source||"collector")}</td></tr>`}).join("")||`<tr><td colspan="14" class="empty">Collector verisi sağlıklı, fakat şu anda ön elemeyi geçen grid planı yok. Aşağıdaki red dağılımı nedeni gösterir.</td></tr>`;
  $("candidateReasons").innerHTML=Object.entries(data.reason_summary||{}).map(([reason,count])=>`<div><b>${num(count,0)}</b><span>${esc(CANDIDATE_REASON[reason]||reason)}</span><small>${esc(reason)}</small></div>`).join("");
  const v2BySymbol=Object.fromEntries((data.candidates||[]).map(row=>[row.symbol,row]));
  const legacyRows=(legacy.candidates||[]).filter(row=>row.grid_eligible).sort((a,b)=>Number(b.risk_score||0)-Number(a.risk_score||0));
  $("legacyCompareRows").innerHTML=legacyRows.map(row=>{const decision=v2BySymbol[row.symbol],label=decision?.grid_eligible?"V2 kanıtlarını geçti":CANDIDATE_REASON[decision?.reason]||decision?.reason||"V2 evreninde yok";return `<tr><td class="symbol">${esc(row.symbol)}</td><td>${num(row.risk_score,3)}</td><td>${num(row.advice?.suggested_notional_usdt,0)} $</td><td class="${decision?.grid_eligible?"positive":"warning"}">${esc(label)}</td></tr>`}).join("")||`<tr><td colspan="4" class="empty">Eski V1 tavsiyesi yok</td></tr>`;
}

function renderSymbolOptions(){
  const records=activeRecords(),options=records.map(row=>`<option value="${esc(row.symbol)}" ${row.symbol===state.selectedSymbol?"selected":""}>${esc(row.symbol)}</option>`).join("");
  $("bookSymbol").innerHTML=options;
  const eventSelect=$("eventSymbol"), symbols=records.map(row=>row.symbol), selected=symbols.includes(state.eventSymbolFilter)?state.eventSymbolFilter:"";
  eventSelect.innerHTML=`<option value="">Tümü</option>${symbols.map(symbol=>`<option value="${esc(symbol)}">${esc(symbol)}</option>`).join("")}`;
  eventSelect.value=selected;state.eventSymbolFilter=selected;
}

function renderBook(){
  const row=selected();if(!row){$("orderRows").innerHTML=`<tr><td colspan="10" class="empty">Aktif kayıt yok</td></tr>`;return}
  const orders=row.orders||[],lots=row.lots||[];$("orderCount").textContent=`${orders.length} emir`;$("lotCount").textContent=`${lots.length} açık lot`;
  const open=orders.filter(o=>["open","partial"].includes(o.status)).length,filled=orders.filter(o=>o.status==="filled").length,partial=orders.filter(o=>o.status==="partial").length;
  $("bookSummary").innerHTML=detailMetric("SEMBOL",row.symbol)+detailMetric("AÇIK",num(open,0))+detailMetric("PARTIAL",num(partial,0),"warning")+detailMetric("FILLED",num(filled,0),"positive")+detailMetric("LOTLAR",num(lots.length,0))+detailMetric("SON TRADE ID",num(row.last_trade_id,0));
  $("orderRows").innerHTML=orders.map(o=>`<tr><td>${esc(o.order_id)}</td><td><span class="side-tag ${String(o.side).toLowerCase()}">${esc(o.side)}</span></td><td>${esc(o.role)}</td><td>${num(o.level_index,0)}</td><td>${num(o.price,8)}</td><td>${num(o.quantity,8)}</td><td>${num(o.filled_qty,8)}</td><td>${num(o.remaining_qty,8)}</td><td>${esc(o.status)}</td><td>${esc(o.parent_fill_id)}</td></tr>`).join("")||`<tr><td colspan="10" class="empty">Emir yok</td></tr>`;
  $("lotRows").innerHTML=lots.map(l=>{const mark=Number(row.mark_price),entry=Number(l.entry_price),qty=Number(l.quantity),pnl=l.side==="LONG"?(mark-entry)*qty:(entry-mark)*qty;return `<tr><td>${esc(l.lot_id)}</td><td><span class="side-tag ${l.side==="LONG"?"buy":"sell"}">${esc(l.side)}</span></td><td>${num(qty,8)}</td><td>${num(entry,8)}</td><td>${esc(l.entry_fill_id)}</td><td class="${pnlClass(pnl)}">${num(pnl,5)}</td></tr>`}).join("")||`<tr><td colspan="6" class="empty">Açık lot yok</td></tr>`;
}

async function loadEvents(){
  const symbol=state.eventSymbolFilter,type=state.eventTypeFilter,query=new URLSearchParams({limit:"200"});if(symbol)query.set("symbol",symbol);if(type)query.set("type",type);
  try{const response=await fetch(`/api/events?${query}`,{cache:"no-store"});const payload=await response.json();if(!payload.ok)throw new Error(payload.error);state.events=payload.events||[];renderEvents()}catch(error){toast(`Event kuyruğu okunamadı: ${error.message}`)}
}
function renderEventMeaning(){
  const meta=EVENT_META[state.eventTypeFilter];
  $("eventMeaning").innerHTML=meta?`<span><b>${esc(meta.label)}:</b>${esc(meta.meaning)}</span>`:`<span><b>Tüm olaylar:</b>Takibe kabul, emir, fill, değerleme, funding, kapanış ve veri kalitesi olaylarının tamamı gösterilir.</span>`;
}
function renderEvents(){
  $("eventRows").innerHTML=state.events.map(e=>{const detail=e.reason||e.policy||e.order_status||e.data_quality||"",meta=EVENT_META[e.event_type]||{label:e.event_type};return `<tr><td>${iso(e.event_time)}</td><td class="symbol">${esc(e.symbol)}</td><td><span class="event-name">${esc(meta.label)}</span><small class="event-code">${esc(e.event_type)}</small></td><td>${esc(e.side||e.order?.side)}</td><td>${num(e.quantity??e.order?.quantity,8)}</td><td>${num(e.fill_price??e.mark_price??e.order?.price,8)}</td><td>${num(e.fee_usdt,6)}</td><td>${num(e.market_trade_id,0)}</td><td title="${esc(JSON.stringify(e))}">${esc(detail)}</td></tr>`}).join("")||`<tr><td colspan="9" class="empty">Filtreye uygun event yok</td></tr>`;
}
function renderClosed(){
  const rows=state.dashboard?.state?.closed||[];$("closedCount").textContent=`${rows.length} kayıt`;
  $("closedRows").innerHTML=rows.slice().reverse().map(row=>`<tr><td class="symbol">${esc(row.symbol)}</td><td>${iso(row.started_at)}</td><td>${iso(row.closed_at)}</td><td>${esc(row.close_reason)}</td><td class="${pnlClass(row.realized_grid_pnl_usdt)}">${num(row.realized_grid_pnl_usdt,5)}</td><td class="warning">${num(row.fees_paid_usdt,5)}</td><td class="${pnlClass(row.funding_pnl_usdt)}">${num(row.funding_pnl_usdt,5)}</td><td class="${pnlClass(row.total_net_pnl_usdt)}"><b>${num(row.total_net_pnl_usdt,5)}</b></td><td>${num(row.completed_round_trips,0)}</td><td><span class="positive">${num(row.mfe_total_pnl_usdt,3)}</span> / <span class="negative">${num(row.mae_total_pnl_usdt,3)}</span></td><td>${esc(row.data_quality)}</td></tr>`).join("")||`<tr><td colspan="11" class="empty">Henüz kapanan V2 takibi yok</td></tr>`;
}

function renderLegacy(){
  const rows=state.dashboard?.legacy_state?.active||[];
  $("legacyCount").textContent=`${rows.length} dondurulmuş kayıt`;
  $("legacyRows").innerHTML=rows.map(row=>`<tr><td class="symbol">${esc(row.symbol)}</td><td><span class="status-tag warn">legacy_v1_frozen</span></td><td>${num(row.mark_price,8)}</td><td class="${pnlClass(row.total_net_pnl_usdt)}"><b>${num(row.total_net_pnl_usdt,5)}</b></td><td class="${pnlClass(row.realized_grid_pnl_usdt)}">${num(row.realized_grid_pnl_usdt,5)}</td><td class="${pnlClass(row.unrealized_pnl_usdt)}">${num(row.unrealized_pnl_usdt,5)}</td><td class="warning">${num(row.fees_paid_usdt,5)}</td><td class="${pnlClass(row.funding_pnl_usdt)}">${num(row.funding_pnl_usdt,5)}</td><td><span class="positive">${num(row.mfe_total_pnl_usdt,3)}</span> / <span class="negative">${num(row.mae_total_pnl_usdt,3)}</span></td><td>${num(row.completed_round_trips,0)}</td><td class="${row.gap_count?"warning":""}">${num(row.gap_count,0)}</td></tr>`).join("")||`<tr><td colspan="11" class="empty">Legacy V1 kaydı yok</td></tr>`;
}

document.querySelectorAll(".tab").forEach(button=>button.addEventListener("click",async()=>{state.activeTab=button.dataset.tab;document.querySelectorAll(".tab").forEach(tab=>tab.classList.toggle("active",tab===button));document.querySelectorAll(".view").forEach(view=>view.classList.toggle("active",view.id===`view-${state.activeTab}`));if(state.activeTab==="events")await loadEvents();if(state.activeTab==="book")renderBook()}));
$("refreshButton").addEventListener("click",()=>loadDashboard(true));$("closeDetail").addEventListener("click",()=>$("detailPanel").hidden=true);$("bookSymbol").addEventListener("change",event=>{state.selectedSymbol=event.target.value;renderBook();renderDetail()});$("eventSymbol").addEventListener("change",event=>{state.eventSymbolFilter=event.target.value;loadEvents()});$("eventType").addEventListener("change",event=>{state.eventTypeFilter=event.target.value;renderEventMeaning();loadEvents()});window.addEventListener("resize",()=>state.dashboard&&renderChart());
loadDashboard();setInterval(loadDashboard,5000);

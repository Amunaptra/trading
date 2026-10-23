const $ = id => document.getElementById(id);
let SNAPSHOT = null;
let successorExecutionView = null;
let lastLiveSuccessAt = 0;
let liveError = null;
const closedPage = { payload: null, offset: 0, controller: null, token: 0, error: null };

function renderDemoAuthority() {
  const e = successorExecutionView;
  const fresh = e?.available === true && Number.isFinite(e.generated_at_ms)
    && Date.now() - e.generated_at_ms >= 0 && Date.now() - e.generated_at_ms <= 20000;
  const active = fresh && e.orders_enabled === true && e.state === "ACTIVE_DEMO";
  const label = !fresh ? "Demo emir durumu okunamıyor" : active ? "Demo emir gönderimi AÇIK" : `Demo yeni giriş KAPALI · ${e.state}`;
  setText("subtitle", `Binance Demo · V4 operasyon görünümü · ${label}`);
  setText("submitPill", !fresh ? "EMİR DURUMU BELİRSİZ" : active ? "DEMO EMİRLERİ AÇIK" : "YENİ EMİR KAPALI");
  const pill = $("submitPill");
  if (pill) pill.className = `pill ${active ? "ok" : "warn"}`;
}

const esc = value => String(value ?? "-").replace(/[&<>"']/g, ch => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#039;"
}[ch]));

const fmtDate = value => {
  if (!value || value === "-") return "-";
  try {
    let clean = String(value).trim();
    if (!clean.includes("T")) {
      clean = clean.replace(" ", "T");
    }
    if (!clean.includes("Z") && !clean.includes("+") && !clean.includes("-", 10)) {
      clean += "Z";
    }
    const d = new Date(clean);
    if (Number.isNaN(d.getTime())) return esc(value);
    const pad = n => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  } catch (err) {
    return esc(value);
  }
};

const num = value => {
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
};

const fmt = (value, digits = 3) => {
  const n = num(value);
  if (n === null) return esc(value);
  return n.toFixed(digits).replace(/\.?0+$/, "");
};

const age = seconds => {
  const n = num(seconds);
  if (n === null) return "-";
  if (n < 60) return `${fmt(n, 1)}s`;
  if (n < 3600) return `${fmt(n / 60, 1)}m`;
  return `${fmt(n / 3600, 1)}h`;
};

const clsNum = value => {
  const n = num(value);
  if (n === null || n === 0) return "muted";
  return n > 0 ? "ok" : "bad";
};

const card = (label, value, klass = "") =>
  `<div class="card"><div class="label">${esc(label)}</div><div class="value ${klass}">${esc(value)}</div></div>`;

const kv = rows => rows.map(([k, v, klass = ""]) => `<div>${esc(k)}</div><div class="${klass}">${esc(v)}</div>`).join("");
const money = value => {
  const n = num(value);
  if (n === null) return "-";
  const sign = n > 0 ? "+" : "";
  return `${sign}${fmt(n, 4)} USDT`;
};
const pctOf = (value, base) => {
  const v = num(value);
  const b = Math.abs(num(base) || 0);
  if (v === null || !b) return "-";
  return `${fmt((v / b) * 100, 4)}%`;
};
const setText = (id, value) => {
  const el = $(id);
  if (el) el.textContent = value;
};
const setHtml = (id, value) => {
  const el = $(id);
  if (el) el.innerHTML = value;
};

const HUMAN = {
  long: "Long", short: "Short", BUY: "BUY", SELL: "SELL",
  PROTECTED_OPEN: "Korumalı Açık", OPEN_UNPROTECTED: "Korumasız Açık",
  NEW: "Bekliyor", FILLED: "Gerçekleşti", CANCELED: "İptal",
  STOP_MARKET: "Stop", TAKE_PROFIT_MARKET: "Kâr Al",
  stop: "Stop", tp1: "Hedef", tp2: "Hedef 2", profit_lock: "Kâr Kilidi",
  be_stop: "Başabaş Stop", protective_market_close: "Koruma Kapanışı",
};
const human = value => HUMAN[String(value ?? "")] || String(value ?? "-").replaceAll("_", " ");
const sideClass = value => String(value || "").toLowerCase() === "long" ? "ok" : "bad";
const statusBadge = (value, klass = "") => `<span class="status-badge ${klass}">${esc(human(value))}</span>`;

let snapshotRequest = null;
function getSnapshot() {
  if (snapshotRequest) return snapshotRequest;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  snapshotRequest = (async () => {
    try {
      const res = await fetch(`/api/snapshot?view=live&_=${Date.now()}`, {
        cache: "no-store", signal: controller.signal
      });
      if (!res.ok) throw new Error(`snapshot ${res.status}`);
      return await res.json();
    } finally {
      clearTimeout(timer);
      snapshotRequest = null;
    }
  })();
  return snapshotRequest;
}

async function closePosition(symbol) {
  const clean = String(symbol || "").toUpperCase();
  if (!clean) return;
  if (!window.confirm(`${clean} pozisyonu reduce-only MARKET ile kapatilacak. Devam?`)) return;
  const res = await fetch("/api/admin/positions/close", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    cache: "no-store",
    body: JSON.stringify({ symbol: clean, reason: "v4_ui_close_button" })
  });
  if (res.status === 401) {
    window.location.href = `/admin/login?next=${encodeURIComponent("/")}`;
    return;
  }
  const payload = await res.json().catch(() => ({}));
  if (!res.ok || !payload.ok) {
    window.alert(`Kapatma basarisiz: ${payload.error || payload.status || res.status}`);
    return;
  }
  window.alert(`${clean} kapatma emri gonderildi.`);
  render(await getSnapshot());
}

function renderCards(d) {
  const safety = d.safety || {};
  const counts = d.counts || {};
  const pnl = d.pnl || {};
  $("cards").innerHTML = [
    card("Açık Kâr / Zarar", money(pnl.open_pnl_usdt), clsNum(pnl.open_pnl_usdt)),
    card("Temiz Örneklem · Net", money(pnl.net_pnl_usdt), clsNum(pnl.net_pnl_usdt)),
    card("Kaynak Kapanışları · Net", money(d.closed_evaluation_scopes?.source_cash?.net_pnl_usdt), clsNum(d.closed_evaluation_scopes?.source_cash?.net_pnl_usdt)),
    card("Açık Pozisyon", counts.positions ?? 0, counts.positions ? "blue" : "muted"),
    card("Toplam Büyüklük", `${fmt(pnl.open_notional_usdt, 2)} USDT`, "blue"),
    card("Koruma", safety.apply_stop_update_enabled ? "AKTİF" : "KAPALI", safety.apply_stop_update_enabled ? "ok" : "bad"),
    card("Açık Emir", counts.open_orders ?? 0, counts.open_orders ? "warn" : "muted")
  ].join("");
  const positions = d.positions || [];
  const protectedCount = positions.filter(row => row.state === "PROTECTED_OPEN").length;
  const unprotectedCount = positions.length - protectedCount;
  const latestClosed = d.latest_closed_trade || (d.closed_trades || d.closed_trades_all || [])[0];
  setText("operatorHeadline", unprotectedCount ? "Dikkat: korumasız pozisyon var" : "Sistem korumaları normal");
  setText("operatorSummary", `${protectedCount}/${positions.length} pozisyon korumalı · ${counts.open_orders ?? 0} açık emir${latestClosed ? ` · son kapanış ${latestClosed.symbol} ${money(latestClosed.net_pnl_usdt ?? latestClosed.realized_pnl_usdt)}` : ""}`);
  const dot = $("operatorDot");
  if (dot) dot.className = `status-dot ${unprotectedCount ? "bad-bg" : "ok-bg"}`;
  $("modePill").textContent = `${d.environment || "-"} · V4`;
  $("refreshPill").textContent = `Son yenileme ${new Date().toLocaleTimeString()}`;
  $("refreshPill").className = "pill ok";
  renderDemoAuthority();
}

function renderMilestone(d) {
  const milestone = d.milestone || {};
  const perf = d.performance_summary || {};
  const enabled = Boolean(milestone.enabled);
  const reason = milestone.reason || "disabled";
  setText(
    "milestoneInfo",
    enabled
      ? `${milestone.symbol || "-"} | hidden ${milestone.hidden_count ?? 0}`
      : `disabled: ${reason}${milestone.symbol ? ` (${milestone.symbol})` : ""}`
  );
  setHtml("milestoneKv", kv([
    ["State", enabled ? "enabled" : `disabled: ${reason}`, enabled ? "ok" : "warn"],
    ["Symbol", milestone.symbol || "-"],
    ["Closed", perf.closed_count ?? 0],
    ["Open", perf.open_count ?? 0],
    ["Winrate", perf.winrate_pct == null ? "-" : `${fmt(perf.winrate_pct, 2)}%`, clsNum((perf.winrate_pct ?? 0) - 50)],
    ["Net PnL", money(perf.net_pnl_usdt), clsNum(perf.net_pnl_usdt)],
    ["Realized", money(perf.realized_pnl_usdt), clsNum(perf.realized_pnl_usdt)],
    ["Commission", money(perf.commission_usdt), "muted"],
    ["TP1 / TP2", `${perf.tp1 ?? 0} / ${perf.tp2 ?? 0}`],
    ["Profit Lock", perf.profit_lock ?? 0, (perf.profit_lock ?? 0) ? "ok" : "muted"],
    ["Stop / BE", `${perf.stop ?? 0} / ${perf.be_stop ?? 0}`],
    ["Other", perf.closed_other ?? perf.other ?? 0],
  ]));
}

function renderDbReadModel(d) {
  const model = d.db_read_model || {};
  const source = d.closed_trades_source || {};
  const summary = model.summary || {};
  const compare = model.compare || {};
  const parity = source.parity || model.parity || {};
  const diff = parity.diff || {};
  const ok = Boolean(model.ok && source.db_usable !== false && (parity.ok ?? true));
  setText(
    "dbReadModelInfo",
    ok
      ? `OK | source ${source.source || model.mode || "-"} | rows ${source.db_rows_available ?? model.closed_trades_count ?? "-"}`
      : `${model.status || "not_ready"} | ${source.fallback_reason || "read_model_not_usable"}`
  );
  setHtml("dbReadModelCards", [
    card("Status", model.status || (ok ? "ok" : "not_ready"), ok ? "ok" : "bad"),
    card("DB Rows", source.db_rows_available ?? model.closed_trades_count ?? 0, ok ? "ok" : "warn"),
    card("Closed", summary.closed_count ?? compare.db_closed_count ?? "-", "blue"),
    card("WR", summary.winrate_pct == null ? "-" : `${fmt(summary.winrate_pct, 2)}%`, clsNum((summary.winrate_pct ?? 0) - 50)),
    card("Net", money(summary.net_pnl_usdt ?? compare.db_net_pnl_usdt), clsNum(summary.net_pnl_usdt ?? compare.db_net_pnl_usdt)),
    card("Parity", parity.status || (parity.ok ? "ok" : "-"), parity.ok ? "ok" : "warn"),
  ].join(""));
  setHtml("dbReadModelKv", kv([
    ["Updated", model.updated_at || source.db_updated_at || "-"],
    ["Mode", model.mode || "-"],
    ["Source", source.source || "-"],
    ["DB Status", source.db_status || model.status || "-"],
    ["DB Usable", source.db_usable === false ? "false" : "true", source.db_usable === false ? "bad" : "ok"],
    ["Fallback", source.fallback_reason || model.fallback_reason || "-"],
    ["File Age", age(source.file_age_seconds)],
    ["Loaded", source.loaded_count ?? "-"],
  ]));
  setHtml("dbReadModelParityKv", kv([
    ["Parity OK", parity.ok === false ? "false" : "true", parity.ok === false ? "bad" : "ok"],
    ["Count Match", diff.count_match === false ? "false" : "true", diff.count_match === false ? "bad" : "ok"],
    ["Outcome Match", diff.outcome_match === false ? "false" : "true", diff.outcome_match === false ? "bad" : "ok"],
    ["Latest 20", diff.latest_20_match === false ? "false" : "true", diff.latest_20_match === false ? "bad" : "ok"],
    ["Net Match", diff.net_pnl_match === false ? "false" : "true", diff.net_pnl_match === false ? "bad" : "ok"],
    ["Net Diff", money(diff.net_pnl_diff_usdt ?? compare.net_pnl_diff_usdt), clsNum(diff.net_pnl_diff_usdt ?? compare.net_pnl_diff_usdt)],
    ["File Count", compare.file_milestone_closed_count ?? source.milestone_count ?? "-"],
    ["DB Count", compare.db_closed_count ?? source.db_expected_count ?? "-"],
  ]));
}

function renderSentiment(d) {
  const s = d.market_sentiment || {};
  const dec = s.decision || {};
  const risk = dec.risk_multipliers || {};
  const global = s.binance_futures_24h || {};
  const v4 = s.v4_symbol_universe_24h || {};
  setText("sentimentInfo", `${dec.market_bias || s.status || "-"} | conf ${fmt(dec.confidence, 2)} | age ${age(s.source_latency_seconds)}`);
  setHtml("sentimentCards", [
    card("Bias", dec.market_bias || "-", dec.market_bias === "short" ? "bad" : dec.market_bias === "long" ? "ok" : "warn"),
    card("Confidence", fmt(dec.confidence, 2), "blue"),
    card("Long Risk", `${fmt(risk.long, 2)}x`, clsNum((risk.long ?? 0) - 0.5)),
    card("Short Risk", `${fmt(risk.short, 2)}x`, clsNum((risk.short ?? 0) - 0.5)),
    card("Global Neg", `${fmt(global.negative_pct, 2)}%`, clsNum(50 - (global.negative_pct ?? 0))),
    card("V4 Neg", `${fmt(v4.negative_pct, 2)}%`, clsNum(50 - (v4.negative_pct ?? 0))),
  ].join(""));
  setHtml("sentimentKv", kv([
    ["Generated", s.generated_at || s.updated_at || "-"],
    ["Score", fmt(dec.score, 3), clsNum(dec.score)],
    ["Quality", dec.quality?.status || "-"],
    ["Coverage", dec.quality?.short_term_coverage_pct == null ? "-" : `${fmt(dec.quality.short_term_coverage_pct, 2)}%`],
    ["Notes", (dec.notes || []).slice(0, 6).join(", ") || "-"],
    ["Fetch Error", s.fetch_error || "-"],
  ]));
  setHtml("sentimentContextKv", kv([
    ["BTC 24h", `${fmt(global.major_symbol_change_pct?.BTCUSDT, 3)}%`, clsNum(global.major_symbol_change_pct?.BTCUSDT)],
    ["ETH 24h", `${fmt(global.major_symbol_change_pct?.ETHUSDT, 3)}%`, clsNum(global.major_symbol_change_pct?.ETHUSDT)],
    ["Top Volume Neg", `${fmt(global.top_volume_negative_pct, 2)}%`, clsNum(50 - (global.top_volume_negative_pct ?? 0))],
    ["V4 WR", `${fmt(s.v4_context?.winrate_pct, 2)}%`, clsNum((s.v4_context?.winrate_pct ?? 0) - 50)],
    ["V4 Net", money(s.v4_context?.net_pnl_usdt), clsNum(s.v4_context?.net_pnl_usdt)],
    ["Context", (dec.execution_context_notes || []).join(", ") || "-"],
  ]));
}

function renderAdvice(d) {
  const advice = d.policy_advice || {};
  const block = (advice.block_new_entries || []).map(x => ({ ...x, action: x.action || "block_new_entries" }));
  const reduce = (advice.risk_reduce || []).map(x => ({ ...x, action: x.action || "risk_reduce" }));
  const allow = (advice.allow_normal || []).map(x => ({ ...x, action: x.action || "allow_normal" }));
  const rows = [...block, ...reduce, ...allow];
  setText("adviceInfo", `${block.length} block / ${reduce.length} reduce / ${allow.length} allow`);
  setHtml("adviceCards", [
    card("Block", block.length, block.length ? "bad" : "muted"),
    card("Risk Reduce", reduce.length, reduce.length ? "warn" : "muted"),
    card("Allow", allow.length, allow.length ? "ok" : "muted"),
    card("Version", advice.advice_version || "-", "blue"),
  ].join(""));
  setHtml("adviceRows", rows.length ? rows.slice(0, 120).map(r => `
    <tr>
      <td class="${r.action === "block_new_entries" ? "bad" : r.action === "risk_reduce" ? "warn" : "ok"}">${esc(r.action)}</td>
      <td>${esc(r.scope)}</td>
      <td>${esc(r.key)}</td>
      <td>${esc(r.closed ?? r.recent?.trades ?? "-")}</td>
      <td>${r.winrate_pct == null ? "-" : `${fmt(r.winrate_pct, 2)}%`}</td>
      <td class="${clsNum(r.net_pnl_usdt)}">${money(r.net_pnl_usdt)}</td>
      <td>${r.risk_multiplier == null ? "-" : `${fmt(r.risk_multiplier, 2)}x`}</td>
      <td>${esc((r.reasons || []).join(", "))}</td>
    </tr>
  `).join("") : `<tr><td colspan="8">Research advice kaydi yok.</td></tr>`);
}

function renderChainLatency(d) {
  const c = d.chain_latency || {};
  const chains = Array.isArray(c.chains) ? c.chains : [];
  setText("chainLatencyInfo", `chains ${c.chain_count ?? chains.length ?? 0} | events ${c.event_count ?? 0} | telemetry age ${age(c.telemetry_age_seconds)}`);
  setHtml("chainLatencyCards", [
    card("Chains", c.chain_count ?? chains.length ?? 0, chains.length ? "ok" : "muted"),
    card("Events", c.event_count ?? 0, (c.event_count ?? 0) ? "blue" : "muted"),
    card("Unassigned", c.unassigned_event_count ?? 0, (c.unassigned_event_count ?? 0) ? "warn" : "muted"),
    card("Report Age", age(c.age_seconds), (c.age_seconds ?? 0) > 600 ? "warn" : "ok"),
    card("Telemetry Age", age(c.telemetry_age_seconds), (c.telemetry_age_seconds ?? 0) > 600 ? "warn" : "ok"),
  ].join(""));
  setHtml("chainLatencyRows", chains.length ? chains.slice(0, 80).map(r => `
    <tr>
      <td>${esc(r.chain_id || r.id || "-")}</td>
      <td>${esc(r.symbol || "-")}</td>
      <td>${esc(r.event_count ?? r.events ?? "-")}</td>
      <td>${age(r.submit_ack_seconds ?? r.submit_ack_latency_seconds)}</td>
      <td>${age(r.fill_to_position_seconds ?? r.fill_to_pos_seconds)}</td>
      <td>${age(r.protect_seconds ?? r.protect_latency_seconds)}</td>
      <td>${age(r.protected_seconds ?? r.protected_latency_seconds)}</td>
      <td>${esc(r.emergency_status || r.emergency || "-")}</td>
      <td>${esc(r.last_event_at || r.updated_at || "-")}</td>
    </tr>
  `).join("") : `<tr><td colspan="9">Chain latency report stale veya chain eslesmesi yok.</td></tr>`);
}

function renderSignal(d) {
  const src = d.signal?.source || {};
  const latency = d.signal?.latency || {};
  $("signalInfo").textContent = `raw: ${src.raw_signal_count ?? src.count ?? 0} | age: ${age(d.ages?.decision)}`;
  $("signalKv").innerHTML = kv([
    ["Started", src.raw_signals_started_at || src.started_at],
    ["Updated", src.raw_signals_updated_at || src.updated_at],
    ["Raw Count", src.raw_signal_count ?? src.count ?? 0],
    ["Candidate Count", latency.candidate_count ?? 0],
    ["Rejected Count", latency.rejected_count ?? 0],
    ["Decision Age", age(d.ages?.decision)],
  ]);
  const policy = d.policy || {};
  const sanitizer = d.sanitizer || {};
  const pro = d.pro_scalp_sanitizer || {};
  $("policyKv").innerHTML = kv([
    ["Policy Total", policy.total_plans ?? 0],
    ["Initial Tradeable", policy.initial_tradeable ?? 0],
    ["Main Kept", sanitizer.kept ?? 0],
    ["Main Moved", sanitizer.moved ?? 0],
    ["Pro Input", pro.input ?? 0],
    ["Pro Kept", pro.kept ?? 0],
  ]);
}

function renderShadowV4Transfer(d) {
  const t = d.shadow_v4_transfer || {};
  const counts = t.counts || {};
  const dispositions = t.disposition_counts || {};
  const rows = Array.isArray(t.dispositions) ? t.dispositions : (Array.isArray(t.sample) ? t.sample : []);
  const reasonCounts = {};
  rows.forEach(r => (r.reasons || []).forEach(reason => {
    const key = String(reason || "").trim();
    if (key) reasonCounts[key] = (reasonCounts[key] || 0) + 1;
  }));
  const topReasons = Object.entries(reasonCounts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([reason, count]) => `${reason}:${count}`)
    .join(" | ");
  const ok = t.status === "ok";
  const stale = (num(t.age_seconds) ?? 999999) > 600;
  setText(
    "shadowV4TransferInfo",
    `${t.status || "missing"} | source ${counts.source_rows ?? 0} | candidates ${counts.candidates ?? 0} | rejected ${counts.rejected ?? 0} | age ${age(t.age_seconds)}${topReasons ? " | top: " + topReasons : ""}`
  );
  setHtml("shadowV4TransferCards", [
    card("Status", t.status || "missing", ok && !stale ? "ok" : "bad"),
    card("Source", counts.source_rows ?? 0, (counts.source_rows ?? 0) ? "blue" : "warn"),
    card("Identity", `${counts.source_with_identity ?? 0}/${counts.source_rows ?? 0}`, (counts.missing_identity ?? 0) ? "bad" : "ok"),
    card("Candidates", counts.candidates ?? 0, (counts.candidates ?? 0) ? "ok" : "muted"),
    card("Rejected", counts.rejected ?? 0, (counts.rejected ?? 0) ? "warn" : "muted"),
    card("Sanitizer", counts.sanitizer_blocked ?? 0, (counts.sanitizer_blocked ?? 0) ? "warn" : "muted"),
    card("Missing/Extra", `${counts.missing_in_decision ?? 0}/${counts.extra_in_decision ?? 0}`, ((counts.missing_in_decision ?? 0) || (counts.extra_in_decision ?? 0)) ? "bad" : "ok"),
  ].join(""));
  setHtml("shadowV4TransferKv", kv([
    ["Source Updated", t.source?.updated_at || "-"],
    ["Source Path", t.source?.path || "-"],
    ["Source Mode", t.source?.mode || "-"],
    ["Contract Updated", t.updated_at || "-"],
    ["Contract Age", age(t.age_seconds), stale ? "bad" : "ok"],
    ["Schema", t.schema_version || "-"],
  ]));
  setHtml("shadowV4TransferIssueKv", kv([
    ["Missing Identity", counts.missing_identity ?? 0, (counts.missing_identity ?? 0) ? "bad" : "ok"],
    ["Missing In Decision", counts.missing_in_decision ?? 0, (counts.missing_in_decision ?? 0) ? "bad" : "ok"],
    ["Extra In Decision", counts.extra_in_decision ?? 0, (counts.extra_in_decision ?? 0) ? "bad" : "ok"],
    ["Candidate Identity", `${counts.candidates_with_source_identity ?? 0}/${counts.candidates ?? 0}`, (counts.candidates_with_source_identity ?? 0) === (counts.candidates ?? 0) ? "ok" : "bad"],
    ["Rejected Identity", `${counts.rejected_with_source_identity ?? 0}/${counts.rejected ?? 0}`, (counts.rejected_with_source_identity ?? 0) === (counts.rejected ?? 0) ? "ok" : "bad"],
    ["Sanitizer Identity", `${counts.sanitizer_blocked_with_source_identity ?? 0}/${counts.sanitizer_blocked ?? 0}`, (counts.sanitizer_blocked ?? 0) ? "warn" : "ok"],
    ["Disposition", Object.entries(dispositions).map(([k, v]) => `${k}:${v}`).join(" | ") || "-"],
  ]));
  const dispositionClass = value => {
    const v = String(value || "");
    if (v === "execution_candidate") return "ok";
    if (v === "execution_rejected" || v === "sanitizer_blocked") return "warn";
    if (v === "missing_identity" || v === "missing_in_v4_decision") return "bad";
    return "muted";
  };
  setHtml("shadowV4TransferRows", rows.length ? rows.slice(0, 40).map(r => `
    <tr>
      <td><span class="tag">${esc(r.symbol)}</span></td>
      <td>${esc(r.engine)}</td>
      <td>${esc(r.timeframe)}</td>
      <td>${esc(r.side)}</td>
      <td class="${dispositionClass(r.disposition)}">${esc(r.disposition || "-")}<br><span class="mini">${esc(r.reason_source || "-")}</span></td>
      <td>${esc((r.reasons || []).join(", ") || "-")}</td>
      <td>${esc(r.entry_adverse_drift_pct == null ? "-" : fmt(r.entry_adverse_drift_pct, 4) + "%")}<br><span class="mini">${esc(r.slippage_bucket || "-")}</span></td>
      <td>${esc(r.signal_age_to_decision_seconds == null ? "-" : fmt(r.signal_age_to_decision_seconds, 1) + "s")}<br><span class="mini">phase ${esc(r.decision_phase_seconds == null ? "-" : fmt(r.decision_phase_seconds, 1) + "s")}</span></td>
      <td>${esc(String(r.source_plan_hash || "-").replace("sha256:", "").slice(0, 16))}</td>
    </tr>
  `).join("") : `<tr><td colspan="9">Transfer contract kaydi yok.</td></tr>`);
}

function renderExecution(d) {
  const submit = d.submit || {};
  const protect = d.protect || {};
  const cancel = d.cancel_stale || {};
  const orphan = d.cancel_orphan || {};
  $("executionInfo").textContent = `${submit.status || "-"} / ${protect.status || "-"}`;
  $("submitKv").innerHTML = kv([
    ["Submit Status", submit.status],
    ["Submitted", submit.submitted],
    ["Reasons", (submit.reasons || []).join(", ")],
    ["Symbol", submit.intent?.symbol],
    ["Engine", submit.intent?.engine],
    ["Updated", submit.updated_at],
  ], submit.submitted ? "ok" : "");
  $("protectKv").innerHTML = kv([
    ["Protection Status", protect.status],
    ["Submitted", protect.submitted],
    ["Reasons", (protect.reasons || []).join(", ")],
    ["Symbol", protect.symbol],
    ["Plan", protect.plan_hash ? String(protect.plan_hash).slice(0, 12) : "-"],
    ["Updated", protect.updated_at],
  ]);
  $("cancelKv").innerHTML = kv([
    ["Stale Limit Check", cancel.status],
    ["Checked", cancel.checked ?? 0],
    ["Cancelled", cancel.cancelled ?? 0],
    ["Orphan Algo Check", orphan.status],
    ["Orphan Checked", orphan.checked ?? 0],
    ["Orphan Cancelled", orphan.cancelled ?? 0],
    ["Updated", cancel.updated_at],
  ]);
}

function renderPositions(d) {
  const rows = d.positions || [];
  const protectedCount = rows.filter(r => r.state === "PROTECTED_OPEN").length;
  $("positionInfo").textContent = `${rows.length} açık · ${protectedCount} korumalı`;
  $("positionsRows").innerHTML = rows.length ? rows.map(r => `
    <tr>
      <td><div class="stack"><span class="tag">${esc(r.symbol)}</span><span class="small">${esc(r.source_label || "Signal")} · ${esc(r.engine)} · ${esc(r.timeframe)}</span></div></td>
      <td>${statusBadge(r.side, sideClass(r.side))}</td>
      <td>${statusBadge(r.state, r.state === "PROTECTED_OPEN" ? "ok" : "bad")}</td>
      <td><div class="stack"><strong>${fmt(r.entry_actual, 8)}</strong><span class="small">Mark ${fmt(r.mark, 8)} · plan ${fmt(r.entry_plan, 8)}</span></div></td>
      <td><div class="stack"><strong>${fmt(r.notional, 2)} USDT</strong><span class="small">${fmt(r.qty, 6)} adet · ${esc(r.leverage)}x ${esc(r.margin_type)}</span></div></td>
      <td><div class="stack"><span class="bad">Stop ${fmt(r.stop_actual, 8)}</span><span class="ok">Hedef ${fmt(r.tp1_plan, 8)}</span><span class="small">${r.target_count === 1 ? `Tek TP · ${esc(r.target_r || "2")}R · tam miktar` : `${esc(r.target_count)} hedef`}</span></div></td>
      <td class="${clsNum(r.pnl_usdt)}"><div class="stack"><strong>${money(r.pnl_usdt)}</strong><span>${r.r == null ? "-" : `${fmt(r.r, 3)}R`} · ${pctOf(r.pnl_usdt, r.notional)}</span><span class="small">Slippage ${r.slippage_pct == null ? "-" : `${fmt(r.slippage_pct, 4)}%`}</span></div></td>
      <td><div class="stack"><strong>${r.profit_lock?.trailing_enabled ? esc(r.profit_lock.trailing_mode || "Aktif") : "Bekliyor"}</strong><span class="small">${r.profit_lock?.next_trigger_usdt ? `Sonraki ${money(r.profit_lock.next_trigger_usdt)}` : "Tetik yok"}</span></div></td>
      <td><button type="button" class="mini close-position" data-symbol="${esc(r.symbol)}">Kapat</button></td>
    </tr>`).join("") : `<tr><td colspan="9" class="empty-state">Açık pozisyon yok.</td></tr>`;
}

function renderOrders(d) {
  const rows = d.open_orders || [];
  const stops = rows.filter(r => String(r.type || "").includes("STOP")).length;
  const targets = rows.filter(r => String(r.type || "").includes("TAKE_PROFIT")).length;
  $("orderInfo").textContent = `${rows.length} açık · ${stops} stop · ${targets} hedef`;
  $("orderRows").innerHTML = rows.length ? rows.map(r => `
    <tr>
      <td><span class="tag">${esc(r.symbol)}</span></td>
      <td class="${r.is_v4 || r.is_cpc ? "ok" : "warn"}">${esc(r.owner || (r.is_v4 ? "V4" : "Harici"))}</td>
      <td><div class="stack"><strong>${esc(human(r.type))}</strong><span class="small mono-cell">${esc(r.client_order_id)}</span></div></td>
      <td>${esc(human(r.side))}</td>
      <td><strong>${fmt(r.stop_price || r.price, 8)}</strong></td>
      <td><div class="stack"><span>${fmt(r.orig_qty, 6)}</span><span class="small">${r.reduce_only || r.close_position ? "Pozisyon azaltır" : "Yeni pozisyon"}</span></div></td>
      <td>${statusBadge(r.status, r.status === "NEW" ? "ok" : "warn")}</td>
    </tr>
  `).join("") : `<tr><td colspan="7" class="empty-state">Açık koruma emri yok.</td></tr>`;
}

function latencyText(row) {
  const l = row.latency || {};
  const source = l.candle_open_to_source_seconds;
  const decision = l.candle_open_to_decision_seconds;
  if (source == null && decision == null) return "-";
  return `src ${fmt(source, 1)}s / dec ${fmt(decision, 1)}s`;
}

function candidateSourceLabel(row) {
  const plan = row.source_plan || {};
  const source = String(plan.v4_mirror_source || row.v4_mirror_source || "").toLowerCase();
  const producer = String(plan.producer || row.producer || "").toLowerCase();
  const strategy = String(plan.strategy_source || row.strategy_source || "").toLowerCase();
  if (source.includes("llm") || producer.includes("llm") || strategy.includes("llm")) return "LLM";
  if (source.includes("shadow") || producer.includes("shadow")) return "Shadow";
  return "Signal";
}

function renderCandidates(d) {
  const accepted = (d.candidates || []).map(row => ({ ...row, decision_status: "ISLEME UYGUN" }));
  const rejected = (d.rejections || []).map(row => ({ ...row, decision_status: "REDDEDILDI" }));
  const rows = [...accepted, ...rejected];
  $("candidateInfo").textContent = `${accepted.length} isleme uygun / ${rejected.length} reddedildi`;
  $("candidateRows").innerHTML = rows.length ? rows.slice(0, 250).map(r => `
    <tr>
      <td><span class="tag">${esc(r.symbol)}</span></td>
      <td><span class="tag">${esc(candidateSourceLabel(r))}</span></td>
      <td><span class="tag ${r.decision_status === "ISLEME UYGUN" ? "ok" : "warn"}">${esc(r.decision_status)}</span></td>
      <td>${esc(r.engine)}</td>
      <td>${esc(r.timeframe)}</td>
      <td>${esc(r.side)}</td>
      <td>${esc(r.entry_type)}</td>
      <td>${fmt(r.entry_price, 8)}</td>
      <td>${fmt(r.current_mark_price, 8)}</td>
      <td class="${clsNum(r.entry_adverse_drift_pct)}">${fmt(r.entry_adverse_drift_pct, 4)}%</td>
      <td>${esc(latencyText(r))}</td>
      <td>${esc((r.reasons || []).join(", "))}</td>
    </tr>`).join("") : `<tr><td colspan="12">Guncel V4 karari yok.</td></tr>`;
}

function fillSelect(id, values, prefix) {
  const el = $(id);
  const current = el.value;
  el.innerHTML = `<option value="">${prefix}: Hepsi</option>` + [...values].sort().map(v => `<option value="${esc(v)}">${esc(human(v))}</option>`).join("");
  el.value = current;
}

function closedRowsForScope(rows) {
  const scope = $("closedScope")?.value || "current";
  if (scope === "all") return rows;
  if (scope === "current") return rows.filter(r => (r.source_label || "Signal") === "Signal");
  return rows.filter(r => (r.source_label || "Signal") === scope);
}

function renderClosed(d) {
  const sourceSelect = $("closedSource");
  const sourceMode = sourceSelect ? sourceSelect.value : "snapshot";
  const scope = $("closedScope")?.value || "current";
  const dbRows = d.db_read_model?.closed_trades || [];
  const archiveRows = sourceMode === "snapshot"
    ? (d.closed_trades_all || [])
    : (dbRows.length ? dbRows : (d.closed_trades_all || []));
  let rows = scope === "current"
    ? (d.closed_trades || [])
    : scope === "current_excluded"
      ? (d.closed_trades_evaluation_excluded || [])
      : closedRowsForScope(archiveRows);
  const paged = d.transport?.history_included === false;
  const page = closedPage.payload?.scope === scope ? closedPage.payload : null;
  if (paged) rows = page?.rows || [];
  const source = d.closed_trades_source || {};
  const trust = d.closed_trades_trust_filter || {};
  const hidden = source.hidden_pre_cutoff_count ?? trust.db?.hidden_pre_cutoff_count ?? trust.file?.hidden_pre_cutoff_count ?? 0;
  const raw = source.raw_loaded_count ?? trust.db?.raw_count ?? trust.file?.raw_count ?? rows.length;
  const trustText = trust.enabled
    ? ` | trusted after ${esc(trust.cutoff_utc || "-")} | hidden ${hidden}/${raw}`
    : "";
  setText(
    "closedSourceInfo",
    scope === "current"
      ? `${d.reporting_cohort?.label || "Yeni motor"} · ${rows.length} temiz kapanış · ${d.reporting_cohort?.note || ""}`
      : scope === "current_excluded"
        ? `Aynı kaynak · değerlendirme dışı ${d.closed_evaluation_scopes?.excluded_diagnostic?.closed_count ?? rows.length} kapanış · son ${rows.length} kayıt gösteriliyor · gerçek kâr/zarar korunur, temiz örnekleme katılmaz`
        : `Arşiv — tüm dönemler · ${rows.length} kayıt${trustText}`
  );
  setText("closedTitle", scope === "current" ? "Yeni Motor — Temiz Kapanış Örneklemi" : scope === "current_excluded" ? "Yeni Motor — Değerlendirme Dışı Kapanışlar" : "Arşiv — Kapanan İşlemler");
  fillSelect("closedEngine", new Set(page?.options?.engine || rows.map(r => r.engine).filter(Boolean)), "Motor");
  fillSelect("closedOutcome", new Set(page?.options?.outcome || rows.map(r => r.outcome || r.outcome_display).filter(Boolean)), "Sonuç");
  fillSelect("closedSide", new Set(page?.options?.side || rows.map(r => r.side).filter(Boolean)), "Yön");
  if (paged) {
    const totals = page?.totals;
    setText("closedTotals", totals
      ? `${totals.closed_count} kapanış · Brüt: ${money(totals.realized_pnl_usdt)} · Komisyon: ${money(totals.commission_usdt)} · Net: ${money(totals.net_pnl_usdt)} · Funding hariç · tüm eşleşmelerin toplamı (sayfadan bağımsız, en fazla ${page.window_limit} kayıtlık pencere)${closedPage.error ? ' · ESKİ VERİ' : ''}`
      : "Kapanış toplamları yükleniyor…");
    const epoch = d.reporting_cohort?.ui_epoch;
    setText("closedSourceInfo", `${scope === "current" ? "Temiz örneklem" : scope === "current_excluded" ? "Değerlendirme dışı" : "Arşiv"} · ${page?.total ?? "?"} eşleşme${epoch && scope !== "all" ? ` · Yeni başlangıç: ${fmtDate(epoch.entries_from_utc)} sonrası AÇILAN işlemler; devir pozisyonları arşivde` : ""} · son ${page?.window_limit ?? 600} kayda kadar okuma penceresi · toplamlar sayfadan bağımsız`);
    setText("closedPageInfo", closedPage.error
      ? `GÜNCELLENEMEDİ · ${closedPage.error}${page ? ` · son veri ${fmtDate(page.updated_at)}` : ""}`
      : page ? `${page.total ? page.offset + 1 : 0}–${page.offset + rows.length} / ${page.total} · ${fmtDate(page.updated_at)}` : "Kapanışlar yükleniyor…");
    if ($("closedPrev")) $("closedPrev").disabled = !page || page.offset === 0;
    if ($("closedNext")) $("closedNext").disabled = !page || !page.has_more;
  }
  const q = $("closedSearch").value.trim().toUpperCase();
  const engine = $("closedEngine").value;
  const outcome = $("closedOutcome").value;
  const side = $("closedSide").value;
  const filtered = paged ? rows : rows.filter(r =>
    (!q || String(r.symbol || "").toUpperCase().includes(q)) &&
    (!engine || r.engine === engine) &&
    (!outcome || (r.outcome || r.outcome_display) === outcome) &&
    (!side || r.side === side)
  );
  $("closedRows").innerHTML = filtered.length ? filtered.slice(0, 750).map(r => `
    <tr>
      <td><div class="stack"><span class="tag">${esc(r.symbol)}</span><span class="small">${esc(r.source_label || "Signal")} · ${esc(r.engine)}</span></div></td>
      <td><div class="stack">${statusBadge(r.side, sideClass(r.side))}<span class="small">${r.operator_intervention ? (r.operator_intervention.action === 'MANUAL_CLOSE' ? 'Elle kapatıldı' : 'Stop elle değiştirildi') : esc(human(r.outcome || r.outcome_display))}</span>${r.operator_intervention ? '<span class="small warn">Manuel müdahale · değerlendirme dışı</span>' : r.evaluation_reason === 'EXECUTION_INCIDENT' ? '<span class="small warn">Teknik hata · değerlendirme dışı</span>' : ''}</div></td>
      <td><div class="stack"><span>${fmt(r.entry_price, 8)} → ${fmt(r.last_price, 8)}</span><span class="small">${esc(r.status || r.state)}</span></div></td>
      <td class="${clsNum(r.realized_pnl_usdt)}"><strong>${money(r.realized_pnl_usdt)}</strong><div class="small">${fmt(r.realized_r, 3)}R</div></td>
      <td class="bad"><div class="stack"><span>Kom. ${fmt(r.commission_usdt, 4)}</span><span class="small">Funding ${r.funding_data_status === 'NOT_RECONCILED' ? 'doğrulanmadı' : fmt(r.funding_fee_usdt, 4)}</span>${r.funding_reconciliation ? `<span class="small">${r.funding_data_status === 'RECONCILED_HISTORICAL' ? `Geçmiş kanıt başlangıcı: ${fmtDate(r.funding_reconciliation.evidence_origin_ms)} · kapsam: ${fmtDate(r.funding_reconciliation.covered_until_ms)}` : `Ölçüm: ${fmtDate(r.funding_reconciliation.asof_ms)}`} · kesinleşmiş değil</span>` : ''}</div></td>
      <td class="${clsNum(r.net_pnl_usdt ?? r.realized_pnl_usdt)}"><strong>${money(r.net_pnl_usdt ?? r.realized_pnl_usdt)}</strong>${r.net_pnl_basis === 'EXCLUDING_FUNDING' ? '<div class="small">Funding hariç</div>' : ''}${r.funding_reconciliation ? `<div class="small">Funding dahil (ölçüm): ${money(r.funding_reconciliation.net_including_funding_asof_usdt)}</div>` : ''}</td>
      <td><div class="stack">${r.post_risk_stabilization ? '<span class="tag ok small">Yeni (risk stabilize)</span>' : '<span class="tag small">Önceki</span>'}<span>${fmtDate(r.binance_closed_at || r.closed_at || r.updated_at)}</span><span class="small">UI ${fmtDate(r.v4_synced_at || r.synced_at)}</span></div></td>
      <td class="${(num(r.sync_delay_seconds) || 0) > 180 ? "bad" : (num(r.sync_delay_seconds) || 0) > 90 ? "warn" : "ok"}">${r.sync_delay_seconds == null ? "-" : `${fmt(r.sync_delay_seconds, 1)} sn`}</td>
    </tr>`).join("") : `<tr><td colspan="8" class="empty-state">${paged && !page ? "Kapanış verisi henüz alınamadı; sıfır işlem anlamına gelmez." : "Filtreye uygun kapanan işlem yok."}</td></tr>`;
}

async function refreshClosed(replace = false) {
  if (closedPage.controller && !replace) return;
  if (closedPage.controller) closedPage.controller.abort();
  const controller = new AbortController();
  const token = ++closedPage.token;
  closedPage.controller = controller;
  const timer = setTimeout(() => controller.abort(), 12000);
  const params = new URLSearchParams({scope: $("closedScope")?.value || "current",
    offset: String(closedPage.offset), limit: "50", q: $("closedSearch")?.value || "",
    engine: $("closedEngine")?.value || "", outcome: $("closedOutcome")?.value || "",
    side: $("closedSide")?.value || ""});
  try {
    const res = await fetch(`/api/closed-trades?${params}`, {cache: "no-store", signal: controller.signal});
    if (!res.ok) throw new Error(`kapanış API ${res.status}`);
    const payload = await res.json();
    if (token !== closedPage.token) return;
    if (payload.schema !== "v4_closed_page_v1") throw new Error("Kapanış veri sözleşmesi uyumsuz");
    closedPage.payload = payload;
    closedPage.error = null;
  } catch (err) {
    if (token !== closedPage.token) return;
    closedPage.error = err.name === "AbortError" ? "Bağlantı zaman aşımı" : err.message;
  } finally {
    clearTimeout(timer);
    if (token === closedPage.token) {
      closedPage.controller = null;
      if (SNAPSHOT) renderClosed(SNAPSHOT);
    }
  }
}

function markLiveStale(message) {
  liveError = message;
  const banner = $("connectionWarning");
  if (banner) { banner.hidden = false; banner.textContent = `CANLI VERİ GÜNCELLENEMİYOR · ${message} · ${lastLiveSuccessAt ? `Son başarılı okuma ${new Date(lastLiveSuccessAt).toLocaleTimeString()}; görünen rakamlar eski olabilir.` : "Canlı durum doğrulanamadı."}`; }
  setText("refreshPill", "BAĞLANTI HATASI · ESKİ VERİ");
  if ($("refreshPill")) $("refreshPill").className = "pill bad";
  setText("operatorHeadline", "Güncel pozisyon ve koruma durumu doğrulanamıyor");
  if ($("operatorDot")) $("operatorDot").className = "status-dot bad-bg";
  document.querySelectorAll(".close-position").forEach(button => { button.disabled = true; });
}

function renderPeriod(d) {
  const scope = $("closedScope")?.value || "current";
  const rows = scope === "current"
    ? (d.closed_trades || [])
    : scope === "current_excluded"
      ? (d.closed_trades_evaluation_excluded || [])
      : closedRowsForScope(d.closed_trades_all || []);
  const startValue = $("periodStart")?.value;
  const startMs = startValue ? new Date(startValue).getTime() : null;
  const selected = Number.isFinite(startMs)
    ? rows.filter(r => {
        const t = new Date(r.binance_closed_at || r.closed_at || r.updated_at || 0).getTime();
        return Number.isFinite(t) && t >= startMs;
      })
    : rows;
  setText("periodSourceInfo", `Kapsam: ${scope === "current" ? "Yeni motor - temiz örneklem" : scope === "current_excluded" ? "Yeni motor - değerlendirme dışı" : scope === "all" ? "arşiv - tüm kaynaklar" : `arşiv - ${scope}`} | seçilen tarih/saatten sonraki kapanışlar.`);
  const net = selected.reduce((acc, r) => acc + (num(r.net_pnl_usdt ?? r.realized_pnl_usdt) || 0), 0);
  const wins = selected.filter(r => (num(r.net_pnl_usdt ?? r.realized_pnl_usdt) || 0) > 0).length;
  const wr = selected.length ? (wins / selected.length) * 100 : null;
  const byOutcome = new Map();
  const byEngine = new Map();
  selected.forEach(r => {
    const outcome = r.outcome || r.outcome_display || "unknown";
    const engine = r.engine || "unknown";
    const pnl = num(r.net_pnl_usdt ?? r.realized_pnl_usdt) || 0;
    const out = byOutcome.get(outcome) || { count: 0, pnl: 0 };
    out.count += 1; out.pnl += pnl; byOutcome.set(outcome, out);
    const eng = byEngine.get(engine) || { total: 0, wins: 0, stop: 0, tp2: 0, pl: 0, pnl: 0 };
    eng.total += 1; eng.wins += pnl > 0 ? 1 : 0; eng.pnl += pnl;
    if (outcome === "stop") eng.stop += 1;
    if (outcome === "tp2") eng.tp2 += 1;
    if (String(outcome).includes("profit_lock")) eng.pl += 1;
    byEngine.set(engine, eng);
  });
  setHtml("periodCards", [
    card("Closed", selected.length, selected.length ? "blue" : "muted"),
    card("WR", wr == null ? "-" : `${fmt(wr, 2)}%`, clsNum((wr ?? 0) - 50)),
    card("Net", money(net), clsNum(net)),
    card("Start", startValue || "all", "muted"),
  ].join(""));
  setHtml("periodOutcomeRows", [...byOutcome.entries()].sort((a, b) => b[1].count - a[1].count).map(([name, row]) => `
    <tr><td>${esc(name)}</td><td>${row.count}</td><td>${selected.length ? fmt((row.count / selected.length) * 100, 2) : "-"}</td><td class="${clsNum(row.pnl)}">${money(row.pnl)}</td></tr>
  `).join("") || `<tr><td colspan="4">Kayit yok.</td></tr>`);
  setHtml("periodEngineRows", [...byEngine.entries()].sort((a, b) => b[1].total - a[1].total).map(([name, row]) => `
    <tr><td>${esc(name)}</td><td>${row.total}</td><td>${fmt((row.wins / row.total) * 100, 2)}</td><td>${row.stop}</td><td>${row.tp2}</td><td>${row.pl}</td><td class="${clsNum(row.pnl)}">${money(row.pnl)}</td></tr>
  `).join("") || `<tr><td colspan="7">Kayit yok.</td></tr>`);
}

function renderPerf(d) {
  const rows = d.engine_performance || [];
  $("perfRows").innerHTML = rows.length ? rows.map(r => `
    <tr><td>${esc(r.engine)}</td><td>${r.total}</td><td>${r.tp1}</td><td>${r.tp2}</td><td>${r.stop}</td><td>${r.be_stop}</td><td>${r.profit_lock ?? 0}</td><td>${r.expired}</td><td>${r.other ?? 0}</td>
    <td>${fmt(r.tp1_pct, 2)}</td><td>${fmt(r.tp2_pct, 2)}</td><td>${fmt(r.stop_pct, 2)}</td><td>${fmt(r.be_pct, 2)}</td><td>${fmt(r.profit_lock_pct, 2)}</td><td>${fmt(r.expectancy_pct, 4)}</td></tr>
  `).join("") : `<tr><td colspan="15">Filtreye uygun kapanan islem yok.</td></tr>`;
}

function render(d) {
  lastLiveSuccessAt = Date.now();
  liveError = null;
  if ($("connectionWarning")) $("connectionWarning").hidden = true;
  SNAPSHOT = d;
  renderCards(d);
  renderPositions(d);
  renderOrders(d);
  renderClosed(d);
}

async function getResearchOverview() {
  const res = await fetch(`/api/research/overview?_=${Date.now()}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`research ${res.status}`);
  return res.json();
}

async function getCpcOverview() {
  const res = await fetch(`/api/cpc/overview?_=${Date.now()}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`cpc ${res.status}`);
  return res.json();
}

function cpcStateClass(value) {
  const state = String(value || "").toUpperCase();
  if (["HEALTHY", "CANDIDATE", "PROTECTED_OPEN", "FILLED", "ACKNOWLEDGED", "ACCEPTED", "BATCH_COMPLETED", "ALLOCATION_READY"].includes(state)) return "ok";
  if (["UNAVAILABLE", "FAILED", "PROTECTION_FAILED", "OUTCOME_UNKNOWN"].some(item => state.includes(item))) return "bad";
  if (["NO_CANDIDATE", "WAIT", "INELIGIBLE", "BLOCKED", "REJECTED"].some(item => state.includes(item))) return "warn";
  return "muted";
}

function renderCpc(d) {
  const monitoring = d.monitoring || {};
  const service = d.service || {};
  const runtime = d.runtime || {};
  const portfolio = d.portfolio || {};
  const portfolioRuntime = portfolio.runtime || {};
  const journal = d.journal || {};
  const decision = monitoring.decision || {};
  const candidate = decision.candidate || runtime.candidate || {};
  const buildMs = service.last_rebuild_duration_ms;
  setText("cpcUpdatedAt", `Guncelleme: ${fmtDate(d.updated_at)} | snapshot ${age(monitoring.age_seconds)}`);
  setHtml("cpcCards", [
    card("Snapshot Service", service.health_state || "UNAVAILABLE", cpcStateClass(service.health_state)),
    card("Karar", decision.status || "UNAVAILABLE", cpcStateClass(decision.status)),
    card("Runtime", runtime.status || "WAIT", cpcStateClass(runtime.status)),
    card("Evren", monitoring.universe_count ?? "-", monitoring.universe_count ? "blue" : "muted"),
    card("Snapshot Yasi", age(monitoring.age_seconds), (num(monitoring.age_seconds) || 0) > 7200 ? "bad" : "ok"),
    card("Rebuild", buildMs == null ? "-" : `${fmt(buildMs / 1000, 2)}s`, "cyan"),
    card("Aday", candidate.symbol ? `${candidate.symbol} ${candidate.side || ""}` : "YOK", candidate.symbol ? "ok" : "muted"),
    card("Execute Son State", journal.latest_state || "OLAY YOK", cpcStateClass(journal.latest_state)),
  ].join(""));

  const correlation = portfolio.correlation || {};
  const allocationPortfolio = portfolioRuntime.portfolio || {};
  const accepted = portfolioRuntime.accepted || [];
  const rejected = portfolioRuntime.rejected || [];
  const runtimeResults = portfolioRuntime.results || [];
  const executionUniverseRejected = portfolioRuntime.execution_universe_rejected || [];
  const lastBatch = portfolioRuntime.last_batch || {};
  const visibleRuntimeResults = runtimeResults.length ? runtimeResults : (lastBatch.results || []);
  setHtml("cpcPortfolioCards", [
    card("V2 Havuz", portfolio.pool_status || "UNAVAILABLE", cpcStateClass(portfolio.pool_status)),
    card("Uygun Aday", portfolio.candidate_count ?? 0, (portfolio.candidate_count || 0) > 0 ? "ok" : "muted"),
    card("V2 Runtime", portfolioRuntime.status || "DISABLED", cpcStateClass(portfolioRuntime.status)),
    card("Dagitim Kabulu", accepted.length, accepted.length ? (portfolioRuntime.status === "STALE_POOL" ? "warn" : "ok") : "muted"),
    card("Son Batch", lastBatch.status || "YOK", cpcStateClass(lastBatch.status)),
    card("Pozisyon Sonrasi", allocationPortfolio.positions_after ?? "-", "blue"),
    card("Risk / Limit", allocationPortfolio.risk_usdt_after == null ? "-" : `${allocationPortfolio.risk_usdt_after} / ${allocationPortfolio.aggregate_cap_usdt ?? "-"}`, "cyan"),
    card("Korelasyon", `${correlation.pair_count ?? 0} pair / ${correlation.unavailable_pair_count ?? 0} eksik / ${correlation.context_symbol_count ?? 0} aktif`, (correlation.unavailable_pair_count || 0) ? "warn" : "ok"),
  ].join(""));

  setHtml("cpcPortfolioCandidateRows", (portfolio.candidates || []).map(row => `
    <tr>
      <td>${esc(row.pool_rank)}</td><td><span class="tag">${esc(row.symbol)}</span></td>
      <td>${esc(row.side)}</td><td>${fmt(row.selector_score, 4)}</td>
      <td class="mono-cell">${esc(row.candidate_id)}</td>
    </tr>
  `).join("") || `<tr><td colspan="5">Bu snapshot icin uygun V2 adayi yok.</td></tr>`);

  const allocationRows = [
    ...accepted.map(row => ({...row, ui_status: "ALLOCATION_ACCEPTED"})),
    ...rejected.map(row => ({...row, ui_status: "ALLOCATION_REJECTED"})),
    ...executionUniverseRejected.map(row => ({...row, ui_status: "EXECUTION_UNIVERSE_REJECTED"})),
    ...visibleRuntimeResults.map(row => ({...row, ui_status: row.status || "RESULT"})),
  ];
  setHtml("cpcPortfolioAllocationRows", allocationRows.map(row => `
    <tr>
      <td><span class="tag">${esc(row.symbol)}</span></td><td>${esc(row.side)}</td>
      <td class="${cpcStateClass(row.ui_status)}">${esc(row.ui_status)}</td>
      <td>${esc(row.risk_usdt)}</td>
      <td class="mono-cell">${esc(row.allocation_reason || row.reason || row.stage || (row.reasons || []).join(", ") || "-")}</td>
    </tr>
  `).join("") || `<tr><td colspan="5">Dagitim plani veya runtime sonucu henuz yok.</td></tr>`);

  const universe = monitoring.universe_count ?? "-";
  const featureRows = Object.entries(monitoring.feature_counts || {}).sort(([a], [b]) => a.localeCompare(b));
  setHtml("cpcFeatureRows", featureRows.map(([name, count]) => `
    <tr><td>${esc(name)}</td><td class="${count === monitoring.universe_count ? "ok" : "warn"}">${esc(count)}</td><td>${esc(universe)}</td></tr>
  `).join("") || `<tr><td colspan="3">Feature snapshot henuz yok.</td></tr>`);

  setHtml("cpcReasonRows", (monitoring.rejection_reason_counts || []).map(row => `
    <tr><td>${esc(row.reason)}</td><td>${esc(row.count)}</td></tr>
  `).join("") || `<tr><td colspan="2">Eleme nedeni yok.</td></tr>`);

  setHtml("cpcCandidateRows", (monitoring.least_blocked || []).map(row => {
    const metrics = row.metrics || {};
    return `<tr>
      <td><span class="tag">${esc(row.symbol)}</span></td>
      <td class="${cpcStateClass(row.status)}">${esc(row.status)}</td>
      <td>${esc(row.failed_gate_count)}</td>
      <td>${fmt(metrics.selector_score, 4)}</td>
      <td>${fmt(metrics.momentum_rank, 4)}</td>
      <td>${fmt(metrics.signed_taker ?? metrics.taker_flow_rank, 4)}</td>
      <td>${fmt(metrics.participation_unit_rank, 4)}</td>
      <td class="mono-cell">${esc((row.reasons || []).join(", ") || "-")}</td>
    </tr>`;
  }).join("") || `<tr><td colspan="8">Degerlendirilebilir sembol yok.</td></tr>`);

  const events = [...(journal.events || [])].reverse();
  setHtml("cpcJournalRows", events.map(event => {
    const payload = event.payload || {};
    const detail = Object.entries(payload)
      .filter(([key]) => key !== "symbol")
      .map(([key, value]) => `${key}=${value}`)
      .join(" | ") || "-";
    return `<tr>
      <td>${esc(event.sequence)}</td><td class="${cpcStateClass(event.state)}">${esc(event.state)}</td>
      <td class="mono-cell">${esc(event.execution_id)}</td><td>${esc(payload.symbol)}</td>
      <td class="mono-cell">${esc(detail)}</td>
    </tr>`;
  }).join("") || `<tr><td colspan="5">Execute olayi yok; dogal aday henuz zincire girmedi.</td></tr>`);
}

async function refreshCpc() {
  try {
    renderCpc(await getCpcOverview());
  } catch (err) {
    setText("cpcUpdatedAt", `CPC paneli okunamadi: ${err.message}`);
  }
}

function renderResearchCards(d) {
  const readiness = d.readiness || {};
  const bins = d.liquidation_bins_15m || {};
  const oi = d.oi_destruction || {};
  const stabilization = d.stabilization || {};
  const stabCounts = {};
  Object.values(stabilization.symbols || {}).forEach(rows => (rows || []).forEach(row => {
    const state = row.classification_state || "UNKNOWN";
    stabCounts[state] = (stabCounts[state] || 0) + 1;
  }));
  const stabSummary = Object.entries(stabCounts).map(([k, v]) => `${k}:${v}`).join(" / ") || "-";
  setHtml("researchCards", [
    card("Readiness", readiness.overall_status || "NOT_READY", readiness.overall_status === "READY" ? "ok" : "bad"),
    card("Readiness Yasi", age(readiness.age_seconds)),
    card("Liquidation Bins Yasi", age(bins.age_seconds)),
    card("OI Destruction Yasi", age(oi.age_seconds)),
    card("Stabilization Yasi", age(stabilization.age_seconds)),
    card("Stabilization Durumlari", stabSummary),
  ].join(""));
}

function renderResearchBinRows(d) {
  const bins = d.liquidation_bins_15m || {};
  const oi = d.oi_destruction || {};
  const stabilization = d.stabilization || {};
  const rows = [];
  Object.entries(bins.symbols || {}).forEach(([symbol, binRows]) => {
    const oiRows = (oi.symbols || {})[symbol] || [];
    const stabRows = (stabilization.symbols || {})[symbol] || [];
    (binRows || []).slice(-6).forEach(bin => {
      const oiRow = oiRows.find(r => r.bin_start_ms === bin.bin_start_ms);
      const stabRow = stabRows.find(r => r.bin_start_ms === bin.bin_start_ms);
      const tailRank = bin.tail_rank || {};
      rows.push(`<tr>
        <td>${esc(symbol)}</td>
        <td>${fmtDate(new Date(bin.bin_start_ms).toISOString())}</td>
        <td class="${bin.coverage_status === "COVERED" ? "ok" : "bad"}">${esc(bin.coverage_status)}</td>
        <td>${bin.sell_notional === null || bin.sell_notional === undefined ? "-" : fmt(bin.sell_notional, 2)}</td>
        <td>${bin.buy_notional === null || bin.buy_notional === undefined ? "-" : fmt(bin.buy_notional, 2)}</td>
        <td>${tailRank.sell_notional_percentile === null || tailRank.sell_notional_percentile === undefined ? "-" : fmt(tailRank.sell_notional_percentile * 100, 1)}</td>
        <td>${esc(tailRank.state)}</td>
        <td>${oiRow && oiRow.change_pct !== null && oiRow.change_pct !== undefined ? fmt(oiRow.change_pct, 3) : "-"}</td>
        <td>${esc(oiRow ? (oiRow.quality_codes || []).join(",") : "-")}</td>
        <td>${esc(stabRow ? stabRow.classification_state : "-")}</td>
        <td>${esc(stabRow ? stabRow.classification_reason : "-")}</td>
      </tr>`);
    });
  });
  setHtml("researchBinRows", rows.join("") || `<tr><td colspan="11">Research verisi yok (henuz uretilmedi).</td></tr>`);
}

function renderResearch(d) {
  setText("researchUpdatedAt", `Guncelleme: ${fmtDate(d.updated_at)}`);
  renderResearchCards(d);
  renderResearchBinRows(d);
}

async function refreshResearch() {
  try {
    renderResearch(await getResearchOverview());
  } catch (err) {
    setText("researchUpdatedAt", `Research paneli okunamadi: ${err.message}`);
  }
}

let snapshotRefreshing = false;
async function refresh() {
  if (snapshotRefreshing) return;
  snapshotRefreshing = true;
  try {
    render(await getSnapshot());
  } catch (err) {
    markLiveStale(err.name === "AbortError" ? "Bağlantı zaman aşımı" : err.message);
  } finally {
    snapshotRefreshing = false;
  }
}

let closedFilterTimer = null;
["closedSearch", "closedEngine", "closedOutcome", "closedSide", "closedSource", "closedScope"].forEach(id => {
  window.addEventListener("DOMContentLoaded", () => {
    const el = $(id);
    if (el) el.addEventListener("input", () => {
      if (SNAPSHOT?.transport?.history_included === false) {
        closedPage.offset = 0;
        if (id === "closedScope") {
          ["closedEngine", "closedOutcome", "closedSide"].forEach(key => { if ($(key)) $(key).value = ""; });
          closedPage.payload = null;
        }
        clearTimeout(closedFilterTimer);
        closedFilterTimer = setTimeout(() => refreshClosed(true), 250);
        return;
      }
      if (!SNAPSHOT) return;
      renderClosed(SNAPSHOT);
      if (id === "closedScope") renderPeriod(SNAPSHOT);
    });
  });
});
["periodStart"].forEach(id => {
  window.addEventListener("DOMContentLoaded", () => {
    const el = $(id);
    if (el) el.addEventListener("input", () => SNAPSHOT && renderPeriod(SNAPSHOT));
  });
});
window.addEventListener("DOMContentLoaded", () => {
  ["closedPrev", "closedNext"].forEach(id => $(id)?.addEventListener("click", () => {
    const page = closedPage.payload;
    if (!page) return;
    closedPage.offset = Math.max(0, page.offset + (id === "closedNext" ? page.limit : -page.limit));
    refreshClosed(true);
  }));
  refreshClosed();
  const nowBtn = $("periodNowBtn");
  const clearBtn = $("periodClearBtn");
  const input = $("periodStart");
  if (nowBtn && input) nowBtn.addEventListener("click", () => {
    input.value = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16);
    if (SNAPSHOT) renderPeriod(SNAPSHOT);
  });
  if (clearBtn && input) clearBtn.addEventListener("click", () => {
    input.value = "";
    if (SNAPSHOT) renderPeriod(SNAPSHOT);
  });
  document.addEventListener("click", event => {
    const btn = event.target.closest(".close-position");
    if (!btn) return;
    closePosition(btn.dataset.symbol);
  });
});

refresh();
setInterval(refresh, 2000);
setInterval(() => refreshClosed(), 10000);
setInterval(() => {
  if (lastLiveSuccessAt && Date.now() - lastLiveSuccessAt > 12000) markLiveStale(liveError || "Son başarılı canlı okuma 12 saniyeden eski");
}, 2000);
window.addEventListener("online", () => { refresh(); refreshClosed(true); });
window.addEventListener("offline", () => markLiveStale("İnternet bağlantısı yok"));

const SUCCESSOR_REASONS = {
  regime_direction_not_aligned: "Rejim işlem yönüyle uyumlu değil",
  regime_confidence_below_bound: "Rejim güveni eşiğin altında",
  movement_overextended: "Hareket fazla uzamış — geç giriş riski",
  insufficient_structural_room: "Hedefe kadar yapısal alan yetersiz",
  structure_not_ready: "Yapısal ölçüm hazır değil",
  causal_quote_volume_below_bound: "Hacim eşiğin altında",
  required_measurement_missing: "Gerekli ölçüm eksik",
  required_measurement_invalid: "Gerekli ölçüm geçersiz"
};
const successorTime = value => value == null ? "-" : fmtDate(new Date(value).toISOString());
const successorNumber = value => value == null ? "-" : fmt(value, 3);
function renderSuccessor(d) {
  const sweep = d.sweep || {}, capture = d.capture || {}, funding = d.funding || {};
  const counts = d.ledger?.counts || {};
  setText("successorUpdated", `Altyapı: ${d.health_state} · seçim: ${d.selection_state || "-"} · son karar ${successorTime(sweep.decision_time)} · UI ${fmtDate(d.updated_at)}`);
  setHtml("successorCards", [
    card("Kaynak", "ARAŞTIRMA ÖLÇÜMÜ — V4 yetkisinden ayrı", "warn"),
    card("Evren / taranan", `${sweep.current_universe_count ?? "-"} / ${sweep.history_eligible_symbol_count ?? "-"}`),
    card("Yön değerlendirmesi", sweep.evaluated_side_rows ?? "-"),
    card("Yapısal aday", sweep.shortlist_count ?? "-"),
    card("Ölçüm takibi — emir değil", sweep.measurement_watchlist?.length ?? sweep.shortlist_count ?? "-"),
    card("Elenen kontrol kayıtları", counts.rejected_controls ?? "-"),
    card("Dondurulmuş ölçüm", counts.snapshots ?? "-"),
    card("Kapalı / eksik sonuç", `${counts.closed ?? "-"} / ${counts.unavailable ?? "-"}`),
    card("Funding tamamlanan", counts.funding_labels ?? "-"),
    card("Tarama süresi", sweep.elapsed_seconds == null ? "-" : `${fmt(sweep.elapsed_seconds, 1)} sn`)
  ].join(""));
  setText("successorStatus", d.health_state !== "HEALTHY"
    ? "Eksik, eski veya bozuk kaynak var; aşağıdaki teşhise bakın. Boş değerler sıfır sonuç değildir."
    : `${sweep.shortlist_count === 0 ? "Sıfır yapısal aday; seçim başarısı doğrulanmış değil. " : ""}Ölçüm akışı: ${capture.health_state || "-"}. Elenen kontroller işlem sinyali değildir ve uygun aday sonuçlarıyla birleştirilmez. Bekleyen ölçüm: ${capture.pending_count ?? "-"} · Funding: ${funding.health_state || "-"}.`);
  setHtml("successorReasons", Object.entries(sweep.rejection_counts || {}).sort((a,b)=>b[1]-a[1]).map(([reason,count])=>
    `<tr><td>${esc(SUCCESSOR_REASONS[reason] || reason)}<div class="small">${esc(reason)}</div></td><td>${esc(count)}</td></tr>`).join("") || `<tr><td colspan="2">${d.sources?.sweep?.available ? "Son taramada eleme kaydı yok." : "Tarama kaynağı kullanılamıyor."}</td></tr>`);
  setHtml("successorCandidates", (sweep.measurement_watchlist || sweep.shortlist || []).map(row=>`<tr>
    <td>${esc(row.symbol)} / ${esc(row.side)}</td><td>${esc(row.regime?.direction)} / ${successorNumber(row.regime?.confidence)}</td>
    <td>${successorNumber(row.movement?.pre_entry_extension_r)}</td><td>${successorNumber(row.movement?.remaining_target_space_r)}</td>
    <td>${successorTime(row.decision_time)}</td><td>${row.measurement_cohort === "REJECTED_CONTROL" ? "ELENEN KONTROL — işlem uygun değil" : "UYGUN YAPISAL ÖLÇÜM — emir değil"}<div class="small">${esc((row.selection_rejection_reasons || []).join(", "))}</div></td></tr>`).join("") || `<tr><td colspan="6">${d.sources?.sweep?.available ? "Yapısal aday yok." : "Aday kaynağı kullanılamıyor."}</td></tr>`);
  setHtml("successorOutcomes", (d.ledger?.rows || []).map(row=>`<tr><td>${esc(row.symbol)} / ${esc(row.side)}</td>
    <td>${row.measurement_cohort === "REJECTED_CONTROL" ? "ELENEN KONTROL — sinyal değil · " : "Uygun ölçüm · "}${esc(row.status)} / ${esc(row.outcome || "-")}<div class="small">${esc((row.reason_codes || []).join(", "))}</div></td>
    <td>${successorNumber(row.estimated_net_r_ex_funding)}</td><td>${successorNumber(row.estimated_net_r_including_funding)}</td>
    <td>${esc(row.funding_status)}</td><td>${successorTime(row.decision_time)}</td></tr>`).join("") || `<tr><td colspan="6">${d.ledger?.available ? "Henüz dondurulmuş doğal ölçüm yok; kârlılık sonucu yok." : "Araştırma ledger'ı kullanılamıyor."}</td></tr>`);
  setHtml("successorSources", kv(Object.entries(d.sources || {}).map(([name,value])=>[name,`${value.available ? `Yaş ${age(value.age_seconds)}` : `Kullanılamıyor: ${value.reason}`} · ${value.path}`])));
  const diagnostics = [...(d.diagnostics || []), ...(capture.diagnostics || []), ...(funding.diagnostics || []), ...(sweep.worker_failures || [])];
  setText("successorDiagnostics", diagnostics.length ? JSON.stringify(diagnostics.slice(0, 24)) : "Teşhis: hata yok.");
}
const COVERAGE_LABELS = {
  WAIT_BREAKOUT: "Kırılım bekliyor", WAIT_RETEST: "Retest bekliyor",
  WAIT_GEOMETRY: "Giriş geometrisi uygun değil", WAIT_CONTEXT: "Bağlam bekliyor",
  UNAVAILABLE: "Değerlendirilemedi", INVALIDATED: "Yapı geçersiz",
  NOT_EVALUATED: "Henüz değerlendirilmedi", ENTRY_WINDOW_OBSERVED: "Yapısal pencere gözlendi",
  ENTRY_MARKET_WINDOW_OBSERVED: "Piyasa kontrolü geçti — emir değil",
  WAIT_MARKET_GEOMETRY: "Piyasa kontrolü geçmedi", EXPIRED: "Süre doldu",
  RESOURCE_DEFERRED: "Kaynak sırası bekledi", CURRENT_MARKET_EVALUATED: "Piyasa değerlendirildi",
  no_closed_5m_breakout: "Kapanmış 5m kırılımı yok", quote_volume_below_floor: "Hacim eşiğin altında",
  closed_back_inside_frozen_base: "Fiyat kırılım tabanına döndü",
  original_close_expired_or_superseded: "Orijinal mumun süresi doldu veya yeni mum geldi",
  current_cost_r_above_ceiling: "Tahmini maliyet yüksek",
  current_net_target_r_below_floor: "Masraf sonrası hedef yetersiz",
  current_remaining_target_space_insufficient: "Kalan hedef alanı yetersiz",
  current_entry_extension_above_ceiling: "Güncel fiyat kırılımdan fazla uzak",
  entry_extension_above_ceiling: "Giriş kırılımdan fazla uzak",
  insufficient_remaining_target_space: "Yapısal hedef alanı yetersiz",
  remaining_target_space_unavailable: "Hedef alanı ölçülemedi",
  old_breakout_not_a_current_entry: "Eski kırılım güncel giriş değil",
  closed_5m_structure_window: "Kapanmış 5m yapı penceresi",
  closed_5m_and_current_market_joined: "5m yapı ve aynı mumun piyasa verisi birleşti"
};
const coverageLabel = value => COVERAGE_LABELS[value] || value || "-";
const DEMO_ATTEMPT_REASONS = {
  demo_spread_above_existing_cap: "Demo alış–satış farkı sınırı aşıldı",
  demo_stream_fresh_post_plan_quote_unavailable: "Sinyal sonrası taze Demo fiyatı gelmedi",
  demo_quote_original_deadline_expired: "Orijinal sinyal süresi doldu",
  demo_rest_recovery_quote_not_fresh: "Yeni Demo okuması da yeterince taze değil",
  "demo_read_or_write_failed:ReadTimeout": "Demo okuma sorgusu zaman aşımına uğradı",
  "demo_read_or_write_failed:READ_DEADLINE_EXHAUSTED": "Okuma için kalan sinyal süresi tükendi",
  PROTECTED_OPEN: "Doldu — SL/TP borsadan doğrulandı", REJECTED: "Emir öncesi ret",
  PREPARATION_OR_DISPATCH_ERROR: "Hazırlık / gönderim hatası", PLAN_EXPIRED: "Sinyal süresi doldu"
};
const demoAttemptLabel = value => DEMO_ATTEMPT_REASONS[value] || value || "-";
let coveragePageOffset = 0, coverageSymbolFilter = "", coveragePageTotal = 0, coveragePageLimit = 50;
function moveCoveragePage(direction) {
  const lastPage = Math.max(0, Math.floor((coveragePageTotal-1)/coveragePageLimit)*coveragePageLimit);
  coveragePageOffset = Math.max(0, Math.min(lastPage, coveragePageOffset+direction*coveragePageLimit));
  refreshSuccessor();
}
function filterCoverageSymbols(value) {
  coverageSymbolFilter = String(value || "").trim().toUpperCase().slice(0,40);
  coveragePageOffset = 0;
  refreshSuccessor();
}
function renderCoverage(d) {
  const available = d.source_available === true, c = d.counters || {};
  const execution = d.demo_execution || {}, demoActive = execution.available && execution.orders_enabled && execution.state === "ACTIVE_DEMO";
  const demoStatus = execution.available ? execution.state : "DURUM OKUNAMIYOR";
  const demoDiagnostic = (execution.diagnostics || []).join(", ");
  successorExecutionView = execution;
  renderDemoAuthority();
  setText("successorUpdated", `${d.health_state} · kaynak yaşı ${available ? age(d.source_age_seconds) : "bilinmiyor"} · UI ${fmtDate(d.updated_at)}`);
  const count = key => available ? c[key] ?? 0 : "-";
  setHtml("successorCards", [card("V4 Demo", demoActive ? "EMİR TÜKETİCİSİ AKTİF" : demoStatus, demoActive ? "ok" : "warn"),
    card("Motor kapsamı / Public güncel / hazır bağlam", available ? `${d.symbol_count} / ${d.current_public_symbol_count ?? d.symbol_count} / ${d.context_ready_count}` : "-"),
    card("Son tur — değerlendirilen / veri eksik", available ? `${d.latest_evaluated_symbol_count ?? "-"} / ${d.latest_unavailable_symbol_count ?? "-"}` : "-"),
    card("Demo ön kontrol — uyumlu / uyumsuz / bilinmeyen", available ? `${d.demo_supported_symbol_count ?? "-"} / ${d.demo_unsupported_symbol_count ?? "-"} / ${d.symbol_count-(d.demo_supported_symbol_count || 0)-(d.demo_unsupported_symbol_count || 0)}` : "-"),
    card("Değerlendirilen 5m coin olayları", count("closed_work_evaluated")),
    card("Yapısal pencere — Long / Short", `${count("long_ENTRY_WINDOW_OBSERVED")} / ${count("short_ENTRY_WINDOW_OBSERVED")}`),
    card("Piyasa kontrolü geçti — Long / Short", `${count("market_long_ENTRY_MARKET_WINDOW_OBSERVED")} / ${count("market_short_ENTRY_MARKET_WINDOW_OBSERVED")}`),
    card("Yayımlanan tam plan", count("signal_plans_added")),
    card("V4 aday denemesi / doğrulanmış korumalı açılış", execution.available ? `${execution.counters?.attempted_candidates ?? "-"} / ${execution.counters?.verified_protected_opens ?? "-"}` : "-"),
    card("Piyasa işi — bekleyen / çalışan", available ? `${d.pending} / ${d.inflight}` : "-")].join(""));
  setText("successorStatus", available
    ? `Kaynak ${d.connected && d.subscription_acknowledged ? "bağlı" : "BAĞLI DEĞİL"} · başlangıç ${successorTime(d.started_at_ms)}. V4: ${demoStatus}${demoDiagnostic ? " · " + demoDiagnostic : ""} · açık/rezerve ${execution.active_reservations?.length ?? "-"} · son sonuç ${execution.latest_result?.symbol || ""} ${demoAttemptLabel(execution.latest_result?.status)} · ${demoAttemptLabel(execution.latest_result?.reason)}. Altyapı sağlığı strateji başarısı değildir.`
    : "Kaynak eksik, eski veya sözleşmesi geçersiz; bu değerler sıfır sonuç anlamına gelmez. Otomatik tekrar denenir.");
  setHtml("successorAttempts", (execution.recent_attempts || []).slice(0, 8).map(row => {
    const trace = row.preparation_trace || {}, q = trace.quote || {};
    const stages = (trace.stages || []).map(s => `${s.stage}: ${s.duration_ms} ms`).join(" · ");
    return `<tr><td>${esc(row.symbol)}<div class="small">${successorTime(row.finished_at_ms)}</div></td>
      <td>${esc(demoAttemptLabel(row.status))}<div class="small">${esc(demoAttemptLabel(row.reason))}</div></td>
      <td>${esc(stages || "Eski kayıtta aşama yok")}</td>
      <td>${esc(q.best_bid || "-")} / ${esc(q.best_ask || "-")}<div class="small">${q.spread_bp == null ? "Eski kayıtta spread yok" : `${esc(fmt(q.spread_bp, 2))} bp / sınır ${esc(q.spread_limit_bp)} bp`}</div></td>
      <td>${esc(q.transport || "-")}<div class="small">${q.age_ms == null ? "-" : `${esc(q.age_ms)} ms`}</div></td></tr>`;
  }).join("") || `<tr><td colspan="5">${execution.available ? "Henüz yeni aday sonucu yok." : "V4 sonuç kaynağı okunamıyor."}</td></tr>`);
  setHtml("successorReasons", Object.entries(d.latest_reason_counts || {}).sort((a,b)=>b[1]-a[1]).map(([reason,n])=>
    `<tr><td>${esc(coverageLabel(reason))}<div class="small">${esc(reason)}</div></td><td>${esc(n)}</td></tr>`).join("") || `<tr><td colspan="2">${available ? "Henüz neden kaydı yok." : "Kaynak kullanılamıyor."}</td></tr>`);
  const symbols = new Map();
  for (const row of d.rows || []) {
    if (!symbols.has(row.symbol)) symbols.set(row.symbol, {});
    symbols.get(row.symbol)[row.side] = row;
  }
  const state = r => `${esc(coverageLabel(r?.status))}<div class="small">${esc((r?.reason_codes || []).map(coverageLabel).join(", "))}</div>`;
  const page = d.row_page;
  if (page) {
    coveragePageOffset=page.offset; coveragePageLimit=page.limit; coveragePageTotal=page.total_symbols;
    setText("coveragePageStatus", `${Math.min(page.total_symbols,page.offset+1)}–${Math.min(page.total_symbols,page.offset+page.limit)} / ${page.total_symbols} coin`);
  } else setText("coveragePageStatus", "Kaynak kullanılamıyor");
  setHtml("successorCandidates", Array.from(symbols, ([symbol, sides])=> {
    const row = sides.long || sides.short;
    return `<tr><td>${esc(symbol)}</td><td>${state(sides.long)}</td><td>${state(sides.short)}</td><td>${esc(row.demo_compatibility || "UNKNOWN")}<div class="small">${esc((row.eligibility_reason_codes || []).map(coverageLabel).join(", "))}</div></td><td>${successorTime(row.close_time)}</td><td>${row.close_to_evaluation_ms == null ? "-" : `${fmt(row.close_to_evaluation_ms/1000, 2)} sn`}</td><td>${row.stale ? "ESKİ / BEKLİYOR" : "Son 5m"}</td></tr>`;
  }).join("") || '<tr><td colspan="7">Kaynak kullanılamıyor veya filtrede coin yok.</td></tr>');
  setHtml("successorOutcomes", (d.market_rows || []).map(row=>`<tr><td>${esc(row.symbol)} / ${esc(row.side)}</td>
    <td>${esc(coverageLabel(row.status))}<div class="small">${esc(row.reason_codes.map(coverageLabel).join(", "))}</div></td>
    <td>${successorTime(row.close_time)}<div class="small">${row.window_fresh ? "15 sn içinde — emir değil" : "GEÇMİŞ GÖZLEM — pencere kapalı"}${row.same_latest_close ? "" : " · önceki mum"}</div></td>
    <td>${row.entry == null ? "-" : fmt(row.entry, 8)} / ${row.stop == null ? "-" : fmt(row.stop, 8)} / ${row.target == null ? "-" : fmt(row.target, 8)}</td>
    <td>${successorNumber(row.extension_r)} / ${successorNumber(row.room_r)}</td>
    <td>${successorNumber(row.estimated_cost_r)} / ${successorNumber(row.estimated_net_target_r)}</td></tr>`).join("") || `<tr><td colspan="6">${available ? "Henüz piyasa gözlemi yok." : "Kaynak kullanılamıyor."}</td></tr>`);
  setHtml("successorSources", kv([["Kaynak", `entry_v2_coverage/${d.source_snapshot_path || "status.json"} (≤ 1 MiB)`],
    ["Üyelik", d.membership_sha256 || "-"], ["Kaynak zamanı", successorTime(d.generated_at_ms)],
    ["Hazır olmayan bağlamlar", (d.missing_context_symbols || []).join(", ") || (available ? "yok" : "bilinmiyor")],
    ["Yeni Public üyeleri — kapsam güncellemesi bekliyor", (d.unapproved_public_symbols || []).join(", ") || (available ? "yok" : "bilinmiyor")],
    ["Demo ön kontrol zamanı", `${successorTime(d.demo_compatibility_checked_at_ms)} · üyelik ön kontrolü, emir açma izni değil. Her adayda taze Demo kuralları/fiyatı yeniden doğrulanır.`],
    ["Kaynak yetkisi", "NONE · salt gözlem"], ["V4 Demo yetkisi", demoActive ? "Demo · 10 pozisyon / 100 USDT tavan / 5–20x" : "Yeni giriş kapalı veya tüketici verisi eski"],
    ["Demo fiyat akışı", execution.demo_quotes ? `${execution.demo_quotes.connected ? "Bağlı" : "KESİK"} · taze ${execution.demo_quotes.fresh_symbol_count}/${execution.demo_quotes.symbol_count} · tekrar bağlantı ${execution.demo_quotes.reconnects}` : "Okunamıyor"],
    ["Güvenli GET kurtarması", execution.demo_read_metrics ? `Okuma ${execution.demo_read_metrics.requests} · tekrar ${execution.demo_read_metrics.retries} · süre tükendi ${execution.demo_read_metrics.deadline_exhausted}` : "Eski süreçte ölçüm yok"],
    ["Sayaç sınırı", "Kaynak plan sayaçları kaynak başlangıcından; V4 deneme/korumalı açılış sayaçları tüketici başlangıcından. Kümülatif ekonomik sonuç değildir."],
    ["Yenileme", "5 saniye · UI ek Binance isteği yapmaz"]]));
  setText("successorDiagnostics", (d.diagnostics || []).length ? JSON.stringify(d.diagnostics) : "Teşhis: kaynak hatası yok.");
}
let successorRefreshing = false;
async function refreshSuccessor() {
  if (successorRefreshing) return;
  successorRefreshing = true;
  const controller = new AbortController(), timeout = setTimeout(()=>controller.abort(), 8000);
  try {
    const response = await fetch(`/api/cpc/coverage/overview?_=${Date.now()}&offset=${coveragePageOffset}&symbol=${encodeURIComponent(coverageSymbolFilter)}`, {cache:"no-store", signal:controller.signal});
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    renderCoverage(await response.json());
  } catch (error) {
    renderCoverage({health_state:"DEGRADED", source_available:false, updated_at:new Date().toISOString(), diagnostics:[error.message]});
  } finally { clearTimeout(timeout); successorRefreshing = false; }
}
refreshSuccessor();
setInterval(refreshSuccessor, 5000);

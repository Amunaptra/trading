const esc = (value) => String(value ?? "-").replace(/[&<>"']/g, (ch) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[ch]));
const fmt = (value, digits = 4) => {
  const number = Number(value);
  return Number.isFinite(number) ? number.toFixed(digits).replace(/\.?0+$/, "") : "-";
};
const when = (ms) => Number.isFinite(Number(ms)) ? new Date(Number(ms)).toLocaleString("tr-TR") : "-";
const age = (seconds) => Number.isFinite(Number(seconds)) ? `${Math.round(Number(seconds))} sn` : "-";
const metric = (row, name, digits = 4) => {
  const item = row?.[name] || {};
  return `<span class="stack"><b>${esc(fmt(item.value, digits))}</b><span class="small">${esc(item.quality)}</span></span>`;
};
const card = (label, value, tone = "") => `<article class="card"><div class="label">${esc(label)}</div><div class="value ${esc(tone)}">${esc(value)}</div></article>`;
const paths = (data) => [
  ["Son durum", data.latest_path], ["Sağlık", data.status_path], ["Tarihçe", data.ledger_path],
].map(([key, value]) => `<div>${esc(key)}</div><div class="mono-cell">${esc(value)}</div>`).join("");

const fetchJson = async (url) => {
  const response = await fetch(`${url}?_=${Date.now()}`, {cache: "no-store"});
  if (!response.ok) throw new Error(`${url} ${response.status}`);
  return response.json();
};

const componentScore = (row, name) => {
  const value = Number(row?.components?.[name]?.score);
  return Number.isFinite(value) ? value.toFixed(2) : "-";
};

const explosionTone = (state) => {
  if (state === "FRESH") return "ok";
  if (state === "EXTENDED") return "warn";
  if (state === "MATURE") return "bad";
  return "";
};

function renderExplosion(data) {
  const job = data?.job || {};
  const latest = data?.latest || {};
  const counts = latest.counts || {};
  const exchange = job.exchange || {};
  const duration = Number(job.duration_ms);
  const state = job.effective_state || job.health_state || (job.available ? "UNKNOWN" : "UNAVAILABLE");
  document.getElementById("explosionUpdated").textContent =
    `Güncelleme ${when(job.updated_at_ms)} · yaş ${age(job.age_seconds)}`;
  document.getElementById("explosionCards").innerHTML = [
    card("İş Sağlığı", state, state === "HEALTHY" ? "ok" : state === "STALE" ? "bad" : "warn"),
    card("Evren / Ölçülen", `${job.universe_count ?? "-"} / ${job.evaluated ?? "-"}`),
    card("Tetiklenen", job.triggered ?? counts.triggered ?? "-", "warn"),
    card("Değerlendirilemeyen", job.unavailable ?? "-", Number(job.unavailable) ? "warn" : ""),
    card("Çalışma Süresi", Number.isFinite(duration) ? `${(duration / 1000).toFixed(1)} sn` : "-"),
    card("Execute Yetkisi", data.execution_authority || "NONE", data.execution_authority === "NONE" ? "ok" : "bad"),
  ].join("");

  const rows = (latest.top_signals || []).map((row) => {
    const risk = row.late_entry_risk || "-";
    const components = [
      `Vol ${componentScore(row, "volume_acceleration")}`,
      `Fiyat ${componentScore(row, "price_impulse")}`,
      `Taker ${componentScore(row, "taker_flow_acceleration")}`,
      `OI ${componentScore(row, "oi_acceleration")}`,
      `Sıkışma ${componentScore(row, "compression_breakout")}`,
    ].join(" · ");
    const normalLiquidity = Number(row.median_daily_quote_30d);
    const currentLiquidity = Number(row.rolling_1h_quote);
    const liquidity = `<span class="stack"><b>30g ${esc(Number.isFinite(normalLiquidity) ? fmt(normalLiquidity / 1_000_000, 1) + "M" : "-")}</b><span class="small">1s ${esc(Number.isFinite(currentLiquidity) ? fmt(currentLiquidity / 1_000_000, 1) + "M" : "-")} · ayrışma ${row.liquidity_divergence ? "evet" : "hayır"}</span></span>`;
    const compatibility = `<span class="stack"><b>Public ${esc(row.public_exchange_state || "-")}</b><span class="small">Demo ${esc(row.demo_compat_state || "-")}</span></span>`;
    return `<tr><td><b>${esc(row.symbol)}</b><div class="small mono-cell">${esc(row.observation_id)}</div></td><td>${esc(row.direction)}</td><td><span class="stack"><b class="warn">${esc(fmt(row.total_score, 3))}</b><span class="small">${esc(row.trigger_status || "-")} · gözlem</span></span></td><td><span class="stack"><b class="${explosionTone(risk)}">${esc(risk)}</b><span class="small">uzama ${esc(fmt(row.extension_atr, 2))} ATR · 60dk ${esc(fmt(row.run_up_60m_atr, 2))} ATR</span></span></td><td><span class="small">${esc(components)}</span></td><td>${liquidity}</td><td>${compatibility}</td></tr>`;
  }).join("");
  document.getElementById("explosionRows").innerHTML = rows ||
    '<tr><td class="empty-state" colspan="7">Henüz tetiklenen araştırma gözlemi yok.</td></tr>';

  const notes = [];
  if (!job.available) notes.push(`iş durumu okunamadı: ${job.reason || "bilinmiyor"}`);
  if (job.stale) notes.push("telemetri bayat");
  if (exchange.demo_compat_error) notes.push(`Demo uyumu: ${exchange.demo_compat_error}`);
  if (Array.isArray(job.errors) && job.errors.length) notes.push(`hata: ${job.errors.join("; ")}`);
  const notice = document.getElementById("explosionNotice");
  notice.textContent = notes.length
    ? `Araştırma telemetrisi uyarısı — ${notes.join(" · ")}. Tetikler işlem sinyali değildir.`
    : "Buradaki TETİKLENDİ durumu bir işlem sinyali veya execute izni değildir. FRESH / EXTENDED / MATURE yalnız geç giriş riskini anlatır.";
  notice.classList.toggle("bad", !job.available || job.stale || Boolean(job.errors?.length));
}

const pct = (value) => Number.isFinite(Number(value)) && value !== null ? `${(Number(value) * 100).toFixed(1)}%` : "-";
const minutes = (ms) => Number.isFinite(Number(ms)) && ms !== null ? `${(Number(ms) / 60000).toFixed(1)} dk` : "-";
const num = (value, digits = 2) => (value === null || value === undefined) ? "-" : fmt(value, digits);
const whenOrDash = (ms) => (ms === null || ms === undefined) ? "-" : when(ms);
const rateText = (bucket) => {
  const n = Number(bucket?.observed_decided_n);
  const interval = Array.isArray(bucket?.observed_target_first_wilson95)
    ? ` · %95 ${pct(bucket.observed_target_first_wilson95[0])}–${pct(bucket.observed_target_first_wilson95[1])}` : "";
  return n > 0 ? `${pct(bucket.observed_target_first_rate)} (n=${n})${interval}` : "- (örnek yok)";
};
const OBS_TARGET = "OBSERVED_TARGET_FIRST_AFTER_PREFIX";
const OBS_STOP = "OBSERVED_STOP_FIRST_AFTER_PREFIX";
const OBS_NEITHER = "OBSERVED_NEITHER_THROUGH_LAST_FULL_BAR";
const statusTone = (status) => {
  if (status === OBS_TARGET) return "ok";
  if (status === OBS_STOP) return "bad";
  if (status === "AMBIGUOUS_SAME_BAR" || status === "OPEN_OVERDUE") return "warn";
  return "";
};

function breakdownRow(label, bucket) {
  const b = bucket || {};
  return `<tr><td><b>${esc(label)}</b></td><td>${esc(b.hypotheses ?? 0)}</td><td>${esc(b.path_observed ?? 0)}</td>`
    + `<td class="ok">${esc(b[OBS_TARGET] ?? 0)}</td><td class="bad">${esc(b[OBS_STOP] ?? 0)}</td>`
    + `<td class="warn">${esc(b.AMBIGUOUS_SAME_BAR ?? 0)}</td>`
    + `<td>${esc(b.OPEN ?? 0)} / ${esc(b[OBS_NEITHER] ?? 0)}</td><td>${esc(b.unavailable ?? 0)}</td>`
    + `<td>${esc(rateText(b))}</td></tr>`;
}

function renderTargets(data) {
  const job = data?.job || {};
  const eligible = data?.cohorts?.ELIGIBLE || {};
  const inel = data?.cohorts?.INELIGIBLE || {};
  const total = eligible.total || {};
  const geometry = data?.geometry || {};
  const state = job.effective_state || (data?.available ? "UNKNOWN" : "UNAVAILABLE");
  document.getElementById("targetUpdated").textContent =
    `Güncelleme ${whenOrDash(data?.updated_at_ms)} · yaş ${age(data?.age_seconds)} · pencere ${data?.window_days ?? "-"} gün`;
  document.getElementById("targetCards").innerHTML = [
    card("İş Sağlığı", state, state === "HEALTHY" ? "ok" : state === "STALE" ? "bad" : "warn"),
    card("Episode (uygun)", eligible.episodes ?? "-"),
    card("Eklenen Tetik", eligible.attached_triggers ?? "-"),
    card("Giriş bekleyen (yeniden deneme)", eligible.pending_entry ?? "-", Number(eligible.pending_entry) ? "warn" : ""),
    card("Yolu gözlenen", total.path_observed ?? "-"),
    card("Gözlenen hedef önce (ön-kör sonrası)", total[OBS_TARGET] ?? "-", "ok"),
    card("Gözlenen stop önce (ön-kör sonrası)", total[OBS_STOP] ?? "-", "bad"),
    card("Belirsiz (aynı mum)", total.AMBIGUOUS_SAME_BAR ?? "-", "warn"),
    card("Açık / Son tam muma kadar gözlenen ikisi de değil", `${total.OPEN ?? "-"} / ${total[OBS_NEITHER] ?? "-"}`),
    card("Kullanılamayan", total.unavailable ?? "-", Number(total.unavailable) ? "warn" : ""),
    card("Gözlenen yolda hedef-önce oranı", rateText(total)),
  ].join("");
  document.getElementById("targetGeometry").textContent =
    `Geometri ${geometry.version || "-"}: giriş ${geometry.entry_basis || "-"} · stop ${fmt(geometry.stop_r, 2)}R · hedef ${fmt(geometry.target_r, 2)}R `
    + `(R = ${fmt(geometry.risk_atr_multiple, 2)} × önceki ATR) · en fazla ${minutes(geometry.horizon_ms)} · yol: ${geometry.path_bars || "-"} · `
    + `sessizlik sıfırlaması ${minutes(data?.episode?.quiet_reset_ms)}. Sonuçlar YALNIZ gözlenen tam 1 dk mumlarına bağlıdır: girişi içeren kısmi dakika (ön kör bölge, ≤60 sn) `
    + `ve ufuktaki son kısmi dakika (arka kör bölge) gözlenmez; hiçbir durum mutlak ilk-vuruş değildir. `
    + `Oran = ${OBS_TARGET} / (${OBS_TARGET} + ${OBS_STOP}); belirsiz ve açık işlemler dışarıda tutulur.`;

  const groups = eligible.by_direction || {};
  const risks = eligible.by_late_entry_risk || {};
  document.getElementById("targetBreakdown").innerHTML = [
    breakdownRow("Tümü", total),
    breakdownRow("Long", groups.long), breakdownRow("Short", groups.short),
    breakdownRow("FRESH", risks.FRESH), breakdownRow("EXTENDED", risks.EXTENDED),
    breakdownRow("MATURE", risks.MATURE), breakdownRow("Bilinmiyor", risks.UNKNOWN),
  ].join("");
  const it = inel.total || {};
  document.getElementById("targetIneligible").textContent =
    `Uygun OLMAYAN tetikler ayrı ölçülür ve yukarıdaki sayılara katılmaz — episode ${inel.episodes ?? "-"}, eklenen ${inel.attached_triggers ?? "-"}, `
    + `giriş bekleyen ${inel.pending_entry ?? "-"}, yolu gözlenen ${it.path_observed ?? "-"}, gözlenen hedef önce ${it[OBS_TARGET] ?? "-"}, gözlenen stop önce ${it[OBS_STOP] ?? "-"}, belirsiz ${it.AMBIGUOUS_SAME_BAR ?? "-"}, `
    + `açık ${it.OPEN ?? "-"}, kullanılamayan ${it.unavailable ?? "-"}, gözlenen yolda hedef-önce oranı ${rateText(it)}.`;

  const rows = (data?.recent || []).map((row) => {
    const status = row.status || "-";
    const blind = (row.blind_prefix_ms === null || row.blind_prefix_ms === undefined) ? ""
      : ` · kör ön ${(Number(row.blind_prefix_ms) / 1000).toFixed(0)} sn / arka ${(Number(row.blind_suffix_ms) / 1000).toFixed(0)} sn`;
    const hit = row.first_observed_hit_bar_close_ms
      ? `${when(row.first_observed_hit_bar_close_ms)} · ≤${minutes(row.observed_hit_offset_ms_max)}${blind}` : `${row.reason || "-"}${blind}`;
    const marks = Object.entries(row.checkpoints || {}).map(([label, cp]) => {
      const value = cp.realized_r ?? cp.mark_r;
      return `${label}: ${cp.state === "OPEN" ? "açık " : `${cp.state || "-"} `}${value === null || value === undefined ? "" : fmt(value, 2) + "R"}`;
    }).join(" · ");
    const dash = "-";
    return `<tr><td><b>${esc(row.symbol)}</b><div class="small mono-cell">${esc(row.hypothesis_id)}</div></td>`
      + `<td><span class="stack"><b>${esc(row.direction)}</b><span class="small">${esc(row.cohort)} · ${esc(row.late_entry_risk || dash)} · ${esc(row.triggers_in_episode ?? dash)} tetik</span></span></td>`
      + `<td><span class="stack"><b>${esc(num(row.entry_price, 6))}</b><span class="small">${esc(row.entry_side_basis || dash)} · ${esc(whenOrDash(row.entry_time_ms))}</span></span></td>`
      + `<td>${esc(num(row.stop_price, 6))}</td><td>${esc(num(row.target_price, 6))}</td>`
      + `<td><span class="stack"><b class="${statusTone(status)}">${esc(status)}</b><span class="small">${esc(hit)}</span></span></td>`
      + `<td>${esc(num(row.mfe_r))} / ${esc(num(row.mae_r))}</td><td><span class="small">${esc(marks || dash)}</span></td></tr>`;
  }).join("");
  document.getElementById("targetRows").innerHTML = rows ||
    '<tr><td class="empty-state" colspan="8">Henüz dondurulmuş hedef hipotezi yok.</td></tr>';

  const notes = [];
  if (!data?.available) notes.push(`veri okunamadı: ${data?.reason || "bilinmiyor"}`);
  if (data?.stale) notes.push("telemetri bayat");
  if (Array.isArray(job.degraded_reasons) && job.degraded_reasons.length) notes.push(`uyarı: ${job.degraded_reasons.join("; ")}`);
  const fetchErrors = job.tracking?.fetch_errors || {};
  if (Object.keys(fetchErrors).length) notes.push(`yol verisi hataları: ${Object.entries(fetchErrors).map(([k, v]) => `${k}×${v}`).join(", ")}`);
  const notice = document.getElementById("targetNotice");
  const base = "Araştırma amaçlıdır, brüttür (ücret, kayma ve funding yok) ve işlem sinyali değildir. 1 ATR = 1R yalnız deneysel bir vekildir; canlı CPC yapısal stopu değildir. "
    + "Durumlar gözlenen tam 1 dk mumlarına bağlıdır; giriş dakikası ve ufuk sonu kısmi dakika gözlenmez (mutlak ilk-vuruş iddiası yoktur).";
  notice.textContent = notes.length ? `${base} Durum: ${notes.join(" · ")}.` : base;
  notice.classList.toggle("bad", !data?.available || Boolean(data?.stale) || state === "DEGRADED");
}

const v2RoleLabel = (role) => ({
  FRESH_DETECTION_COST_VIABLE: "FRESH · tespit · maliyet uygun",
  FRESH_DETECTION_COST_INELIGIBLE: "FRESH · tespit · maliyet yetersiz",
  EXTENDED_CONFIRMATION_COST_VIABLE: "EXTENDED · doğrulama · maliyet uygun",
  EXTENDED_CONFIRMATION_COST_INELIGIBLE: "EXTENDED · doğrulama · maliyet yetersiz",
  MATURE_NEGATIVE_CONTROL: "MATURE · negatif kontrol",
  UNKNOWN_CONTROL: "Bilinmeyen · kontrol",
}[role] || role);
const v2Tone = (role) => role.startsWith("FRESH_") ? "ok" : role.startsWith("MATURE_") ? "bad" : "warn";

function renderV2Cohort(data) {
  const contract = data?.experiment_contract || {};
  const counts = data?.source_counts || {};
  const state = data?.effective_state || data?.health_state || (data?.available ? "UNKNOWN" : "UNAVAILABLE");
  const forward = data?.cohorts?.FORWARD_FROZEN || {};
  const forwardRoles = Object.values(forward);
  const forwardHypotheses = forwardRoles.reduce((sum, role) => sum + Number(role?.all?.hypotheses || 0), 0);
  const forwardDecided = forwardRoles.reduce((sum, role) => sum + Number(role?.all?.decided || 0), 0);
  document.getElementById("v2Updated").textContent =
    `Güncelleme ${whenOrDash(data?.updated_at_ms)} · yaş ${age(data?.age_seconds)} · aktivasyon ${whenOrDash(data?.activation_cutoff_ms)}`;
  document.getElementById("v2Cards").innerHTML = [
    card("Sağlık", state, state === "HEALTHY" ? "ok" : state === "STALE" ? "bad" : "warn"),
    card("Okunan / Uygun / Pencere", `${counts.read ?? "-"} / ${counts.eligible ?? "-"} / ${counts.window ?? "-"}`),
    card("Forward hipotez", forwardHypotheses),
    card("Forward karar", forwardDecided),
    card("Minimum risk", contract.minimum_risk_bps == null ? "-" : `${fmt(contract.minimum_risk_bps, 1)} bp`),
    card("Maliyet stresi", contract.cost_stress_total_bps == null ? "-" : `${fmt(contract.cost_stress_total_bps, 1)} bp`),
    card("Ek Binance isteği", data?.additional_exchange_requests ?? 0, Number(data?.additional_exchange_requests) === 0 ? "ok" : "bad"),
    card("Execute yetkisi", data?.execution_authority || "NONE", data?.execution_authority === "NONE" ? "ok" : "bad"),
  ].join("");

  const rows = [];
  for (const scope of ["FORWARD_FROZEN", "HISTORICAL_DIAGNOSTIC"]) {
    const roles = data?.cohorts?.[scope] || {};
    for (const role of ["FRESH_DETECTION_COST_VIABLE", "FRESH_DETECTION_COST_INELIGIBLE", "EXTENDED_CONFIRMATION_COST_VIABLE", "EXTENDED_CONFIRMATION_COST_INELIGIBLE", "MATURE_NEGATIVE_CONTROL", "UNKNOWN_CONTROL"]) {
      for (const direction of ["all", "long", "short"]) {
        const bucket = roles?.[role]?.[direction];
        if (!bucket) continue;
        const decided = Number(bucket.decided || 0);
        rows.push(`<tr><td>${esc(scope === "FORWARD_FROZEN" ? "Forward (dondurulmuş)" : "Tarihsel (tanı)")}</td>`
          + `<td><b class="${v2Tone(role)}">${esc(v2RoleLabel(role))}</b></td><td>${esc(direction)}</td>`
          + `<td>${esc(bucket.hypotheses ?? 0)}</td><td>${esc(bucket.decided ?? 0)}</td>`
          + `<td><span class="ok">${esc(bucket.target_first ?? 0)}</span> / <span class="bad">${esc(bucket.stop_first ?? 0)}</span></td>`
          + `<td>${esc(decided > 0 ? pct(bucket.target_first_rate) : "-")}</td>`
          + `<td>${esc(decided > 0 ? num(bucket.gross_expectancy_r, 4) : "-")}</td>`
          + `<td>${esc(Number(bucket.cost_ready_n || 0) > 0 ? num(bucket.cost_stress_expectancy_r, 4) : "-")}</td>`
          + `<td>${esc(bucket.decision_boundaries ?? 0)}</td></tr>`);
      }
    }
  }
  document.getElementById("v2Rows").innerHTML = rows.join("") ||
    '<tr><td class="empty-state" colspan="10">Henüz V2 kohort kaydı yok.</td></tr>';

  const notes = [
    "FRESH yalnız tespit kohortudur",
    "EXTENDED yalnız doğrulama kanıtıdır",
    "MATURE negatif kontroldür ve plan kararına katılmaz",
    "tarihsel satırlar yalnız tanı amaçlıdır; forward satırlar aktivasyondan itibaren dondurulmuştur",
    "FRESH→doğrulama nedensel giriş geçişi iddia edilmez",
    `ek Binance isteği ${data?.additional_exchange_requests ?? 0}`,
  ];
  if (!data?.available) notes.unshift(`veri okunamadı: ${data?.reason || "bilinmiyor"}`);
  if (data?.stale) notes.unshift("telemetri bayat");
  const notice = document.getElementById("v2Notice");
  notice.textContent = `${notes.join(" · ")}. Execute yetkisi yoktur.`;
  notice.classList.toggle("bad", !data?.available || Boolean(data?.stale));
}

// ADR-CPC-EXPLOSION-V2-EXPERIMENT-MATRIX-007. Reads a separate bounded API
// (/api/cpc/explosion/v2/experiments) and never touches the existing V2 cohort
// panel's data or DOM elements above.
const V2_EXP_GATED_ROLES = ["FRESH", "EXTENDED"];
const V2_EXP_GATED_DIRECTIONS = ["long", "short"];
const v2ExpIsGatedSlice = (scope, role, direction) =>
  scope === "FORWARD_FROZEN" && V2_EXP_GATED_ROLES.includes(role) && V2_EXP_GATED_DIRECTIONS.includes(direction);
const v2ExpGateLabel = (passes) => passes === true ? "WINNER" : passes === false ? "NO_WINNER" : "-";
const v2ExpGateTone = (passes) => passes === true ? "ok" : passes === false ? "bad" : "";

function renderV2Experiments(data) {
  const ids = data?.experiment_ids || [];
  const candidates = data?.candidates || {};

  document.getElementById("v2ExpUpdated").textContent =
    `Index ${data?.index_effective_state || "-"} · güncelleme ${when(data?.index_updated_at_ms)} · yaş ${age(data?.index_age_seconds)}`;

  const summaryRows = ids.map((id) => {
    const candidate = candidates[id] || {};
    const params = candidate.params || {};
    const overall = candidate.overall_state;
    return `<tr><td><b>${esc(id)}</b></td>`
      + `<td>${esc(fmt(params.minimum_risk_bps, 1))} bp</td>`
      + `<td>${esc(fmt(params.cost_stress_total_bps, 1))} bp</td>`
      + `<td>${esc(when(candidate.activation_cutoff_ms))}</td>`
      + `<td>${esc(candidate.effective_state || "-")}</td>`
      + `<td><b class="${overall === "WINNER" ? "ok" : "warn"}">${esc(overall || "-")}</b></td></tr>`;
  }).join("");
  document.getElementById("v2ExpSummaryRows").innerHTML = summaryRows ||
    '<tr><td class="empty-state" colspan="6">Deney adayı yok.</td></tr>';

  const gateRows = [];
  const diagnosticRows = [];
  for (const id of ids) {
    const candidate = candidates[id] || {};
    const cohorts = candidate.cohorts || {};
    for (const scope of ["FORWARD_FROZEN", "HISTORICAL_DIAGNOSTIC"]) {
      const roles = cohorts[scope] || {};
      for (const role of Object.keys(roles)) {
        for (const direction of Object.keys(roles[role] || {})) {
          const bucket = roles[role][direction] || {};
          const gate = bucket.gates || {};
          if (v2ExpIsGatedSlice(scope, role, direction)) {
            const ci = gate.cost_stress_cluster_bootstrap95;
            const ciText = Array.isArray(ci) && ci.length === 2 ? `[${fmt(ci[0], 3)}, ${fmt(ci[1], 3)}]` : "-";
            gateRows.push(`<tr><td><b>${esc(id)}</b></td><td>${esc(role)}</td><td>${esc(direction)}</td>`
              + `<td>${esc(gate.cost_ready_decision_boundaries ?? "-")}</td>`
              + `<td>${esc(fmt(gate.forward_span_hours, 1))}</td>`
              + `<td>${esc(fmt(gate.cost_stress_expectancy_r, 4))}</td>`
              + `<td>${esc(ciText)}</td>`
              + `<td>${esc(gate.negative_blocks ?? "-")}</td>`
              + `<td><b class="${v2ExpGateTone(gate.passes_gates)}">${esc(v2ExpGateLabel(gate.passes_gates))}</b>`
              + `<div class="small">${esc((gate.reasons || []).join(", ") || "-")}</div></td></tr>`);
          } else {
            diagnosticRows.push(`<tr><td><b>${esc(id)}</b></td>`
              + `<td>${esc(scope === "FORWARD_FROZEN" ? "Forward" : "Tarihsel")}</td>`
              + `<td>${esc(role)}</td><td>${esc(direction)}</td>`
              + `<td>${esc(bucket.decided ?? 0)}</td>`
              + `<td>${esc(bucket.gross_expectancy_r != null ? fmt(bucket.gross_expectancy_r, 4) : "-")}</td>`
              + `<td>${esc(gate.eligibility || "DIAGNOSTIC_ONLY")}</td></tr>`);
          }
        }
      }
    }
  }
  document.getElementById("v2ExpGateRows").innerHTML = gateRows.join("") ||
    '<tr><td class="empty-state" colspan="9">Forward dondurulmuş kapı sonucu yok.</td></tr>';
  document.getElementById("v2ExpDiagnosticRows").innerHTML = diagnosticRows.join("") ||
    '<tr><td class="empty-state" colspan="7">Tanı satırı yok.</td></tr>';

  const notes = [
    "yalnız FORWARD_FROZEN FRESH/EXTENDED x long/short kapı sonucu üretir",
    "tarihsel satırlar ve MATURE/havuz her zaman yalnız tanıdır, asla kazanan değildir",
    "aday listesi sabittir (ADR-007); yeni aday yeni manifest sürümü gerektirir",
  ];
  if (!data?.index_available) notes.unshift(`index okunamadı: ${data?.index_reason || "bilinmiyor"}`);
  if (data?.index_stale) notes.unshift("index bayat");
  const notice = document.getElementById("v2ExpNotice");
  notice.textContent = `${notes.join(" · ")}. Execute yetkisi yoktur.`;
  notice.classList.toggle("bad", !data?.index_available || Boolean(data?.index_stale));
}

async function refresh() {
  const [explosionResult, targetResult, v2Result, v2ExpResult] = await Promise.allSettled([
    fetchJson("/api/cpc/explosion"),
    fetchJson("/api/cpc/explosion/targets"),
    fetchJson("/api/cpc/explosion/v2"),
    fetchJson("/api/cpc/explosion/v2/experiments"),
  ]);
  const health = [];
  if (explosionResult.status === "fulfilled") {
    renderExplosion(explosionResult.value);
    health.push(`Patlama ${explosionResult.value?.job?.effective_state || "-"}`);
  } else {
    health.push(`Patlama hata: ${explosionResult.reason.message}`);
    document.getElementById("explosionRows").innerHTML = '<tr><td class="empty-state" colspan="7">Patlama telemetrisi okunamadı.</td></tr>';
  }
  if (targetResult.status === "fulfilled") {
    renderTargets(targetResult.value);
    health.push(`Hedef yolu ${targetResult.value?.job?.effective_state || "-"}`);
  } else {
    health.push(`Hedef yolu hata: ${targetResult.reason.message}`);
    document.getElementById("targetRows").innerHTML = '<tr><td class="empty-state" colspan="8">Hedef yolu telemetrisi okunamadı.</td></tr>';
  }
  if (v2Result.status === "fulfilled") {
    renderV2Cohort(v2Result.value);
    health.push(`V2 ${v2Result.value?.effective_state || "-"}`);
  } else {
    health.push(`V2 hata: ${v2Result.reason.message}`);
    document.getElementById("v2Rows").innerHTML = '<tr><td class="empty-state" colspan="10">V2 kohort telemetrisi okunamadı.</td></tr>';
  }
  if (v2ExpResult.status === "fulfilled") {
    renderV2Experiments(v2ExpResult.value);
    health.push(`V2 Deney ${v2ExpResult.value?.index_effective_state || "-"}`);
  } else {
    health.push(`V2 Deney hata: ${v2ExpResult.reason.message}`);
    document.getElementById("v2ExpSummaryRows").innerHTML = '<tr><td class="empty-state" colspan="6">Deney matrisi okunamadı.</td></tr>';
    document.getElementById("v2ExpGateRows").innerHTML = '<tr><td class="empty-state" colspan="9">Deney matrisi okunamadı.</td></tr>';
    document.getElementById("v2ExpDiagnosticRows").innerHTML = '<tr><td class="empty-state" colspan="7">Deney matrisi okunamadı.</td></tr>';
  }
  const pageHealth = document.getElementById("pageHealth");
  pageHealth.textContent = health.join(" · ");
  pageHealth.classList.toggle("bad", [explosionResult, targetResult, v2Result, v2ExpResult].some((r) => r.status === "rejected"));
}

refresh().catch((error) => {
  document.getElementById("pageHealth").textContent = `Okuma hatası: ${error.message}`;
  document.getElementById("pageHealth").classList.add("bad");
});
setInterval(refresh, 15000);

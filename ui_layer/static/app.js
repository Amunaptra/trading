const $ = id => document.getElementById(id);
const esc = v => String(v ?? "-").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#039;"}[ch]));
const num = v => { const n = Number(v); return Number.isFinite(n) ? n : null; };
const fmt = (v, d=3) => { const n = num(v); return n === null ? esc(v) : n.toFixed(d).replace(/\.?0+$/, ""); };
const cls = v => v === true || v === "fresh" || Number(v) > 0 ? "ok" : v === false || v === "stale" || Number(v) < 0 ? "bad" : "muted";
const card = (label, value, klass="") => `<div class="card"><div class="label">${esc(label)}</div><div class="value ${klass}">${esc(value)}</div></div>`;
let COLLECTOR = null;
let PIPELINES = [];
let selectedPipeline = "";
let terminalAuto = null;

async function getJson(path) {
  const res = await fetch(path + (path.includes("?") ? "&" : "?") + "_ts=" + Date.now(), {cache:"no-store"});
  if (!res.ok) throw new Error(path + " " + res.status);
  return res.json();
}


function sentimentClass(bias) {
  return bias === "short" ? "bad" : bias === "long" ? "ok" : "warn";
}

async function loadMarketSentiment() {
  const cards = $("sentimentCards");
  if (!cards) return;
  try {
    const payload = await getJson("/api/research/market-sentiment");
    const d = payload.decision || {};
    const g = payload.binance_futures_24h || {};
    const v = payload.v4_symbol_universe_24h || {};
    const b = payload.research_breadth || {};
    const klass = sentimentClass(d.market_bias);
    cards.innerHTML = [
      card("Bias", d.market_bias || "-", klass),
      card("Confidence", d.confidence == null ? "-" : fmt(d.confidence, 3), klass),
      card("Long Risk", d.risk_multipliers?.long == null ? "-" : `${fmt(d.risk_multipliers.long, 2)}x`, d.risk_multipliers?.long < 1 ? "warn" : "ok"),
      card("Short Risk", d.risk_multipliers?.short == null ? "-" : `${fmt(d.risk_multipliers.short, 2)}x`, d.risk_multipliers?.short < 1 ? "warn" : "ok"),
      card("Global Neg", g.negative_pct == null ? "-" : `${fmt(g.negative_pct, 1)}%`, g.negative_pct > 55 ? "bad" : "muted"),
      card("V4 Neg", v.negative_pct == null ? "-" : `${fmt(v.negative_pct, 1)}%`, v.negative_pct > 55 ? "bad" : "muted"),
    ].join("");
    const note = $("sentimentNotes");
    if (note) note.innerHTML = `Score: <b class="${klass}">${esc(fmt(d.score, 4))}</b> | Breadth: <b>${esc(b.breadth_state || "-")}</b> | Notes: ${esc((d.notes || []).join(", ") || "-")}`;
  } catch (err) {
    cards.innerHTML = [card("Sentiment", "DOWN", "bad")].join("");
    const note = $("sentimentNotes");
    if (note) note.textContent = err.message;
  }
}


function chip(label, value, klass="") {
  if (value === undefined || value === null || value === "") return "";
  return `<span class="report-chip ${klass}">${esc(label)}: <b>${esc(value)}</b></span>`;
}
function reportClass(value) {
  const v = String(value || "").toLowerCase();
  if (v.includes("high") || v.includes("bear") || v.includes("downside") || v.includes("worsen")) return "bad";
  if (v.includes("watch") || v.includes("risk") || v.includes("cautious") || v.includes("observe")) return "warn";
  if (v.includes("stable") || v.includes("bull") || v.includes("low")) return "ok";
  return "muted";
}
async function loadResearchMarketReport() {
  const cards = $("researchReportCards");
  if (!cards) return;
  try {
    const r = await getJson("/api/research/market-report");
    const chips = $("researchReportChips");
    if (chips) chips.innerHTML = [
      chip("Piyasa", r.market_bias, reportClass(r.market_bias)),
      chip("Mod", r.trading_mode, reportClass(r.trading_mode)),
      chip("Risk", r.primary_risk, reportClass(r.primary_risk)),
      chip("Dağılım", r.breadth_state, reportClass(r.breadth_state)),
      chip("İstikrarsızlık", `${r.instability_state || "-"}/${r.instability_score ?? "-"}`, reportClass(r.instability_state)),
      chip("Edge", r.edge_health_trend, reportClass(r.edge_health_trend)),
    ].join("");
    cards.innerHTML = [
      card("Bear Pressure", r.bear_pressure_pct == null ? "-" : `${fmt(r.bear_pressure_pct, 1)}%`, reportClass(r.breadth_state)),
      card("Weak vs BTC", r.weak_vs_btc_pct == null ? "-" : `${fmt(r.weak_vs_btc_pct, 1)}%`, r.weak_vs_btc_pct > 55 ? "bad" : "muted"),
      card("RS Negative", r.rs_neg2_pct == null ? "-" : `${fmt(r.rs_neg2_pct, 1)}%`, r.rs_neg2_pct > 50 ? "bad" : "muted"),
      card("Drift", `${r.regime_drift_state || "-"} / ${r.regime_drift_score ?? "-"}`, reportClass(r.regime_drift_state)),
      card("Edge Decay", `${r.edge_decay_state || "-"} / ${r.edge_decay_score ?? "-"}`, reportClass(r.edge_decay_state)),
      card("Retrain", r.retrain_priority || "-", reportClass(r.retrain_priority)),
    ].join("");
    const comment = $("researchReportComment");
    if (comment) comment.textContent = r.commentary || r.operator_note || "-";
  } catch (err) {
    cards.innerHTML = [card("Research Report", "DOWN", "bad")].join("");
    const comment = $("researchReportComment");
    if (comment) comment.textContent = err.message;
  }
}

function metricLine(label, row, klass="") {
  if (!row || !row.label) return card(label, "-", "muted");
  const pnlClass = num(row.net_pnl_usdt) > 0 ? "ok" : num(row.net_pnl_usdt) < 0 ? "bad" : "muted";
  return `<div class="card ${klass}">
    <div class="label">${esc(label)}</div>
    <div class="mini">${esc(row.label)}</div>
    <div class="metric-grid">
      <span>Closed</span><b>${esc(row.closed ?? "-")}</b>
      <span>WR</span><b>${esc(row.winrate_pct == null ? "-" : fmt(row.winrate_pct, 1) + "%")}</b>
      <span>PNL</span><b class="${pnlClass}">${esc(row.net_pnl_usdt == null ? "-" : fmt(row.net_pnl_usdt, 3))}</b>
      <span>R</span><b>${esc(row.realized_r == null ? "-" : fmt(row.realized_r, 3))}</b>
      <span>Slip</span><b>${esc(row.avg_slippage_pct == null ? "-" : fmt(row.avg_slippage_pct, 3))}</b>
      <span>Lat</span><b>${esc(row.avg_latency_seconds == null ? "-" : fmt(row.avg_latency_seconds, 1) + "s")}</b>
    </div>
  </div>`;
}

async function loadV4TruthSummary() {
  const cards = $("v4TruthCards");
  if (!cards) return;
  try {
    const r = await getJson("/api/research/v4-truth-summary");
    cards.innerHTML = [
      card("Closed", r.closed_count ?? "-"),
      card("Mode", r.mode || "-"),
      metricLine("Best Policy", r.top_positive_policy, "ok-soft"),
      metricLine("Worst Policy", r.top_negative_policy, "bad-soft"),
      metricLine("Best Fingerprint", r.top_positive_fingerprint, "ok-soft"),
      metricLine("Worst Fingerprint", r.top_negative_fingerprint, "bad-soft"),
    ].join("");
  } catch (err) {
    cards.innerHTML = [card("V4 Truth", "DOWN", "bad")].join("");
  }
}

function healthClass(overall) {
  return overall === "ok" ? "ok" : overall === "warn" ? "warn" : "bad";
}

function flowEvidence(flow) {
  const badFiles = [
    ...(flow.trigger && flow.trigger.status !== "ok" ? [flow.trigger] : []),
    ...((flow.inputs || []).filter(x => x.status !== "ok")),
    ...((flow.outputs || []).filter(x => x.status !== "ok")),
  ];
  if (badFiles.length) {
    return badFiles.slice(0, 2).map(x => {
      const name = String(x.path || "").split("/").pop();
      const age = x.age_seconds == null ? "-" : fmt(x.age_seconds, 0) + "s";
      return `${name}: ${x.status} age=${age}`;
    }).join(" | ");
  }
  const outputs = flow.outputs || [];
  if (outputs.length) {
    return outputs.slice(0, 2).map(x => {
      const name = String(x.path || "").split("/").pop();
      const age = x.age_seconds == null ? "-" : fmt(x.age_seconds, 0) + "s";
      return `${name}: age=${age}`;
    }).join(" | ");
  }
  return "-";
}

function renderFlowHealth(serviceRegistry) {
  const target = $("flowHealthRows");
  if (!target) return;
  const flows = serviceRegistry?.flows || [];
  const problems = serviceRegistry?.problem_flows || [];
  const rows = (problems.length ? problems : flows).slice(0, problems.length ? 12 : 8);
  target.innerHTML = rows.length ? rows.map(f => {
    const klass = f.status === "ok" ? "ok" : f.status === "warn" ? "warn" : "bad";
    return `<tr>
      <td><b>${esc(f.label || f.name || "-")}</b><div class="mini">${esc(f.name || "-")}</div></td>
      <td>${esc(f.path || "-")}</td>
      <td><span class="${klass}">${esc(String(f.status || "-").toUpperCase())}</span></td>
      <td>${esc(f.root_cause || "-")}</td>
      <td>${esc(f.producer?.name || "-")}<div class="mini ${healthClass(f.producer?.status)}">${esc(f.producer?.status || "-")}</div></td>
      <td>${esc(f.consumer?.name || "-")}<div class="mini ${healthClass(f.consumer?.status)}">${esc(f.consumer?.status || "-")}</div></td>
      <td>${esc(flowEvidence(f))}</td>
      <td>${esc(f.fix_hint || "-")}</td>
    </tr>`;
  }).join("") : `<tr><td colspan="8" class="ok">Flow problemi yok.</td></tr>`;
}

function activityStamp(label, ageSeconds) {
  if (!label) return "-";
  return `${label}${ageSeconds == null ? "" : ` (${fmt(ageSeconds, 0)}s)`}`;
}

function renderOneShotActivity(serviceRegistry) {
  const target = $("oneShotActivityRows");
  if (!target) return;
  const rows = (serviceRegistry?.activity_rows || []).filter(r => r.activity).slice(0, 8);
  target.innerHTML = rows.length ? rows.map(r => {
    const a = r.activity || {};
    const statusKlass = r.status === "ok" ? "ok" : r.status === "warn" ? "warn" : "bad";
    const eventKlass = a.last_event_kind === "failure" ? "bad" : a.last_event_kind === "skip" ? "warn" : a.last_event_kind === "success" ? "ok" : "muted";
    const note = [
      a.last_skip_reason ? `skip=${a.last_skip_reason}` : "",
      a.last_failure_reason ? `fail=${a.last_failure_reason}` : "",
    ].filter(Boolean).join(" | ");
    return `<tr>
      <td><b>${esc(r.name || "-")}</b><div class="mini">${esc(r.notes || "-")}</div></td>
      <td><span class="${statusKlass}">${esc(String(r.status || "-").toUpperCase())}</span></td>
      <td class="${eventKlass}">${esc(activityStamp(a.last_event_kind, a.last_event_kind === "success" ? a.last_success_age_seconds : a.last_event_kind === "skip" ? a.last_skip_age_seconds : a.last_failure_age_seconds))}</td>
      <td>${esc(activityStamp(a.last_success_at, a.last_success_age_seconds))}</td>
      <td>${esc(activityStamp(a.last_skip_at, a.last_skip_age_seconds))}</td>
      <td>${esc(activityStamp(a.last_failure_at, a.last_failure_age_seconds))}</td>
      <td>${esc(note || "-")}</td>
    </tr>`;
  }).join("") : `<tr><td colspan="7" class="muted">One-shot activity kaydi yok.</td></tr>`;
}

function renderOrchestrationPlan(serviceRegistry) {
  const cards = $("orchestrationPlanCards");
  const notes = $("orchestrationPlanNotes");
  const rowsTarget = $("orchestrationPlanRows");
  if (!cards || !notes || !rowsTarget) return;
  const topo = serviceRegistry?.topology || {};
  const plan = topo.migration_plan || {};
  const phaseCounts = plan.phase_counts || {};
  const targetCounts = plan.target_counts || {};
  const waveCounts = plan.wave_counts || {};
  const wave1 = plan.wave_1_candidates || [];
  const wave2 = plan.wave_2_candidates || [];
  const wave1Parity = plan.wave_1_parity || {};
  const wave2Parity = plan.wave_2_parity || {};
  const candidates = [...wave1, ...wave2];
  cards.innerHTML = [
    card("Canli Runtime", plan.current_runtime_orchestrator || topo.runtime_orchestrator || "-", "ok"),
    card("Workflow Target", plan.target_workflow_orchestrator || "-", "blue"),
    card("Hot Path Kalir", phaseCounts.phase_0_keep_hot_path ?? 0, "ok"),
    card("Runtime Kalir", phaseCounts.phase_0_keep_runtime ?? 0, "ok"),
    card("Path Review", phaseCounts.phase_1_path_review ?? 0, "warn"),
    card("Wave 1", waveCounts.wave_1_safe_cold_path ?? 0, (waveCounts.wave_1_safe_cold_path || 0) > 0 ? "ok" : "muted"),
    card("Wave 2", waveCounts.wave_2_warm_review ?? 0, (waveCounts.wave_2_warm_review || 0) > 0 ? "warn" : "muted"),
    card("Prefect Adayi", targetCounts.prefect_candidate ?? 0, (targetCounts.prefect_candidate || 0) > 0 ? "warn" : "muted"),
    card("Wave1 Parity", `${wave1Parity.parity_ok_count ?? 0}/${wave1Parity.job_count ?? 0}`, wave1Parity.overall === "ok" ? "ok" : wave1Parity.overall === "warn" ? "warn" : "muted"),
    card("Wave2 Audit", `${wave2Parity.ready_for_dry_run_count ?? 0}/${wave2Parity.job_count ?? 0}`, wave2Parity.overall === "ok" ? "ok" : wave2Parity.overall === "warn" ? "warn" : "muted"),
  ].join("");
  const noteLines = [
    ...(plan.notes || []).map(line => ({ klass: "ok", text: line })),
    ...(wave1Parity.overall ? [{
      klass: wave1Parity.overall === "ok" ? "ok" : "warn",
      text: `Wave 1 parity: ${wave1Parity.parity_ok_count ?? 0}/${wave1Parity.job_count ?? 0} job parity_ok, overall=${wave1Parity.overall || "-"}`,
    }] : []),
    ...(wave2Parity.overall ? [{
      klass: wave2Parity.overall === "ok" ? "ok" : "warn",
      text: `Wave 2 audit: ready=${wave2Parity.ready_for_dry_run_count ?? 0}, deferred=${wave2Parity.deferred_count ?? 0}, blocked=${wave2Parity.not_ready_count ?? 0}, overall=${wave2Parity.overall || "-"}`,
    }] : []),
  ];
  notes.innerHTML = noteLines.length
    ? noteLines.map(line => `<div class="issue-line ${line.klass}">${esc(line.text)}</div>`).join("")
    : `<div class="issue-line muted">Migration notu yok.</div>`;
  rowsTarget.innerHTML = candidates.length ? candidates.map(r => `
    <tr>
      <td><b>${esc(r.name || "-")}</b></td>
      <td>${esc(r.group || "-")}</td>
      <td>${esc(r.path || "-")}</td>
      <td>${esc(r.runtime_class || "-")}</td>
      <td>${esc(r.future_target || "-")}</td>
      <td>${esc(r.migration_phase || "-")}</td>
      <td>${esc(r.migration_wave || "-")}</td>
      <td><span class="${healthClass(r.status)}">${esc(String(r.status || "-").toUpperCase())}</span></td>
      <td>${esc(r.notes || "-")}</td>
    </tr>
  `).join("") : `<tr><td colspan="9" class="muted">Migration adayi yok.</td></tr>`;
}

async function loadSystemHealth() {
  const cards = $("systemHealthCards");
  const issues = $("systemHealthIssues");
  if (!cards) return;
  try {
    const r = await getJson("/api/system-health");
    const s = r.summary || {};
    const orch = r.service_registry?.summary || {};
    const flows = r.service_registry?.flow_summary || {};
    const klass = healthClass(r.overall);
    cards.innerHTML = [
      card("Genel Durum", String(r.overall || "-").toUpperCase(), klass),
      card("Critical", s.critical_issues ?? "-", (s.critical_issues || 0) > 0 ? "bad" : "ok"),
      card("Normal", s.normal_issues ?? "-", (s.normal_issues || 0) > 0 ? "warn" : "ok"),
      card("Servis", `${s.services_ok ?? "-"}/${s.services_total ?? "-"}`, s.services_ok === s.services_total ? "ok" : "bad"),
      card("Orchestration", `${orch.ok ?? "-"}/${orch.total ?? "-"} u | ${flows.ok ?? "-"}/${flows.total ?? "-"} f`, (orch.critical || flows.critical || 0) > 0 ? "bad" : (orch.warn || flows.warn || 0) > 0 ? "warn" : "ok"),
      card("Dosya", `${s.files_ok ?? "-"}/${s.files_total ?? "-"}`, s.files_ok === s.files_total ? "ok" : "warn"),
      card("Endpoint", `${s.endpoints_ok ?? "-"}/${s.endpoints_total ?? "-"}`, s.endpoints_ok === s.endpoints_total ? "ok" : "bad"),
    ].join("");
    if (issues) {
      const rows = (r.issues || []).slice(0, 12);
      issues.innerHTML = rows.length
        ? rows.map(i => {
          const extra = [
            i.failure_class ? `class=${i.failure_class}` : "",
            i.recovery_mode ? `recovery=${i.recovery_mode}` : "",
            i.runbook_hint ? `hint=${i.runbook_hint}` : "",
          ].filter(Boolean).join(" | ");
          return `<div class="issue-line ${i.severity === "critical" ? "bad" : "warn"}"><b>${esc(i.severity)}</b> ${esc(i.kind)} / ${esc(i.name)}: ${esc(i.message)}${extra ? ` | ${esc(extra)}` : ""}</div>`;
        }).join("")
        : `<div class="issue-line ok"><b>OK</b> Kritik sorun yok. Rapor zamanı: ${esc(r.updated_at || "-")}</div>`;
    }
    renderFlowHealth(r.service_registry || {});
    renderOneShotActivity(r.service_registry || {});
    renderOrchestrationPlan(r.service_registry || {});
  } catch (err) {
    cards.innerHTML = [card("Sistem Sağlığı", "DOWN", "bad")].join("");
    if (issues) issues.textContent = err.message;
    const flows = $("flowHealthRows");
    if (flows) flows.innerHTML = `<tr><td colspan="8" class="bad">${esc(err.message)}</td></tr>`;
    const oneshot = $("oneShotActivityRows");
    if (oneshot) oneshot.innerHTML = `<tr><td colspan="7" class="bad">${esc(err.message)}</td></tr>`;
    const migration = $("orchestrationPlanRows");
    if (migration) migration.innerHTML = `<tr><td colspan="9" class="bad">${esc(err.message)}</td></tr>`;
  }
}

function decisionStatusClass(status) {
  return status === "ok" ? "ok" : status === "warn" ? "warn" : "bad";
}

function renderChronosContract(contract) {
  if (!contract || !contract.summary) return "";
  const s = contract.summary || {};
  const issues = s.issue_counts || {};
  const issueText = Object.keys(issues).length
    ? Object.entries(issues).map(([k, v]) => `${k}: ${v}`).join(" | ")
    : "gap yok";
  const klass = decisionStatusClass(contract.status);
  return `<div class="issue-line ${klass}">
    <b>Chronos Contract</b>
    status=${esc(contract.status || "-")} |
    identities=${esc(s.identity_count ?? "-")} |
    gaps=${esc(s.contract_gap_count ?? 0)} |
    ${esc(issueText)}
  </div>`;
}

function renderShadowV4TransferContract(contract) {
  if (!contract || Object.keys(contract).length === 0) return "";
  const c = contract.counts || {};
  const sourceRows = c.source_rows ?? "-";
  const sourceWithIdentity = c.source_with_identity ?? "-";
  const missingIdentity = c.missing_identity ?? 0;
  const missingInDecision = c.missing_in_decision ?? 0;
  const extraInDecision = c.extra_in_decision ?? 0;
  const bad = contract.status !== "ok" || missingIdentity || missingInDecision || extraInDecision;
  const klass = bad ? "bad" : "ok";
  return `<div class="issue-line ${klass}">
    <b>Shadow-&gt;V4 Transfer</b>
    status=${esc(contract.status || "-")} |
    source=${esc(sourceRows)} |
    identity=${esc(sourceWithIdentity)}/${esc(sourceRows)} |
    candidates=${esc(c.candidates ?? "-")} |
    rejected=${esc(c.rejected ?? "-")} |
    missing/extra=${esc(missingInDecision)}/${esc(extraInDecision)}
  </div>`;
}

function chronosCellState(ch) {
  if (!ch || Object.keys(ch).length === 0) {
    return { klass: "muted", text: "- / -" };
  }
  if (ch.available && ch.side_aligned) {
    return { klass: "ok", text: `${ch.state || "-"} / ${ch.direction || "-"}` };
  }
  if (ch.available) {
    return { klass: ch.hard_gate ? "bad" : "warn", text: `${ch.state || "-"} / ${ch.direction || "-"}` };
  }
  if (String(ch.mode || "").toLowerCase() === "observe_only") {
    return { klass: "muted", text: "observe_only / no_consensus" };
  }
  return { klass: ch.hard_gate ? "bad" : "warn", text: `${ch.state || "-"} / ${ch.direction || "-"}` };
}

async function loadDecisionFlow() {
  const cards = $("decisionFlowCards");
  const blockers = $("decisionFlowBlockers");
  const candidates = $("decisionFlowCandidates");
  const files = $("decisionFlowFiles");
  if (!cards) return;
  try {
    const r = await getJson("/api/diagnostics/decision-flow");
    const s = r.summary || {};
    const klass = decisionStatusClass(r.status);
    const systemRejectKlass = (s.critical_count || 0) > 0 ? "bad" : (s.system_reject_count || 0) > 0 ? "warn" : "ok";
    cards.innerHTML = [
      card("Durum", String(r.status || "-").toUpperCase(), klass),
      card("Candidates", s.candidate_count ?? "-", (s.candidate_count || 0) > 0 ? "ok" : "warn"),
      card("Submitted", `${s.submitted_count ?? 0}`, (s.submitted_count || 0) > 0 ? "ok" : "muted"),
      card("Market Reject", s.market_reject_count ?? 0, (s.market_reject_count || 0) > 0 ? "warn" : "ok"),
      card("System Reject", s.system_reject_count ?? 0, systemRejectKlass),
      card("Pipeline Fault", s.pipeline_fault_count ?? 0, (s.pipeline_fault_count || 0) > 0 ? "bad" : "ok"),
    ].join("");
    if (blockers) {
      const rows = (r.top_blockers || []).slice(0, 10);
      blockers.innerHTML = rows.length ? rows.map(b => `<tr>
        <td><span class="${b.severity === "critical" ? "bad" : b.severity === "warn" ? "warn" : "muted"}">${esc(b.family)}</span></td>
        <td>${esc(b.owner || "-")}</td>
        <td>${esc(b.reason || "-")}</td>
        <td>${esc(b.count ?? "-")}</td>
        <td>${esc(b.fix_hint || "-")}</td>
      </tr>`).join("") : `<tr><td colspan="5" class="ok">Aktif blok sebebi yok.</td></tr>`;
    }
    if (candidates) {
      const rows = (r.recent_candidates || []).slice(0, 8);
      candidates.innerHTML = rows.length ? rows.map(c => {
        const ch = c.chronos || {};
        const cell = chronosCellState(ch);
        return `<tr>
          <td>${esc(c.symbol || "-")}</td>
          <td>${esc(c.engine || "-")}</td>
          <td>${esc(c.timeframe || "-")}</td>
          <td>${esc(c.side || "-")}</td>
          <td>${esc(c.entry_type || "-")}</td>
          <td class="${cell.klass}">${esc(cell.text)}</td>
          <td>${esc(ch.age_seconds == null ? "-" : fmt(ch.age_seconds, 0) + "s")}</td>
          <td>${esc(c.drift_pct == null ? "-" : fmt(c.drift_pct, 4) + "%")}</td>
        </tr>`;
      }).join("") : `<tr><td colspan="8" class="warn">Son snapshot'ta candidate yok.</td></tr>`;
    }
    if (files) {
      const stale = (r.files || []).filter(f => f.exists && num(f.age_seconds) !== null && num(f.age_seconds) > 600).length;
      files.innerHTML = `Snapshot: <b>${esc(r.updated_at || "-")}</b> | ` +
        `Dosya: <b>${esc((r.files || []).filter(f => f.exists).length)}/${esc((r.files || []).length)}</b> | ` +
        `Stale&gt;10m: <b class="${stale ? "warn" : "ok"}">${esc(stale)}</b>` +
        (r.refresh_error ? ` | <span class="bad">${esc(r.refresh_error.error || "refresh_error")}</span>` : "") +
        renderChronosContract(r.chronos_contract) +
        renderShadowV4TransferContract(r.shadow_v4_transfer_contract);
    }
  } catch (err) {
    cards.innerHTML = [card("Decision Flow", "DOWN", "bad")].join("");
    if (blockers) blockers.innerHTML = `<tr><td colspan="5" class="bad">${esc(err.message)}</td></tr>`;
  }
}

async function loadCriticalServices() {
  const grid = $("criticalServiceGrid");
  const summary = $("criticalServiceSummary");
  if (!grid) return;
  try {
    const r = await getJson("/api/critical-services");
    const s = r.summary || {};
    if (summary) {
      const state = s.bad ? "bad" : s.warn ? "warn" : "ok";
      summary.innerHTML = `<span class="${state}"><b>${esc(String(state).toUpperCase())}</b></span> ` +
        `${esc(s.ok ?? 0)} OK / ${esc(s.warn ?? 0)} WARN / ${esc(s.bad ?? 0)} BAD / ${esc(s.total ?? 0)} toplam`;
    }
    grid.innerHTML = `<div class="service-board">${(r.services || []).map(serviceCard).join("")}</div>`;
  } catch (err) {
    if (summary) summary.innerHTML = `<span class="bad"><b>DOWN</b></span> ${esc(err.message)}`;
    grid.innerHTML = "";
  }
}

function serviceCard(row) {
  const klass = row.health || "muted";
  const endpoint = row.endpoint && Object.keys(row.endpoint).length
    ? `${row.endpoint.ok ? "ep ok" : "ep down"} ${row.endpoint.latency_ms == null ? "" : fmt(row.endpoint.latency_ms, 0) + "ms"}`
    : "ep -";
  return `<div class="service-cell ${klass}" title="${esc(row.note || "")}">
    <div class="service-title">
      <span class="ops-dot ${klass}"></span>
      <b>${esc(row.label)}</b>
      <span class="${klass}">${esc(String(row.health || "-").toUpperCase())}</span>
    </div>
    <div class="service-compact-meta">
      <span>${esc(row.group || "-")}</span>
      <span>${esc(row.state || "-")}/${esc(row.substate || "-")}</span>
      <span>${esc(row.timer ? "timer " + (row.timer_state || "-") : endpoint)}</span>
    </div>
    <button class="service-log-btn" onclick="showCriticalServiceLog('${esc(row.id)}')">Log</button>
  </div>`;
}

async function showCriticalServiceLog(id) {
  const box = $("terminalBox");
  const source = $("terminalSource");
  if (box) box.textContent = `${id} log yukleniyor...\n`;
  try {
    const payload = await getJson(`/api/critical-services/${encodeURIComponent(id)}/log?lines=180`);
    if (source) source.textContent = payload.source || payload.label || id;
    if (box) {
      box.textContent = payload.text || "Log bos.";
      box.scrollTop = box.scrollHeight;
      box.scrollIntoView({behavior: "smooth", block: "nearest"});
    }
  } catch (err) {
    if (source) source.textContent = id;
    if (box) box.textContent = err.message;
  }
}

function bytesFmt(value) {
  const n = num(value);
  if (n === null) return "-";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let v = n;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${fmt(v, i === 0 ? 0 : 2)} ${units[i]}`;
}

function rowsTotal(rows, key) {
  return (rows || []).reduce((acc, row) => acc + (num(row[key]) || 0), 0);
}

function maintStatusClass(report) {
  if (!report || report.ok === false) return "bad";
  const rows = report.rows || [];
  if (rows.some(r => r.status === "missing" || r.error)) return "bad";
  if (rows.some(r => r.status === "partial" || r.status === "deferred_budget_exhausted")) return "warn";
  return "ok";
}

function schemaStatusClass(report) {
  if (!report || report.ok === false) return "bad";
  if ((report.critical || 0) > 0) return "bad";
  if ((report.warnings || 0) > 0) return "warn";
  return "ok";
}

function dataArchStatusClass(report) {
  if (!report || report.ok === false) return "bad";
  if (report.status === "locked") return "warn";
  return report.ok ? "ok" : "bad";
}

async function loadMaintenance() {
  const cards = $("maintenanceCards");
  const detail = $("maintenanceDetail");
  if (!cards) return;
  try {
    const r = await getJson("/api/maintenance");
    const log = r.log_rotation || {};
    const part = r.jsonl_partition || {};
    const schema = r.schema_contract || {};
    const canonical = r.canonical_duckdb || {};
    const smoke = r.duckdb_smoke || {};
    const arch = r.data_architecture_check || {};
    const logRows = log.rows || [];
    const partRows = part.rows || [];
    const rotated = logRows.filter(row => row.rotated).length;
    const mirrored = rowsTotal(partRows, "rows_mirrored");
    const readBytes = part.total_bytes_read ?? rowsTotal(partRows, "bytes_read");
    const partial = partRows.filter(row => row.status === "partial").length;
    const deferred = partRows.filter(row => row.status === "deferred_budget_exhausted").length;
    cards.innerHTML = [
      card("Log Rotate", log.ok === false ? "DOWN" : (rotated ? `${rotated} rotated` : "OK"), log.ok === false ? "bad" : "ok"),
      card("Partition Mirror", part.ok === false ? "DOWN" : (partial || deferred ? "RUNNING" : "CAUGHT UP"), maintStatusClass(part)),
      card("Rows Mirrored", fmt(mirrored, 0), mirrored ? "ok" : "muted"),
      card("Bytes Read", bytesFmt(readBytes), readBytes ? "blue" : "muted"),
      card("Schema", `${schema.critical ?? 0} critical / ${schema.warnings ?? 0} warn`, schemaStatusClass(schema)),
      card("Canonical DB", canonical.closed_equals_snapshot_source === false ? "MISMATCH" : "OK", canonical.closed_equals_snapshot_source === false ? "bad" : "ok"),
      card("DuckDB", smoke.ok === false ? "DOWN" : "OK", smoke.ok === false ? "bad" : "ok"),
      card("Data Check", arch.status || "missing", dataArchStatusClass(arch)),
      card("Disk Used", r.disk?.used_pct == null ? "-" : `${fmt(r.disk.used_pct, 1)}%`, r.disk?.used_pct > 80 ? "bad" : "ok"),
      card("Free Disk", bytesFmt(r.disk?.free_bytes), "blue"),
    ].join("");
    if (detail) {
      const rows = [
        `<div><b>Log report:</b> ${esc(log.updated_at || "-")} | archive: ${esc(r.paths?.log_archive || "-")}</div>`,
        `<div><b>Partition report:</b> ${esc(part.updated_at || "-")} | root: ${esc(r.paths?.partition_root || "-")}</div>`,
        `<div><b>Schema contract:</b> ${esc(schema.updated_at || "-")} | critical=${esc(schema.critical ?? 0)} warning=${esc(schema.warnings ?? 0)}</div>`,
        `<div><b>Canonical DuckDB:</b> ${esc(canonical.updated_at || "-")} | closed match=${esc(canonical.closed_equals_snapshot_source ?? "-")}</div>`,
        `<div><b>Data check:</b> ${esc(arch.updated_at || "-")} | ${esc(arch.summary ? `${arch.summary.ok}/${arch.summary.total} step ok` : arch.status || "-")}</div>`,
        `<div><b>Partition rows:</b> ${partRows.map(row => `${(row.source || "").split("/").pop()}:${row.status || "-"}`).join(" | ") || "-"}</div>`,
      ];
      detail.innerHTML = rows.join("");
    }
  } catch (err) {
    cards.innerHTML = [card("Veri Bakımı", "DOWN", "bad")].join("");
    if (detail) detail.textContent = err.message;
  }
}

async function loadOverview() {
  const [collector, execution] = await Promise.allSettled([
    getJson("/api/proxy/collector/ws-collector/health"),
    getJson("/api/proxy/execution/api/snapshot"),
  ]);
  const c = collector.status === "fulfilled" ? collector.value : {};
  const e = execution.status === "fulfilled" ? execution.value : {};
  $("cards").innerHTML = [
    card("Collector", c.connected ? "OK" : "DOWN", c.connected ? "ok" : "bad"),
    card("Quote", c.quote_connected === undefined ? "-" : c.quote_connected ? "OK" : "DOWN", c.quote_connected ? "ok" : "bad"),
    card("Symbols", c.symbols_count ?? "-"),
    card("Streams", c.streams_count ?? "-"),
    card("Execution Open", e.counts?.open ?? "-"),
    card("Closed", e.closed_positions?.length ?? "-"),
  ].join("");
  $("services").innerHTML = [
    ["collector", c.connected ? "OK" : "DOWN", `age=${fmt(c.last_message_age_seconds)}s`],
    ["execution_v3", execution.status === "fulfilled" ? "OK" : "DOWN", e.settings?.mode ?? execution.reason],
  ].map(r => `<tr><td>${esc(r[0])}</td><td class="${r[1]==="OK"?"ok":"bad"}">${esc(r[1])}</td><td>${esc(r[2])}</td></tr>`).join("");
}
const load = loadOverview;

async function loadHub() {
  const [collectorStatus, shadowSummary, experimentalSummary, researchOverlay, v4Status] = await Promise.allSettled([
    getJson("/api/proxy/collector/ws-collector/status"),
    getJson("/api/proxy/shadow/runtime/shadow_summary.json"),
    getJson("/api/proxy/shadow/runtime/experimental_relaxed_tp1_shadow_summary.json"),
    getJson("/api/proxy/shadow/runtime/research_ui_overlay.json"),
    getJson("/api/proxy/execution/api/health"),
  ]);
  const c = collectorStatus.status === "fulfilled" ? (collectorStatus.value.status || collectorStatus.value || {}) : {};
  const s = shadowSummary.status === "fulfilled" ? shadowSummary.value : {};
  const x = experimentalSummary.status === "fulfilled" ? experimentalSummary.value : {};
  const r = researchOverlay.status === "fulfilled" ? researchOverlay.value : {};
  const v = v4Status.status === "fulfilled" ? (v4Status.value || {}) : {};
  setState("collectorState", collectorStatus.status === "fulfilled" && c.connected, collectorStatus.status === "fulfilled" ? `symbols ${c.symbols_count ?? "-"}` : "ulasim yok");
  setState("shadowState", shadowSummary.status === "fulfilled", shadowSummary.status === "fulfilled" ? `${s.active_count ?? 0} aktif / ${s.closed_count ?? 0} kapali` : "ulasim yok");
  setState("experimentalState", experimentalSummary.status === "fulfilled", experimentalSummary.status === "fulfilled" ? `${x.active_count ?? 0} aktif / ${x.closed_count ?? 0} kapali` : "ulasim yok");
  setState("researchState", researchOverlay.status === "fulfilled", researchOverlay.status === "fulfilled" ? `${r.trading_mode || "ok"} / ${r.market_bias || "-"}` : "ulasim yok");
  setState("v4State", v4Status.status === "fulfilled", v4Status.status === "fulfilled" ? `${v.mode || "api ok"} / ${v.counts?.open ?? 0} open` : "ulasim yok");
  $("cards").innerHTML = [
    card("Collector", c.connected ? "OK" : "DOWN", c.connected ? "ok" : "bad"),
    card("Collector Symbols", c.symbols_count ?? "-"),
    card("Shadow Active", s.active_count ?? "-"),
    card("Shadow Closed", s.closed_count ?? "-"),
    card("Experimental Active", x.active_count ?? "-"),
    card("Experimental Closed", x.closed_count ?? "-"),
    card("Research Mode", r.trading_mode ?? "-"),
    card("Research Bias", r.market_bias ?? "-"),
  ].join("");
  if ($("hubUpdated")) $("hubUpdated").textContent = new Date().toLocaleString("tr-TR");
  await Promise.allSettled([
    loadPipelines(),
    loadMarketSentiment(),
    loadResearchMarketReport(),
    loadV4TruthSummary(),
    loadDecisionFlow(),
    loadSystemHealth(),
    loadCriticalServices(),
    loadMaintenance(),
  ]);
}

function setState(id, ok, text) {
  const el = $(id);
  if (!el) return;
  el.className = ok ? "ok" : "bad";
  el.textContent = text;
}

async function loadPipelines() {
  const payload = await getJson("/api/pipelines");
  PIPELINES = payload.pipelines || [];
  const tbody = $("pipelineRows");
  if (tbody) tbody.innerHTML = PIPELINES.map(pipelineRow).join("");
  const select = $("terminalPipeline");
  if (select) {
    const current = selectedPipeline || select.value || PIPELINES[0]?.id || "";
    select.innerHTML = PIPELINES.map(p => `<option value="${esc(p.id)}">${esc(p.label)}</option>`).join("");
    select.value = PIPELINES.some(p => p.id === current) ? current : (PIPELINES[0]?.id || "");
    selectedPipeline = select.value;
  }
}

function pipelineRow(p) {
  const serviceState = p.service?.ActiveState || (p.scope === "log_only" ? "log" : "-");
  const timerState = p.timer_status?.ActiveState || "-";
  const serviceClass = serviceState === "active" ? "ok" : serviceState === "inactive" && p.last_result === "success" ? "ok" : p.scope === "log_only" ? "muted" : "bad";
  const timerClass = timerState === "active" ? "ok" : p.timer ? "bad" : "muted";
  const result = p.running ? "running" : (p.last_result || "-");
  const resultClass = p.running ? "warn" : result === "success" ? "ok" : result === "-" ? "muted" : "bad";
  const logName = p.log_path ? p.log_path.split("/").pop() : (p.unit || "-");
  const startBtn = p.can_start ? `<button class="btn" onclick="startPipeline('${esc(p.id)}')">Tetikle</button>` : `<span class="mini">log only</span>`;
  return `<tr>
    <td><span class="tag">${esc(p.label)}</span><div class="mini">${esc(p.id)}</div></td>
    <td class="${serviceClass}"><span class="ops-dot ${serviceClass}"></span>${esc(serviceState)}<div class="mini">${esc(p.service?.SubState || "")}</div></td>
    <td class="${timerClass}"><span class="ops-dot ${timerClass}"></span>${esc(timerState)}<div class="mini">${esc(p.timer || "")}</div></td>
    <td class="${resultClass}">${esc(result)}<div class="mini">exit ${esc(p.exec_status ?? "-")}</div></td>
    <td><button class="btn" onclick="selectPipelineLog('${esc(p.id)}')">Log</button><div class="mini">${esc(logName)}</div></td>
    <td><div class="ops-actions">${startBtn}</div></td>
  </tr>`;
}

async function startPipeline(id) {
  const row = PIPELINES.find(p => p.id === id);
  if (!row || !confirm(`${row.label} manuel tetiklensin mi?`)) return;
  $("terminalBox").textContent = `${row.label} tetikleniyor...\n`;
  selectedPipeline = id;
  const res = await fetch(`/api/pipelines/${encodeURIComponent(id)}/start`, {method:"POST"});
  const payload = await res.json();
  $("terminalBox").textContent += JSON.stringify(payload, null, 2) + "\n";
  await loadPipelines();
  await refreshTerminal();
}

function selectPipelineLog(id) {
  selectedPipeline = id;
  const select = $("terminalPipeline");
  if (select) select.value = id;
  refreshTerminal();
}

async function refreshTerminal() {
  if (!selectedPipeline) selectedPipeline = PIPELINES[0]?.id || "";
  if (!selectedPipeline) return;
  const payload = await getJson(`/api/pipelines/${encodeURIComponent(selectedPipeline)}/log?lines=220`);
  if ($("terminalSource")) $("terminalSource").textContent = payload.source || "-";
  if ($("terminalBox")) {
    $("terminalBox").textContent = payload.text || "";
    $("terminalBox").scrollTop = $("terminalBox").scrollHeight;
  }
}

function toggleTerminalAuto() {
  if (terminalAuto) {
    clearInterval(terminalAuto);
    terminalAuto = null;
    $("terminalAutoBtn").textContent = "Auto: Kapali";
    return;
  }
  terminalAuto = setInterval(refreshTerminal, 5000);
  $("terminalAutoBtn").textContent = "Auto: Acik";
  refreshTerminal();
}

async function loadCollector() {
  const [status, freshness] = await Promise.all([
    getJson("/api/proxy/collector/ws-collector/status"),
    getJson("/api/proxy/collector/ws-collector/freshness"),
  ]);
  COLLECTOR = {status: status.status || {}, rows: freshness.freshness?.rows || []};
  renderCollector();
}

function renderCollector() {
  if (!COLLECTOR) return;
  const s = COLLECTOR.status;
  const ages = COLLECTOR.rows
    .map(r => num(r.last_message_age_seconds))
    .filter(v => v !== null);
  const maxKlineAge = ages.length ? Math.max(...ages) : null;
  const transport = String(s.transport || "");
  const quoteAge = num(s.quote_last_message_age_seconds);
  const quoteAgeThreshold = 5;
  const klineAgeThreshold = transport === "demo_rest_polling" ? 12 : 5;
  $("collectorCards").innerHTML = [
    card("Kline", s.connected ? "CONNECTED" : "DOWN", s.connected ? "ok" : "bad"),
    card("Quote", s.quote_connected ? "CONNECTED" : "DOWN", s.quote_connected ? "ok" : "bad"),
    card("Symbols", s.symbols_count ?? "-"),
    card("Streams", s.streams_count ?? "-"),
    card("Quote Age", fmt(s.quote_last_message_age_seconds) + "s", quoteAge !== null && quoteAge < quoteAgeThreshold ? "ok" : "bad"),
    card("Kline Cache Age", fmt(maxKlineAge) + "s", maxKlineAge !== null && maxKlineAge < klineAgeThreshold ? "ok" : maxKlineAge !== null && maxKlineAge < (klineAgeThreshold * 1.5) ? "warn" : "bad"),
  ].join("");
  const q = ($("search")?.value || "").toUpperCase().trim();
  const tf = $("tf")?.value || "";
  const only = $("only")?.value || "";
  const rows = COLLECTOR.rows.filter(r => (!q || String(r.symbol).includes(q)) && (!tf || r.timeframe === tf) && (!only || (only === "stale" ? r.stale : !r.stale))).slice(0, 600);
  const transportNote = transport ? ` | transport=${transport}` : "";
  $("freshInfo").textContent = `Gosterilen: ${rows.length} / ${COLLECTOR.rows.length}${transportNote}`;
  $("freshRows").innerHTML = rows.map(r => `<tr><td><span class="tag">${esc(r.symbol)}</span></td><td>${esc(r.timeframe)}</td><td class="${cls(r.status)}">${esc(r.status)}</td><td>${fmt(r.last_message_age_seconds)}s</td><td>${fmt(r.bar_elapsed_seconds,1)}s / ${fmt(r.bar_elapsed_pct,1)}%</td><td>${fmt(r.close,8)}</td><td>${fmt(r.volume,2)}</td></tr>`).join("");
}

async function loadExecution() {
  const data = await getJson("/api/proxy/execution/api/snapshot");
  $("executionCards").innerHTML = [
    card("Mode", data.settings?.mode ?? "-"),
    card("Submit", data.settings?.allow_order_submit ? "ON" : "OFF", data.settings?.allow_order_submit ? "warn" : "muted"),
    card("Open", data.counts?.open ?? "-"),
    card("Closed", data.closed_positions?.length ?? "-"),
    card("Unprotected", data.counts?.unprotected ?? "-", data.counts?.unprotected ? "bad" : "ok"),
    card("Needs Stop", data.counts?.needs_stop_update ?? "-", data.counts?.needs_stop_update ? "warn" : "ok"),
  ].join("");
  const rows = data.closed_positions || [];
  $("closedInfo").textContent = `${rows.length} kayit`;
  $("closedRows").innerHTML = rows.slice(0, 200).map(r => `<tr><td><span class="tag">${esc(r.symbol)}</span></td><td>${esc(r.engine)}</td><td>${esc(r.timeframe)}</td><td>${esc(r.outcome_display)}</td><td>${fmt(r.entry_price,8)}</td><td>${fmt(r.last_price,8)}</td><td class="${cls(r.realized_pnl_usdt)}">${fmt(r.realized_pnl_usdt,4)} USDT</td><td class="${cls(r.realized_r)}">${fmt(r.realized_r,3)}R</td><td>${esc(r.closed_at)}</td></tr>`).join("");
}

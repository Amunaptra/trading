# 2026-08-12 - Faz 11 pipeline latency

Imza: `V1_2_PHASE11_PIPELINE_LATENCY_INSTRUMENTED_PASS`

- Monotonic-clock market->feature ve feature->context olcumleri eklendi.
- Append-only fsync telemetry cold-path; `analytics_latest.json` bounded read
  snapshotidir.
- Collector, strateji esikleri, risk ve V4 execute mekanigi degismedi.

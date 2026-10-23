# Full local timing-summary replay addendum

The sealed10 per-symbol result files (143220 arms) were transferred to Windows
and every file SHA verified against the NAS result manifest. The whole summary
was recomputed locally, not sampled: all parsed JSON fields equal the NAS summary,
including metadata/code SHA, all months, joint categories, paired groups and
coverage. Byte SHA differs because the JSON writer uses platform line endings.

NAS summary SHA a79cd2aada6cec4b6cf84080eaed8773ff60844b09f671e8952b19e7f4c1e1d1.
Windows summary SHA60f5e6e602cfeacfa048271934907d252926679c48dd2e47c1e671bafe57d7c9.
Windows verifier SHAfb27e18ed0c3dbc823d96d397f748aaf1d73d73b2a5bbafa836cfabb379fad7d.
The separate all-output verifier also passed locally. Neither operation is an
independent rerun of archive ingestion/first-touch price-path logic.

Per-month MINUTE stressed mean is negative in9 of10 evaluated UTC months for
each side. Long June2025 and short August2025 are positive; do not claim every
month loses or use these two posthoc months as a fitted trading rule. April is
partial because of1600-hour warmup. This reinforces the exploratory timing-only
rejection, not universal strategy impossibility or fresh-forward validation.

Original review/packet is immutable and retained. This addendum is a separate
replay packet. No live rules/Collector/config/services/runtime/financial edits,
no new exchange/CDN requests. Economic cure remains OPEN.

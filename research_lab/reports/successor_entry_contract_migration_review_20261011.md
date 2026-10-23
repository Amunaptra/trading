# Independent entry contract: measured correction, not economic cure

The new cold entry_window_contract_v3.py reuses the V2 builder unchanged.
It preserves default admission, signal clock, source route, entry, SL, TP and
risk geometry. It replaces the misleading entry_extension_r output with
stop_geometry_fraction, explicitly described as loss geometry. Separate
independent_displacement uses the frozen 12-bar PRETRIGGER price scale, never
the stop, target, signal candle range or outcome. Freshness remains NOT_IDENTIFIED.

No smaller fitted ceiling was introduced. Nondefault base/stop/extension policies
require separate migration rather than silent reinterpretation. Missing/future
base or signal receipts produce unavailable measurement, not zero or a new veto.
The independent evidence is not an economic admission decision.

This is an inert contract migration candidate, NOT a live fix. It creates no new
service, telemetry loop, exchange requests or execution layer. V4/market join
continue to consume V2. The new schema and NONE authority prevent accidental
promotion; signal-plan identity and all consumer migrations still require explicit
compatibility work before replacing V2. The default tautological live ceiling
is therefore still present. Economic cure remains OPEN.

Verification: same 19 tests PASS on Windows and NAS (7 migration, 7 original
coupling, 5 independent displacement). Both sides, extreme crosses, missing/
future/unclosed signal evidence, stop widening, unchanged geometry/admission,
immutable inputs and nondefault policy rejection are covered. These unit tests
are neither forward performance nor a replay of the entire trading population.
First NAS preflight failed because the cold dependency was absent from the
temporary module directory; final tests passed after staging that dependency.

Module SHA256 f18735cb7f1efcef5615887a12c751265974adbb0489d76819bdc88bfd06aa08.
Test SHA256 3164ba834474d79046d2751aba448a7a646b4d34b6ee454eb00f799f10345883.
Dependency SHA256 7f12aa9785c26bb1ac25420b58b30dc8f686caf6ad254c436d1bdd237149b4d4.
Live native SHA256 c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224 unchanged.

Read-only consumer refresh at generated_at_ms 1791746555615: ACTIVE_DEMO,
orders_enabled true, all 16 quote connections connected, 373 of 456 symbols
fresh, status age 0.75 s. Connection health does not prove all quotes fresh or
exchange protection, and it does not explain historical stops by itself.

Cold publication only; rollback removes no live component, because none was
installed. Preserve the immutable packet for audit. Operations documentation
uses timestamp backup and first-section merge preserving unrelated edits.
Next: separate source semantics from economic qualification. Do not call this
measurement correction a profitable replacement, or reuse inspected data as
untouched validation. Goal ACTIVE.

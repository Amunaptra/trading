"""Simple Indicator Benchmark Lab: fixed published-rule control-group strategies.

Each strategy in this lab is a frozen, pre-registered indicator rule used as a
control group against the project's own alpha research (alpha_program_v1) and
against the prior external walk-forward reference
(validation_harness/ema_walk_forward_reference_v1). Unlike that walk-forward
reference, strategies here do not select parameters from data: every rule,
threshold and exit is frozen and SHA256-sealed before any Development outcome
is read. This package carries no runtime/exchange authority.
"""

NOT_PROMOTION_ELIGIBLE = "NOT_PROMOTION_ELIGIBLE"
HARNESS_VERSION = "simple_indicator_benchmark_lab_v1"
RUNTIME_AUTHORITY = "NONE"

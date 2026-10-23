"""Research-only causal alpha components governed by ADR-057.

Submodules are intentionally not imported eagerly.  Acquisition and manifest
tools are stdlib-only, while feature/replay modules have explicit pandas and
pyarrow runtime dependencies.  Importing this package must not blur that
boundary or force heavy dependencies into collector/V4 environments.
"""

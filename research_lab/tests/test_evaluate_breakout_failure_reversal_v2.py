from research_lab.scripts.evaluate_breakout_failure_reversal_v2 import (
    authority_relation,
    cohort_match,
    failure_trigger,
    split_name,
)


def bar(open_: float, close: float) -> dict:
    return {"open": open_, "close": close, "high": max(open_, close), "low": min(open_, close), "close_time": 1}


def main() -> None:
    long_breakout = {"side": "long", "level": 100.0}
    short_breakout = {"side": "short", "level": 100.0}
    assert failure_trigger(long_breakout, [bar(101, 100.5), bar(100.5, 99.5)])["close"] == 99.5
    assert failure_trigger(short_breakout, [bar(99, 99.5), bar(99.5, 100.5)])["close"] == 100.5
    assert failure_trigger(long_breakout, [bar(100, 101), bar(101, 102)]) is None
    assert authority_relation("long", "long") == "breakout_aligned"
    assert authority_relation("short", "long") == "opposite_only"
    assert authority_relation(None, "long") == "neutral"
    assert cohort_match("not_breakout_aligned", "neutral")
    assert not cohort_match("opposite_only", "neutral")
    assert split_name(iso_ms("2026-06-15T00:00:00Z")) == "validation"
    print("breakout_failure_reversal_v2_tests=4_pass")


if __name__ == "__main__":
    from research_lab.scripts.replay_current_breakout_engines_v1 import iso_ms

    main()

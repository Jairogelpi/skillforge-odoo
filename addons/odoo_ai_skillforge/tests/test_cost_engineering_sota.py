"""Standalone Python 3.14 SOTA verification suite for Cost Engineering (188-technique Dec 2026 review)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sidecar.cost_engineering import (
    CacheSafeRTKFilter,
    EffortEscalationPolicy,
    FourCounterBilling,
    InFlightCoalescer,
    build_async_batch_jsonl,
    build_immutable_prefix_messages,
    normalize_provider_usage,
)
from sidecar.validation_gate import exact_zero_regression_upper_bound, percentile


def test_01_four_counter_billing_and_normalization():
    usage = {"prompt_tokens": 20000, "prompt_tokens_details": {"cached_tokens": 16000}, "completion_tokens": 1000}
    bill = normalize_provider_usage(usage)
    assert bill.input_normal_tokens == 4000
    assert bill.cache_read_tokens == 16000
    assert bill.output_tokens == 1000
    cost_cached = bill.compute_cost_eur(price_input_1m=2.0, price_output_1m=10.0, cache_read_mult=0.05)
    cost_uncached = FourCounterBilling(input_normal_tokens=20000, output_tokens=1000).compute_cost_eur(
        price_input_1m=2.0, price_output_1m=10.0
    )
    assert cost_cached < cost_uncached * 0.5


def test_02_immutable_prefix_hash_stable_across_dynamic_bullets_and_timestamps():
    _, h1 = build_immutable_prefix_messages(
        skill_markdown="# Esenssi",
        slow_update_block="FEE >= 20%",
        tool_schemas=[{"name": "b"}, {"name": "a"}],
        dynamic_ace_bullets=["rule 1"],
        user_request="Quote 1",
        request_timestamp="2026-12-29T10:00:00Z",
    )
    _, h2 = build_immutable_prefix_messages(
        skill_markdown="# Esenssi",
        slow_update_block="FEE >= 20%",
        tool_schemas=[{"name": "a"}, {"name": "b"}],  # different input order -> sorted canonically!
        dynamic_ace_bullets=["rule 1", "rule 2"],
        user_request="Quote 2",
        request_timestamp="2026-12-29T14:30:00Z",
    )
    assert h1 == h2


def test_03_cache_safe_rtk_filter_and_lazysweep_breakeven():
    f = CacheSafeRTKFilter()
    raw = [
        {"id": 10, "name": "SO042", "amount_total": 1000.0, "discount": 5.0, "__last_update": "2026-12-29", "note": False, "tags": []}
    ]
    compact = f.filter_new_observation(raw)
    assert compact["ref_id"].startswith("obs_")
    assert compact["rows"][0] == {"id": 10, "name": "SO042", "amount_total": 1000.0, "discount": 5.0}
    assert compact["_bytes_saved"] > 0
    # Break-even check at r=0.05x: 10,000 tokens dropped vs 8,000 rewrite cost -> needs >16 turns!
    assert CacheSafeRTKFilter.should_compact_history(10000, 8000, 0.05, 10) is False
    assert CacheSafeRTKFilter.should_compact_history(10000, 8000, 0.05, 20) is True


def test_04_effort_escalation_coalescing_batch_and_exact_regression_bound():
    assert EffortEscalationPolicy.choose_effort(attempt=0, catts_uncertain=False) == "low"
    assert EffortEscalationPolicy.choose_effort(attempt=0, catts_uncertain=True) == "medium"
    assert EffortEscalationPolicy.choose_effort(attempt=2, catts_uncertain=False) == "high"

    c = InFlightCoalescer()
    assert c.run_once("k1", lambda: 42) == 42

    jsonl = build_async_batch_jsonl([{"custom_id": "j1", "messages": [{"role": "user", "content": "hi"}]}], "zai/glm-5.3-flash")
    assert '"url": "/v1/chat/completions"' in jsonl

    assert abs(exact_zero_regression_upper_bound(100) - 0.0295) < 0.001
    assert percentile([10, 20, 30, 40, 100], 95) == 100


if __name__ == "__main__":
    for fn in [
        test_01_four_counter_billing_and_normalization,
        test_02_immutable_prefix_hash_stable_across_dynamic_bullets_and_timestamps,
        test_03_cache_safe_rtk_filter_and_lazysweep_breakeven,
        test_04_effort_escalation_coalescing_batch_and_exact_regression_bound,
    ]:
        fn()
        print("PASS:", fn.__name__)
    print("ALL 4 COST-ENGINEERING SOTA TESTS PASSED")

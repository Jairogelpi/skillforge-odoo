"""Standalone Python 3.14 SOTA verification suite for Pieza 3 (RPC Client, PG Sandbox, Dream Rollouts K=5, Recall)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sidecar.dream_replay import (
    ExperienceItem,
    ExperienceRecallBank,
    OdooSkillOptEnvAdapter,
)
from sidecar.odoo_rpc_client import OdooConnectionConfig, OdooSkillForgeClient
from sidecar.pg_sandbox import PostgresSandboxConfig, PostgresSandboxManager


def test_01_pg_sandbox_blocks_production_names():
    for bad_name in ("esenssi_prod", "odoo_production", "live_db", "custom_erp"):
        cfg = PostgresSandboxConfig(
            template_db=bad_name,
            dry_run=True,
            production_blocklist=("custom_erp",),
        )
        mgr = PostgresSandboxManager(cfg)
        blocked = False
        try:
            with mgr.ephemeral_db():
                pass
        except PermissionError:
            blocked = True
        assert blocked, f"Expected PermissionError for {bad_name}"


def test_02_pg_sandbox_lifecycle_and_guaranteed_teardown_on_error():
    cfg = PostgresSandboxConfig(template_db="odoo20_sandbox_tpl", dry_run=True)
    mgr = PostgresSandboxManager(cfg)
    clone_seen = None
    try:
        with mgr.ephemeral_db() as db_name:
            clone_seen = db_name
            raise RuntimeError("Simulated crash inside replay")
    except RuntimeError:
        pass

    assert clone_seen and clone_seen.startswith("sf_replay_")
    assert len(mgr.executed_sql) == 2
    assert f'CREATE DATABASE "{clone_seen}" TEMPLATE "odoo20_sandbox_tpl";' == mgr.executed_sql[0]
    assert f'DROP DATABASE IF EXISTS "{clone_seen}" WITH (FORCE);' == mgr.executed_sql[1]


def test_03_prioritized_experience_recall_orders_by_human_override_and_error():
    bank = ExperienceRecallBank()
    bank.add(
        ExperienceItem(
            task_id="easy_ok",
            skill_code="esenssi_fee",
            category="fee_quote",
            request_text="Simple quote",
            payload={},
            r_biz=1.0,
            human_corrected=False,
            amount_eur=200.0,
            age_days=10.0,
        )
    )
    bank.add(
        ExperienceItem(
            task_id="critical_human_override",
            skill_code="esenssi_fee",
            category="fee_quote",
            request_text="VIP quote corrected by manager",
            payload={},
            r_biz=0.0,
            human_corrected=True,
            amount_eur=15000.0,
            age_days=0.5,
            is_critical=True,
        )
    )
    recalled = bank.recall(k=1, skill_code="esenssi_fee")
    assert len(recalled) == 1
    assert recalled[0].task_id == "critical_human_override"


def test_04_diverse_dream_rollouts_k5_and_contrastive_pairs():
    mgr = PostgresSandboxManager(PostgresSandboxConfig(dry_run=True))
    adapter = OdooSkillOptEnvAdapter(sandbox=mgr)
    item = ExperienceItem(
        task_id="esenssi_fee_01",
        skill_code="esenssi_fee",
        category="fee_quote",
        request_text="Prepare 1000 EUR quote",
        payload={
            "operation": "create",
            "target_model": "sale.order",
            "arguments": {"quoted_price_eur": 1000.0, "unit_cost_eur": 750.0, "discount_pct": 5.0},
        },
        r_biz=0.2,
        human_corrected=True,
        amount_eur=1000.0,
    )
    skill_bundle = {
        "code": "esenssi_fee",
        "risk_class": "R1",
        "skill_markdown": "Basic quoting instructions",
        "slow_update_block": "",
        "contract": {"min_fee_margin_pct": 20.0, "max_discount_pct": 15.0},
        "content_sha256": "deadbeef",
    }
    samples = adapter.run_dream_rollouts(item, skill_bundle, k=5, base_seed=42)
    assert len(samples) == 5
    # Verify all K=5 rollouts had distinct seeds and temperatures (no single-sample collapse)
    assert len({s.seed for s in samples}) == 5
    assert len({s.temperature for s in samples}) == 5
    assert len({s.r_biz for s in samples}) >= 2
    pairs = adapter.extract_contrastive_pairs(samples, min_gap=0.05)
    assert len(pairs) == 1
    assert pairs[0].good.r_biz > pairs[0].bad.r_biz


def test_05_odoo_rpc_client_builds_valid_jsonrpc2_payload():
    client = OdooSkillForgeClient(OdooConnectionConfig(base_url="http://localhost:8069", database="odoo20_dev"))
    p1 = client.build_jsonrpc_payload({"limit": 50})
    p2 = client.build_jsonrpc_payload({"code": "esenssi_fee"})
    assert p1["jsonrpc"] == "2.0"
    assert p1["method"] == "call"
    assert p1["id"] == 1 and p2["id"] == 2


if __name__ == "__main__":
    for fn in [
        test_01_pg_sandbox_blocks_production_names,
        test_02_pg_sandbox_lifecycle_and_guaranteed_teardown_on_error,
        test_03_prioritized_experience_recall_orders_by_human_override_and_error,
        test_04_diverse_dream_rollouts_k5_and_contrastive_pairs,
        test_05_odoo_rpc_client_builds_valid_jsonrpc2_payload,
    ]:
        fn()
        print("PASS:", fn.__name__)
    print("ALL 5 PIEZA 3 SOTA TESTS PASSED")

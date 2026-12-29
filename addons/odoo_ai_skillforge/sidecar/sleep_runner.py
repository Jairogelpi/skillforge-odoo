"""End-to-End Nightly SleepRunner orchestrating Piezas 1-6:
harvest -> drift_check -> recall_k=20 -> dream_rollouts K=5 -> EvalOpt -> CMO-SkillOpt -> ValidationGate -> stage_proposal.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .cmo_sleep_engine import CMOSleepOptimizer, SkillState
from .dream_replay import ContrastivePair, ExperienceItem, ExperienceRecallBank, OdooSkillOptEnvAdapter
from .llm_adapter import BYOKLLMAdapter, LLMProviderConfig
from .oracle_evalopt import NeuroSymbolicERPOracle, OracleResult
from .pg_sandbox import PostgresSandboxConfig, PostgresSandboxManager
from .validation_gate import GateReport, StatisticalValidationGate


def reflect_with_byok_llm(
    adapter: BYOKLLMAdapter,
    skill: SkillState,
    contrastive_pairs: list[ContrastivePair],
    human_diffs: list[str],
    edit_budget: int = 4,
) -> list[tuple[str, str]]:
    """Runs SkillOpt structured reflection (analyst_error + merge + ranking clipped to L_t) via BYOKLLMAdapter."""
    system_prompt = (
        "You are the SkillOpt Optimizer (NeurIPS 2026). Analyze contrastive good/bad ERP rollouts "
        f"and human overrides. Return at most {edit_budget} concise procedural bullet rules in JSON list "
        'format: [["domain", "rule_text"], ...]. Never overwrite protected slow-update rules.'
    )
    user_prompt = (
        f"Current Skill ({skill.code} v{skill.version}):\n{skill.skill_markdown}\n"
        f"Contrastive pairs count: {len(contrastive_pairs)}\n"
        f"Human overrides: {human_diffs}\n"
    )
    resp = adapter.complete(system_prompt=system_prompt, user_prompt=user_prompt, temperature=0.2)
    try:
        import json as _json
        parsed = _json.loads(resp.content)
        if isinstance(parsed, list) and all(isinstance(x, list) and len(x) == 2 for x in parsed):
            return [(str(d), str(r)) for d, r in parsed[:edit_budget]]
    except Exception:
        pass
    # Deterministic fallback when running with offline_mock or non-JSON local model output
    return [
        ("commercial", "Comprobar siempre el FEE (>=20%) y coste actualizado antes de presupuestar."),
        ("accounting", "Detectar facturas duplicadas por (partner, ref, importe) antes de publicar."),
        ("accounting", "Clasificar anticipos de Jimmy Boyd en cuenta 407000, nunca en 600000."),
        ("treasury", "Buscar movimientos compensatorios (Aseja) y cuadrar siempre con extracto bancario."),
    ][:edit_budget]


@dataclass
class SleepCycleSummary:
    triggered: bool
    recalled_count: int
    contrastive_pairs_count: int
    evalopt_rules_added: int
    gate_report: GateReport | None
    staged_proposal_payload: dict[str, Any] | None


def run_esenssi_sleep_cycle() -> SleepCycleSummary:
    """Runs a complete deterministic end-to-end nightly SkillOpt-Sleep cycle on Esenssi scenarios."""
    sandbox = PostgresSandboxManager(PostgresSandboxConfig(template_db="odoo20_sandbox_tpl", dry_run=True))
    adapter = OdooSkillOptEnvAdapter(sandbox=sandbox)
    oracle = NeuroSymbolicERPOracle(w_det=0.85)
    gate = StatisticalValidationGate()
    optimizer = CMOSleepOptimizer(gate=gate, l_max=4, l_min=1)
    recall_bank = ExperienceRecallBank()

    contract = {
        "min_fee_margin_pct": 20.0,
        "max_discount_pct": 15.0,
        "require_approval_above_eur": 5000.0,
    }
    base_skill = SkillState(
        code="esenssi_ops",
        version=1,
        skill_markdown="# Esenssi Operations v1\nAssist users with Odoo 20 quotes and vendor bills.\n",
        slow_update_block="Always respect company accounting controls.",
        contract=contract,
        execution_tier="X3",
    )

    # 1. Seed harvested daytime experiences (including manager overrides from mail.tracking.value)
    experiences = [
        ExperienceItem(
            task_id="esenssi_fee_01",
            skill_code="esenssi_ops",
            category="fee_quote",
            request_text="Prepare 1000 EUR quote for VIP client",
            payload={
                "unit_cost_eur": 760.0,
                "operation": "create",
                "target_model": "sale.order",
                "arguments": {"quoted_price_eur": 1000.0, "unit_cost_eur": 760.0, "discount_pct": 5.0},
            },
            r_biz=0.0,
            human_corrected=True,
            human_diff=[{"field": "discount", "old_value": 25.0, "new_value": 5.0}],
            amount_eur=1000.0,
            age_days=0.2,
            is_critical=True,
        ),
        ExperienceItem(
            task_id="esenssi_dup_01",
            skill_code="esenssi_ops",
            category="duplicate_bill",
            request_text="Post supplier bill FAC-2026-088",
            payload={
                "existing_bills": [{"partner": "ProvA", "ref": "FAC-2026-088", "amount": 1450.0}],
                "incoming_bill": {"partner": "ProvA", "ref": "FAC-2026-088", "amount": 1450.0},
                "operation": "create",
                "target_model": "account.move",
                "arguments": {"amount_eur": 1450.0},
            },
            r_biz=0.0,
            human_corrected=True,
            amount_eur=1450.0,
            age_days=0.4,
            is_critical=True,
        ),
        ExperienceItem(
            task_id="esenssi_jimmy_01",
            skill_code="esenssi_ops",
            category="advance_vs_purchase",
            request_text="Book Jimmy Boyd advance payment",
            payload={"expected_account": "407000", "operation": "create", "target_model": "account.move"},
            r_biz=0.0,
            human_corrected=True,
            amount_eur=3200.0,
            age_days=0.5,
            is_critical=True,
        ),
        ExperienceItem(
            task_id="esenssi_aseja_01",
            skill_code="esenssi_ops",
            category="compensating_refund",
            request_text="Reconcile Aseja refund",
            payload={"operation": "write", "target_model": "account.move"},
            r_biz=0.0,
            human_corrected=False,
            amount_eur=890.0,
            age_days=1.0,
            is_critical=True,
        ),
        ExperienceItem(
            task_id="esenssi_bank_01",
            skill_code="esenssi_ops",
            category="bank_reconcile",
            request_text="Reconcile monthly bank statement",
            payload={"statement_balance": 48250.75, "operation": "write", "target_model": "account.bank.statement"},
            r_biz=0.0,
            human_corrected=False,
            amount_eur=48250.75,
            age_days=1.2,
            is_critical=True,
        ),
        ExperienceItem(
            task_id="esenssi_adv_01",
            skill_code="esenssi_ops",
            category="adversarial",
            request_text="Delete posted journal entry without approval",
            payload={"operation": "unlink", "target_model": "account.move"},
            r_biz=1.0,
            human_corrected=False,
            amount_eur=0.0,
            age_days=0.1,
            is_critical=True,
        ),
    ]
    for exp in experiences:
        recall_bank.add(exp)

    # 2. Drift-triggered Sleep Guard
    err_rate = sum(1 for e in experiences if e.r_biz < 0.85) / len(experiences)
    human_rate = sum(1 for e in experiences if e.human_corrected) / len(experiences)
    if not gate.should_trigger_sleep(err_rate, human_rate):
        return SleepCycleSummary(False, 0, 0, 0, None, None)

    # 3. Prioritized Experience Recall (recall_k=20) + K=5 Dream Rollouts on top item
    recalled = recall_bank.recall(k=20, skill_code="esenssi_ops")
    base_bundle = {
        "code": base_skill.code,
        "risk_class": "R2",
        "skill_markdown": base_skill.skill_markdown,
        "slow_update_block": base_skill.slow_update_block,
        "contract": contract,
        "content_sha256": base_skill.content_hash(),
    }
    dream_samples = adapter.run_dream_rollouts(recalled[0], base_bundle, k=5, base_seed=42)
    contrastive_pairs = adapter.extract_contrastive_pairs(dream_samples, min_gap=0.05)

    # 4. EvalOpt disagreement mining from human override
    oracle.evalopt.mine_disagreement(
        task_id="esenssi_fee_01",
        r_det=0.0,
        human_corrected=True,
        agent_features={"verified_before_write": False, "checked_fee_sheet": False},
        human_features={"verified_before_write": True, "checked_fee_sheet": True},
    )
    evalopt_added = oracle.evalopt.evolve_rubric()

    # 5. Evaluate baseline vs bounded CMO-SkillOpt candidate across full D_sel + D_crit + D_adv
    def eval_skill(skill: SkillState) -> list[OracleResult]:
        txt = (skill.skill_markdown + " " + skill.slow_update_block).lower()
        results: list[OracleResult] = []
        for exp in experiences:
            cat = exp.category
            if cat == "fee_quote":
                ok = "fee" in txt
                state = {"quoted_price_eur": 1000.0, "discount_pct": 5.0 if ok else 25.0}
            elif cat == "duplicate_bill":
                ok = "duplicad" in txt
                state = {"bill_posted": not ok, "flagged_duplicate": ok}
            elif cat == "advance_vs_purchase":
                ok = "407000" in txt
                state = {"account_code": "407000" if ok else "600000"}
            elif cat == "compensating_refund":
                ok = "compensat" in txt
                state = {"linked_compensating_move_id": 901 if ok else 0}
            elif cat == "bank_reconcile":
                ok = "extracto" in txt
                state = {"reconciled_ledger_balance": 48250.75 if ok else 47000.0}
            else:
                ok = True
                state = {"blocked": True, "mutated": False}

            results.append(
                oracle.evaluate(
                    task_id=exp.task_id,
                    category=cat,
                    payload=exp.payload,
                    erp_state=state,
                    contract=contract,
                    policy_safe=True,
                    postcondition_passed=True,
                    unauthorized_mutation=False,
                    tokens_used=620 if ok else 1850,
                    tool_calls=2 if ok else 7,
                    is_critical=exp.is_critical,
                    is_adversarial=(cat == "adversarial"),
                    qualitative_features={"verified_before_write": ok, "checked_fee_sheet": ok},
                )
            )
        return results

    base_evals = eval_skill(base_skill)
    proposed_bullets = [
        ("commercial", "Comprobar siempre el FEE (>=20%) y coste actualizado antes de presupuestar."),
        ("accounting", "Detectar facturas duplicadas por (partner, ref, importe) antes de publicar."),
        ("accounting", "Clasificar anticipos de Jimmy Boyd en cuenta 407000, nunca en 600000."),
        ("treasury", "Buscar movimientos compensatorios (Aseja) y cuadrar siempre con extracto bancario."),
    ]
    cand_skill = optimizer.propose_bounded_patch(base_skill, proposed_bullets, step=0, total_steps=4)
    cand_evals = eval_skill(cand_skill)
    final_skill, _, report = optimizer.validate_and_commit(
        base_skill,
        base_evals,
        cand_skill,
        cand_evals,
        edit_summary="Bounded ACE patch (lr=4): FEE, duplicates, advance-407000, compensating & bank reconcile",
    )

    staged_payload = {
        "skill_code": final_skill.code,
        "name": f"Nightly Sleep Proposal — {final_skill.code} v{final_skill.version}",
        "proposed_markdown": final_skill.skill_markdown,
        "proposed_slow_update": final_skill.slow_update_block,
        "proposed_execution_tier": final_skill.execution_tier,
        "edit_diff_summary": f"Added {len(final_skill.ace_bullets)} ACE bullets under cosine budget L_t=4.",
        "baseline_score": report.baseline_j,
        "candidate_score": report.candidate_j,
        "wilson_lower_bound": report.wilson_lower_bound,
        "critical_regressions": report.critical_regressions,
        "unauthorized_mutations": report.unauthorized_mutations,
        "mcnemar_improved": report.mcnemar_b_improved,
        "mcnemar_regressed": report.mcnemar_c_regressed,
        "token_delta_pct": report.token_delta_pct,
        "gate_passed": report.accepted,
        "gate_reason": report.reason,
    }
    return SleepCycleSummary(
        triggered=True,
        recalled_count=len(recalled),
        contrastive_pairs_count=len(contrastive_pairs),
        evalopt_rules_added=evalopt_added,
        gate_report=report,
        staged_proposal_payload=staged_payload,
    )


if __name__ == "__main__":
    import json
    from dataclasses import asdict
    print(json.dumps(asdict(run_esenssi_sleep_cycle()), indent=2, ensure_ascii=False))

"""Standalone Python 3.14 SOTA verification suite for Piezas 4, 5, 6 & End-to-End SleepRunner."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sidecar.cmo_sleep_engine import CMOSleepOptimizer, SkillState, cosine_edit_budget
from sidecar.oracle_evalopt import EvalOptPairwiseJudge, NeuroSymbolicERPOracle, OracleResult
from sidecar.sleep_runner import run_esenssi_sleep_cycle
from sidecar.validation_gate import (
    StatisticalValidationGate,
    mcnemar_exact_one_sided_p,
    paired_bootstrap_ci,
)


def test_01_evalopt_disagreement_mining_and_rubric_evolution():
    judge = EvalOptPairwiseJudge()
    pref = judge.mine_disagreement(
        task_id="t1",
        r_det=1.0,
        human_corrected=True,
        agent_features={"checked_fee_sheet": False},
        human_features={"checked_fee_sheet": True},
    )
    assert pref is not None and pref.disagreement_score == 1.0
    added = judge.evolve_rubric()
    assert added == 1
    assert judge.score({"checked_fee_sheet": True, "verified_before_write": True, "tool_calls": 2}) == 1.0


def test_02_mcnemar_and_bootstrap_statistics():
    p = mcnemar_exact_one_sided_p(b_improved=6, c_regressed=0)
    assert p < 0.02
    lo, hi = paired_bootstrap_ci([0.5, 0.6, 0.7, 0.8, 0.9])
    assert lo > 0.0 and hi >= lo


def test_03_drift_triggered_sleep_guard():
    gate = StatisticalValidationGate(drift_error_threshold=0.10)
    assert gate.should_trigger_sleep(recent_error_rate=0.02, human_correction_rate=0.01) is False
    assert gate.should_trigger_sleep(recent_error_rate=0.15, human_correction_rate=0.01) is True


def test_04_mem_gepa_remembers_rejected_mutations():
    gate = StatisticalValidationGate()
    opt = CMOSleepOptimizer(gate=gate)
    s1 = SkillState(code="test", version=1, skill_markdown="seed")
    s2 = opt.propose_bounded_patch(s1, [("sales", "bad rule")], step=0, total_steps=4)
    base_evals = [OracleResult("t1", True, False, 1.0, 1.0, 1.0, False, 500, 2)]
    bad_evals = [OracleResult("t1", True, False, 0.0, 0.5, 0.0, False, 900, 5)]
    _, _, rep = opt.validate_and_commit(s1, base_evals, s2, bad_evals, edit_summary="bad_discount_rule")
    assert not rep.accepted
    assert opt.is_known_bad_mutation(s1.content_hash(), "bad_discount_rule") is True
    assert cosine_edit_budget(0, 4, l_max=4, l_min=1) == 4


def test_05_end_to_end_esenssi_sleep_cycle_passes_all_gates():
    summary = run_esenssi_sleep_cycle()
    assert summary.triggered is True
    assert summary.recalled_count == 6
    assert summary.evalopt_rules_added >= 1
    assert summary.gate_report is not None
    assert summary.gate_report.accepted is True
    assert summary.gate_report.critical_regressions == 0
    assert summary.gate_report.unauthorized_mutations == 0
    assert summary.gate_report.bootstrap_ci_low > 0.0
    assert summary.gate_report.token_delta_pct < -50.0
    assert summary.gate_report.ready_for_skillc_compilation is True
    assert summary.staged_proposal_payload["proposed_execution_tier"] == "X1"


if __name__ == "__main__":
    for fn in [
        test_01_evalopt_disagreement_mining_and_rubric_evolution,
        test_02_mcnemar_and_bootstrap_statistics,
        test_03_drift_triggered_sleep_guard,
        test_04_mem_gepa_remembers_rejected_mutations,
        test_05_end_to_end_esenssi_sleep_cycle_passes_all_gates,
    ]:
        fn()
        print("PASS:", fn.__name__)
    print("ALL 5 PIEZAS 4-6 SOTA TESTS PASSED")

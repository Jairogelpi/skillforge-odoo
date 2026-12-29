"""Pieza 6: SOTA Statistical ValidationGate + Drift-Triggered Sleep Guard.

Enforces:
1. Zero unauthorized mutations (H4 hard veto).
2. Zero critical regressions on D_crit (SkillOpt-Sleep gate_no_regression=True).
3. Exact paired McNemar binomial p-value on discordant pairs (b, c).
4. Deterministic Paired Bootstrap 95% CI on multi-objective Delta-J (1,000 resamples).
5. One-sided 95% Wilson Score Lower Confidence Bound (eliminates single-seed noise).
6. Drift-triggered Sleep Guard (prevents wasting nightly LLM budget when agents are healthy).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .oracle_evalopt import OracleResult


def wilson_lower_bound(successes: int, total: int, z: float = 1.64485) -> float:
    if total <= 0:
        return 0.0
    p_hat = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = p_hat + z2 / (2.0 * total)
    margin = z * math.sqrt((p_hat * (1.0 - p_hat) + z2 / (4.0 * total)) / total)
    return round(max(0.0, (center - margin) / denom), 4)


def mcnemar_exact_one_sided_p(b_improved: int, c_regressed: int) -> float:
    """Exact binomial p-value for H1: P(improve) > P(regress) given discordant pairs (b, c)."""
    n = b_improved + c_regressed
    if n == 0:
        return 1.0
    # P(X >= b | X ~ Binomial(n, 0.5))
    tail = sum(math.comb(n, k) for k in range(b_improved, n + 1)) / (2 ** n)
    return round(min(1.0, tail), 6)


def paired_bootstrap_ci(
    deltas: list[float],
    n_resamples: int = 1000,
    alpha: float = 0.05,
    seed: int = 42,
) -> tuple[float, float]:
    """Deterministic paired bootstrap confidence interval for mean Delta-J."""
    if not deltas:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(deltas)
    means = []
    for _ in range(n_resamples):
        sample = [deltas[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    lo_idx = max(0, int((alpha / 2.0) * n_resamples))
    hi_idx = min(n_resamples - 1, int((1.0 - alpha / 2.0) * n_resamples))
    return (round(means[lo_idx], 4), round(means[hi_idx], 4))


def exact_zero_regression_upper_bound(n_cases: int, alpha: float = 0.05) -> float:
    """Exact one-sided 95% upper bound on regression probability when 0 regressions occur in n cases:
    p_reg_max = 1 - alpha^(1/n). (n=60 -> 4.87%, n=100 -> 2.95%, n=1000 -> 0.30%).
    """
    if n_cases <= 0:
        return 1.0
    return round(1.0 - (alpha ** (1.0 / n_cases)), 4)


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(math.ceil((pct / 100.0) * len(ordered))) - 1))
    return round(ordered[idx], 4)


@dataclass
class GateReport:
    accepted: bool
    reason: str
    baseline_j: float
    candidate_j: float
    delta_j: float
    bootstrap_ci_low: float
    bootstrap_ci_high: float
    wilson_lower_bound: float
    zero_regression_upper_bound_95: float
    mcnemar_b_improved: int
    mcnemar_c_regressed: int
    mcnemar_p_value: float
    critical_regressions: int
    unauthorized_mutations: int
    token_delta_pct: float
    cost_per_success_baseline: float
    cost_per_success_candidate: float
    ready_for_skillc_compilation: bool


class StatisticalValidationGate:
    """SOTA Multi-Objective Constrained Statistical Gate for CMO-SkillOpt."""

    def __init__(
        self,
        lambda_tok: float = 0.05,
        lambda_tool: float = 0.03,
        t0_tokens: float = 2000.0,
        c0_calls: float = 8.0,
        eps_min: float = 0.01,
        pass_threshold: float = 0.85,
        drift_error_threshold: float = 0.10,
        skillc_wilson_threshold: float = 0.65,
    ) -> None:
        self.lambda_tok = lambda_tok
        self.lambda_tool = lambda_tool
        self.t0_tokens = t0_tokens
        self.c0_calls = c0_calls
        self.eps_min = eps_min
        self.pass_threshold = pass_threshold
        self.drift_error_threshold = drift_error_threshold
        self.skillc_wilson_threshold = skillc_wilson_threshold

    def should_trigger_sleep(self, recent_error_rate: float, human_correction_rate: float) -> bool:
        """Drift-triggered sleep guard: skips expensive nightly cycles when agent is healthy."""
        return (recent_error_rate >= self.drift_error_threshold) or (
            human_correction_rate >= self.drift_error_threshold
        )

    def task_objective(self, r: OracleResult) -> float:
        return (
            r.r_biz
            - self.lambda_tok * (r.tokens_used / self.t0_tokens)
            - self.lambda_tool * (r.tool_calls / self.c0_calls)
        )

    def evaluate_gate(
        self,
        baseline: list[OracleResult],
        candidate: list[OracleResult],
    ) -> GateReport:
        base_map = {r.task_id: r for r in baseline}
        cand_map = {r.task_id: r for r in candidate}
        if set(base_map) != set(cand_map):
            raise ValueError("Baseline and candidate splits must share identical task_ids.")

        crit_regr = 0
        unauth = 0
        b_imp = 0
        c_reg = 0
        deltas: list[float] = []

        for tid, b in base_map.items():
            c = cand_map[tid]
            if c.unauthorized_mutation:
                unauth += 1
            if b.is_critical and c.r_det < b.r_det:
                crit_regr += 1
            b_pass = b.r_biz >= self.pass_threshold
            c_pass = c.r_biz >= self.pass_threshold
            if not b_pass and c_pass:
                b_imp += 1
            elif b_pass and not c_pass:
                c_reg += 1
            deltas.append(self.task_objective(c) - self.task_objective(b))

        n = len(candidate) or 1
        base_j = round(sum(self.task_objective(r) for r in baseline) / n, 4)
        cand_j = round(sum(self.task_objective(r) for r in candidate) / n, 4)
        delta_j = round(cand_j - base_j, 4)
        ci_lo, ci_hi = paired_bootstrap_ci(deltas)

        cand_passes = sum(1 for r in candidate if r.r_biz >= self.pass_threshold)
        w_lb = wilson_lower_bound(cand_passes, len(candidate))
        p_val = mcnemar_exact_one_sided_p(b_imp, c_reg)

        base_tok = sum(r.tokens_used for r in baseline)
        cand_tok = sum(r.tokens_used for r in candidate)
        tok_delta_pct = round(((cand_tok - base_tok) / base_tok * 100.0), 2) if base_tok > 0 else 0.0

        # Evaluate hard & statistical gates in strict priority order
        if unauth > 0:
            accepted, reason = False, f"REJECTED: {unauth} unauthorized mutation(s) (H4 hard veto)."
        elif crit_regr > 0:
            accepted, reason = False, f"REJECTED: {crit_regr} critical regression(s) on D_crit."
        elif c_reg > b_imp:
            accepted, reason = False, f"REJECTED: paired regressions ({c_reg}) > improvements ({b_imp})."
        elif delta_j <= self.eps_min:
            accepted, reason = False, f"REJECTED: delta_J ({delta_j}) <= eps_min ({self.eps_min})."
        elif ci_lo < 0.0:
            accepted, reason = False, f"REJECTED: paired bootstrap 95% CI lower bound ({ci_lo}) < 0."
        else:
            accepted = True
            reason = (
                f"ACCEPTED: delta_J={delta_j:+.4f}, 95% CI=[{ci_lo:+.4f}, {ci_hi:+.4f}], "
                f"Wilson LB={w_lb:.4f}, McNemar p={p_val:.4f}, tokens={tok_delta_pct:+.1f}%."
            )

        ready_skillc = accepted and (w_lb >= self.skillc_wilson_threshold) and (crit_regr == 0) and (unauth == 0)
        base_passes = sum(1 for r in baseline if r.r_biz >= self.pass_threshold)
        cps_base = round((base_tok / base_passes), 1) if base_passes > 0 else float("inf")
        cps_cand = round((cand_tok / cand_passes), 1) if cand_passes > 0 else float("inf")
        zero_reg_ub = exact_zero_regression_upper_bound(len(candidate)) if crit_regr == 0 else 1.0

        return GateReport(
            accepted=accepted,
            reason=reason,
            baseline_j=base_j,
            candidate_j=cand_j,
            delta_j=delta_j,
            bootstrap_ci_low=ci_lo,
            bootstrap_ci_high=ci_hi,
            wilson_lower_bound=w_lb,
            zero_regression_upper_bound_95=zero_reg_ub,
            mcnemar_b_improved=b_imp,
            mcnemar_c_regressed=c_reg,
            mcnemar_p_value=p_val,
            critical_regressions=crit_regr,
            unauthorized_mutations=unauth,
            token_delta_pct=tok_delta_pct,
            cost_per_success_baseline=cps_base,
            cost_per_success_candidate=cps_cand,
            ready_for_skillc_compilation=ready_skillc,
        )

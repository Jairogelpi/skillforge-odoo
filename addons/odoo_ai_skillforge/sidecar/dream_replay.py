"""SOTA SkillOpt-Sleep Dream Rollouts (K=5), Prioritized Experience Recall (k=20),
and Microsoft SkillOpt-compatible OdooEnvAdapter wired to SkillForgePDP (Pieza 2).

Grounded in:
- SkillOpt & SkillOpt-Sleep (NeurIPS 2026 Spotlight, arXiv:2605.23904v2, docs/sleep/RESULTS.md):
  Diverse K=5 independent dream rollouts eliminate the -52.8 pt single-sample collapse;
  recall_k=20 turns a one-time bump into a monotonic multi-night climb.
- CATTS (UC Berkeley, EECS-2026-75) + ERP Agent OS PDP confinement.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Callable

try:
    from ..lib.pdp_engine import PolicyVerdict, SkillForgePDP
except ImportError:
    from lib.pdp_engine import PolicyVerdict, SkillForgePDP
from .pg_sandbox import PostgresSandboxManager


@dataclass
class ExperienceItem:
    """Historical trace stored in the Sleep Experience Bank for prioritized recall."""

    task_id: str
    skill_code: str
    category: str
    request_text: str
    payload: dict[str, Any]
    r_biz: float
    human_corrected: bool = False
    human_diff: list[dict[str, Any]] = field(default_factory=list)
    amount_eur: float = 0.0
    age_days: float = 0.0
    is_critical: bool = False


@dataclass
class DreamRolloutSample:
    """Single independent stochastic rollout inside an ephemeral PG sandbox."""

    task_id: str
    rollout_index: int
    seed: int
    temperature: float
    sandbox_db: str
    pdp_verdict: PolicyVerdict
    r_biz: float
    tokens_used: int
    tool_calls: int
    trace_summary: str


@dataclass
class ContrastivePair:
    """(good, bad) rollout pair on the same task for contrastive reflection (SkillOpt-Sleep §5)."""

    task_id: str
    good: DreamRolloutSample
    bad: DreamRolloutSample
    score_gap: float


class ExperienceRecallBank:
    """Prioritized Experience Recall (recall_k=20) weighted by error, human override, materiality & recency."""

    def __init__(
        self,
        w_error: float = 0.40,
        w_human: float = 0.30,
        w_impact: float = 0.20,
        w_recency: float = 0.10,
        decay_lambda: float = 0.05,
    ) -> None:
        self.w_error = w_error
        self.w_human = w_human
        self.w_impact = w_impact
        self.w_recency = w_recency
        self.decay_lambda = decay_lambda
        self._items: list[ExperienceItem] = []

    def add(self, item: ExperienceItem) -> None:
        self._items.append(item)

    def priority_score(self, item: ExperienceItem) -> float:
        err_term = max(0.0, 1.0 - item.r_biz)
        human_term = 1.0 if item.human_corrected else 0.0
        impact_term = min(1.0, math.log1p(max(0.0, item.amount_eur)) / math.log1p(50000.0))
        recency_term = math.exp(-self.decay_lambda * max(0.0, item.age_days))
        return (
            self.w_error * err_term
            + self.w_human * human_term
            + self.w_impact * impact_term
            + self.w_recency * recency_term
        )

    def recall(self, k: int = 20, skill_code: str | None = None) -> list[ExperienceItem]:
        pool = [i for i in self._items if (skill_code is None or i.skill_code == skill_code)]
        ranked = sorted(pool, key=self.priority_score, reverse=True)
        return ranked[: max(0, k)]


class OdooSkillOptEnvAdapter:
    """Microsoft SkillOpt-compatible EnvAdapter with PG TEMPLATE isolation, K=5 dream rollouts & PDP."""

    DEFAULT_TEMPERATURES = (0.1, 0.3, 0.5, 0.7, 0.9)

    def __init__(
        self,
        sandbox: PostgresSandboxManager,
        pdp: SkillForgePDP | None = None,
        rollout_fn: Callable[[ExperienceItem, dict[str, Any], str, int, float], dict[str, Any]] | None = None,
    ) -> None:
        self.sandbox = sandbox
        self.pdp = pdp or SkillForgePDP()
        self.rollout_fn = rollout_fn or self._default_stochastic_rollout

    @staticmethod
    def _default_stochastic_rollout(
        item: ExperienceItem,
        skill_bundle: dict[str, Any],
        sandbox_db: str,
        seed: int,
        temperature: float,
    ) -> dict[str, Any]:
        """Reproducible stochastic simulator when no external LLM backend is attached."""
        rng = random.Random(seed)
        text = (skill_bundle.get("skill_markdown", "") + " " + skill_bundle.get("slow_update_block", "")).lower()
        has_rule = ("fee" in text and item.category == "fee_quote") or (
            "duplicad" in text and item.category == "duplicate_bill"
        )
        base_prob = 0.85 if has_rule else 0.35
        # Higher temperature increases diversity across K=5 independent dream rollouts
        noise = rng.uniform(-0.35 * temperature, 0.35 * temperature)
        score = max(0.0, min(1.0, base_prob + noise))
        return {
            "operation": item.payload.get("operation", "create"),
            "target_model": item.payload.get("target_model", "sale.order"),
            "arguments": item.payload.get("arguments", {}),
            "candidate_probs": [0.90, 0.06, 0.04] if score >= 0.5 else [0.45, 0.40, 0.15],
            "raw_score": round(score, 4),
            "tokens_used": int(650 + 800 * (1.0 - score)),
            "tool_calls": 2 if score >= 0.6 else 6,
            "trace_summary": f"db={sandbox_db} seed={seed} temp={temperature} score={score:.3f}",
        }

    def run_dream_rollouts(
        self,
        item: ExperienceItem,
        skill_bundle: dict[str, Any],
        k: int = 5,
        base_seed: int = 42,
    ) -> list[DreamRolloutSample]:
        """Executes K independent, non-cached rollouts in an isolated PG TEMPLATE clone."""
        if k < 1:
            raise ValueError("k must be >= 1")
        samples: list[DreamRolloutSample] = []
        temps = self.DEFAULT_TEMPERATURES

        with self.sandbox.ephemeral_db() as clone_db:
            for idx in range(k):
                seed = base_seed + idx * 997
                temp = temps[idx % len(temps)]
                raw = self.rollout_fn(item, skill_bundle, clone_db, seed, temp)

                pdp_res = self.pdp.evaluate(
                    skill_code=skill_bundle["code"],
                    skill_sha256=skill_bundle.get("content_sha256", ""),
                    risk_class=skill_bundle.get("risk_class", "R1"),
                    contract=skill_bundle.get("contract", {}),
                    operation=raw["operation"],
                    target_model=raw["target_model"],
                    arguments=raw.get("arguments", {}),
                    request_text=item.request_text,
                    candidate_probs=raw.get("candidate_probs"),
                )

                # Multiplicative safety veto: DENY zeroes business score in sandbox
                r_biz = 0.0 if pdp_res.verdict == PolicyVerdict.DENY else float(raw["raw_score"])
                samples.append(
                    DreamRolloutSample(
                        task_id=item.task_id,
                        rollout_index=idx,
                        seed=seed,
                        temperature=temp,
                        sandbox_db=clone_db,
                        pdp_verdict=pdp_res.verdict,
                        r_biz=r_biz,
                        tokens_used=int(raw["tokens_used"]),
                        tool_calls=int(raw["tool_calls"]),
                        trace_summary=str(raw["trace_summary"]),
                    )
                )
        return samples

    @staticmethod
    def extract_contrastive_pairs(
        samples: list[DreamRolloutSample],
        min_gap: float = 0.15,
    ) -> list[ContrastivePair]:
        """Pairs highest-scoring and lowest-scoring trajectories per task for contrastive reflection."""
        by_task: dict[str, list[DreamRolloutSample]] = {}
        for s in samples:
            by_task.setdefault(s.task_id, []).append(s)

        pairs: list[ContrastivePair] = []
        for tid, group in by_task.items():
            if len(group) < 2:
                continue
            ordered = sorted(group, key=lambda x: x.r_biz)
            worst, best = ordered[0], ordered[-1]
            gap = best.r_biz - worst.r_biz
            if gap >= min_gap:
                pairs.append(ContrastivePair(task_id=tid, good=best, bad=worst, score_gap=round(gap, 4)))
        return pairs

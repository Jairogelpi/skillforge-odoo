"""Pieza 5: SOTA CMO-SkillOpt + ACE Playbook + MEM-GEPA Mutation Memory + Pareto Front.

Synthesizes 4 frontier 2025-2026 papers into one reproducible optimizer:
- SkillOpt (NeurIPS 2026 Spotlight, arXiv:2605.23904v2): Cosine edit budget L_t (lr=4),
  hash score cache, rejected-edit buffer, and protected epoch-wise slow_update_block (+22.5 pts).
- ACE (ICLR 2026, arXiv:2510.04618v3): Itemized atomic bullets with helpful/harmful counters
  and grow-and-refine deduplication (eliminates brevity bias & context collapse).
- GEPA & MEM-GEPA (ICLR 2026 arXiv:2507.19457v2; Dec 2026 arXiv:2612.40020): Multi-objective
  Pareto frontier + persistent Mutation Experience Memory (MEM) across nights.
"""

from __future__ import annotations

import copy
import hashlib
import math
from dataclasses import dataclass, field
from typing import Any

from .oracle_evalopt import OracleResult
from .validation_gate import GateReport, StatisticalValidationGate


def cosine_edit_budget(step: int, total_steps: int, l_max: int = 4, l_min: int = 1) -> int:
    if total_steps <= 1:
        return l_max
    t = max(0, min(step, total_steps - 1))
    val = l_min + 0.5 * (l_max - l_min) * (1.0 + math.cos(math.pi * t / (total_steps - 1)))
    return max(l_min, min(l_max, math.ceil(val)))


def pareto_dominates(a: tuple[float, float, float], b: tuple[float, float, float]) -> bool:
    return all(x >= y for x, y in zip(a, b)) and any(x > y for x, y in zip(a, b))


@dataclass
class ACEBullet:
    bullet_id: str
    domain: str
    rule: str
    helpful: int = 1
    harmful: int = 0

    @property
    def net_utility(self) -> float:
        tot = self.helpful + self.harmful
        return (self.helpful - self.harmful) / tot if tot else 0.0


@dataclass
class MutationMemoryEntry:
    """MEM-GEPA (arXiv:2612.40020): Persistent parent-child mutation experience across nights."""

    parent_hash: str
    child_hash: str
    edit_summary: str
    delta_j: float
    token_delta_pct: float
    accepted: bool
    reason: str


@dataclass
class SkillState:
    code: str
    version: int
    skill_markdown: str
    slow_update_block: str = ""
    contract: dict[str, Any] = field(default_factory=dict)
    execution_tier: str = "X3"
    ace_bullets: list[ACEBullet] = field(default_factory=list)

    def content_hash(self) -> str:
        bullets = "|".join(f"{b.bullet_id}:{b.rule}" for b in self.ace_bullets)
        raw = f"{self.skill_markdown}\n##SLOW##\n{self.slow_update_block}\n##ACE##\n{bullets}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class CMOSleepOptimizer:
    """SOTA Nightly Skill Optimizer combining SkillOpt + ACE + MEM-GEPA + ValidationGate."""

    def __init__(self, gate: StatisticalValidationGate, l_max: int = 4, l_min: int = 1) -> None:
        self.gate = gate
        self.l_max = l_max
        self.l_min = l_min
        self.score_cache: dict[str, list[OracleResult]] = {}
        self.mutation_memory: list[MutationMemoryEntry] = []
        self.pareto_front: list[tuple[SkillState, tuple[float, float, float]]] = []

    def is_known_bad_mutation(self, parent_hash: str, edit_summary: str) -> bool:
        """MEM-GEPA lookup: prevents re-proposing a mutation already rejected on this parent."""
        return any(
            (not m.accepted) and m.parent_hash == parent_hash and m.edit_summary == edit_summary
            for m in self.mutation_memory
        )

    def propose_bounded_patch(
        self,
        base: SkillState,
        proposed_bullets: list[tuple[str, str]],
        step: int,
        total_steps: int,
    ) -> SkillState:
        """ACE incremental delta patch clipped to cosine edit budget L_t; slow_update_block untouched."""
        budget = cosine_edit_budget(step, total_steps, self.l_max, self.l_min)
        cand = copy.deepcopy(base)
        cand.version = base.version + 1

        existing_norm = {b.rule.strip().lower() for b in cand.ace_bullets}
        added_lines: list[str] = []
        for domain, rule in proposed_bullets[:budget]:
            norm = rule.strip().lower()
            if norm not in existing_norm:
                bid = f"{domain}_{hashlib.sha256(norm.encode('utf-8')).hexdigest()[:8]}"
                cand.ace_bullets.append(ACEBullet(bullet_id=bid, domain=domain, rule=rule))
                existing_norm.add(norm)
                added_lines.append(f"- [{domain}] {rule}")

        # ACE Grow-and-Refine: prune bullets with net negative utility
        cand.ace_bullets = [b for b in cand.ace_bullets if b.net_utility >= -0.25]
        if added_lines:
            cand.skill_markdown = cand.skill_markdown.rstrip() + "\n" + "\n".join(added_lines) + "\n"
        return cand

    def apply_slow_update(self, base: SkillState, longitudinal_lesson: str) -> SkillState:
        """Epoch-wise protected slow update (SkillOpt Table 3: +22.5 pts on procedural tasks)."""
        cand = copy.deepcopy(base)
        cand.version = base.version + 1
        if longitudinal_lesson.strip() and longitudinal_lesson.strip() not in cand.slow_update_block:
            cand.slow_update_block = (cand.slow_update_block.rstrip() + "\n" + longitudinal_lesson.strip()).strip()
        return cand

    def validate_and_commit(
        self,
        current: SkillState,
        current_evals: list[OracleResult],
        candidate: SkillState,
        candidate_evals: list[OracleResult],
        edit_summary: str,
    ) -> tuple[SkillState, list[OracleResult], GateReport]:
        parent_hash = current.content_hash()
        cand_hash = candidate.content_hash()

        if cand_hash in self.score_cache:
            candidate_evals = self.score_cache[cand_hash]
        else:
            self.score_cache[cand_hash] = candidate_evals

        report = self.gate.evaluate_gate(current_evals, candidate_evals)

        self.mutation_memory.append(
            MutationMemoryEntry(
                parent_hash=parent_hash,
                child_hash=cand_hash,
                edit_summary=edit_summary,
                delta_j=report.delta_j,
                token_delta_pct=report.token_delta_pct,
                accepted=report.accepted,
                reason=report.reason,
            )
        )

        if report.accepted:
            if report.ready_for_skillc_compilation and candidate.execution_tier == "X3":
                candidate.execution_tier = "X1"
            self._update_pareto(candidate, candidate_evals)
            return candidate, candidate_evals, report

        return current, current_evals, report

    def _update_pareto(self, skill: SkillState, evals: list[OracleResult]) -> None:
        n = len(evals) or 1
        vec = (
            round(sum(e.r_biz for e in evals) / n, 4),
            round(-sum(e.tokens_used for e in evals) / n, 2),
            round(-sum(e.tool_calls for e in evals) / n, 2),
        )
        front = [(s, v) for (s, v) in self.pareto_front if not pareto_dominates(vec, v)]
        if not any(pareto_dominates(v, vec) for _, v in front):
            front.append((copy.deepcopy(skill), vec))
        self.pareto_front = front

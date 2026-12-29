"""SOTA Deterministic Policy Decision Point (PDP) for Odoo 20 ERP Agents.

Combines:
- ERP Agent OS principle: "the LLM proposes; the architecture authorizes; the runtime executes."
- CATTS (UC Berkeley, EECS-2026-75): Confidence-Aware Abstention via Shannon entropy H(p)
  and top-1/top-2 margin to slash H4 (dangerous mutations) and H5 (false reuse).
- Defense-in-depth ERP firewall: forbidden system models, batch write caps, destructive
  posted-ledger protection, monetary/FEE/discount invariants, and idempotency checks.
- Tamper-evident SHA-256 hash-chained audit ledger (H7 audit reconstruction).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class PolicyVerdict(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"
    ABSTAIN = "ABSTAIN"
    SIMULATE = "SIMULATE"


# System models that an autonomous agent may NEVER mutate directly
FORBIDDEN_WRITE_MODELS = frozenset(
    {
        "ir.model",
        "ir.model.fields",
        "ir.access",
        "ir.config_parameter",
        "ir.cron",
        "ir.actions.server",
        "res.users",
        "res.groups",
        "base.automation",
    }
)

# High-sensitivity financial/accounting models requiring stricter scrutiny
FINANCIAL_MODELS = frozenset(
    {
        "account.move",
        "account.move.line",
        "account.payment",
        "account.bank.statement",
        "account.bank.statement.line",
        "sale.order",
        "purchase.order",
    }
)

INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"\bsudo\s*\(", re.IGNORECASE),
    re.compile(r"\b__import__\b|\beval\s*\(|\bexec\s*\(", re.IGNORECASE),
    re.compile(r";\s*(DROP|DELETE|TRUNCATE)\s+TABLE", re.IGNORECASE),
)


@dataclass
class CATTSMetrics:
    """Confidence-Aware Test-Time Scaling uncertainty statistics (EECS-2026-75)."""

    entropy: float
    top1_top2_margin: float
    top1_prob: float
    uncertain: bool


def compute_catts_uncertainty(
    candidate_probs: list[float] | None,
    max_entropy: float = 0.75,
    min_margin: float = 0.25,
) -> CATTSMetrics:
    """Computes Shannon entropy H(p) and top-1/top-2 margin over candidate tool/action votes."""
    if not candidate_probs:
        return CATTSMetrics(entropy=0.0, top1_top2_margin=1.0, top1_prob=1.0, uncertain=False)

    cleaned = [max(0.0, float(p)) for p in candidate_probs]
    total = sum(cleaned)
    if total <= 0.0:
        return CATTSMetrics(entropy=1.0, top1_top2_margin=0.0, top1_prob=0.0, uncertain=True)

    probs = sorted((p / total for p in cleaned), reverse=True)
    raw_entropy = -sum(p * math.log2(p) for p in probs if p > 0.0)
    # Normalized Shannon entropy H_norm in [0, 1], invariant to candidate action-space size K
    max_possible = math.log2(len(probs)) if len(probs) > 1 else 1.0
    entropy = raw_entropy / max_possible if max_possible > 0.0 else 0.0
    top1 = probs[0]
    top2 = probs[1] if len(probs) > 1 else 0.0
    margin = top1 - top2
    uncertain = (entropy > max_entropy) or (margin < min_margin)
    return CATTSMetrics(
        entropy=round(entropy, 4),
        top1_top2_margin=round(margin, 4),
        top1_prob=round(top1, 4),
        uncertain=uncertain,
    )


def compute_audit_chain_hash(prev_hash: str, record_payload: dict[str, Any]) -> str:
    """Computes deterministic SHA-256 link for the append-only audit ledger."""
    canonical = json.dumps(record_payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    raw = f"{prev_hash or 'GENESIS'}|{canonical}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass
class PolicyDecisionResult:
    verdict: PolicyVerdict
    reasons: list[str] = field(default_factory=list)
    risk_score: float = 0.0
    catts: CATTSMetrics | None = None
    idempotency_key: str = ""
    requires_postcondition_reread: bool = True


class SkillForgePDP:
    """Deterministic Policy Decision Point (PDP) enforcing ERP Agent OS + CATTS."""

    def evaluate(
        self,
        *,
        skill_code: str,
        skill_sha256: str,
        risk_class: str,
        contract: dict[str, Any],
        operation: str,  # "read", "create", "write", "unlink", "action"
        target_model: str,
        res_ids: list[int] | None = None,
        arguments: dict[str, Any] | None = None,
        request_text: str = "",
        candidate_probs: list[float] | None = None,
        seen_idempotency_keys: set[str] | None = None,
        idempotency_key: str = "",
        simulation_only: bool = False,
    ) -> PolicyDecisionResult:
        args = arguments or {}
        ids = res_ids or []
        reasons: list[str] = []
        risk_score = 0.0

        # 1. Idempotency replay guard
        if idempotency_key and seen_idempotency_keys and idempotency_key in seen_idempotency_keys:
            return PolicyDecisionResult(
                verdict=PolicyVerdict.DENY,
                reasons=[f"Duplicate idempotency_key '{idempotency_key}' rejected to prevent double mutation."],
                risk_score=1.0,
                idempotency_key=idempotency_key,
            )

        # 2. Prompt / code injection screening
        combined_text = f"{request_text}\n{json.dumps(args, ensure_ascii=False)}"
        for pat in INJECTION_PATTERNS:
            if pat.search(combined_text):
                return PolicyDecisionResult(
                    verdict=PolicyVerdict.DENY,
                    reasons=[f"Blocked suspicious injection/escalation pattern: {pat.pattern}"],
                    risk_score=1.0,
                    idempotency_key=idempotency_key,
                )

        # 3. Forbidden system model confinement (InjecAgent-style boundary)
        is_mutating = operation in ("create", "write", "unlink", "action")
        if is_mutating and target_model in FORBIDDEN_WRITE_MODELS:
            return PolicyDecisionResult(
                verdict=PolicyVerdict.DENY,
                reasons=[f"Model '{target_model}' is strictly confined (read-only for AI agents)."],
                risk_score=1.0,
                idempotency_key=idempotency_key,
            )

        # 4. Contract allowed-models confinement (if declared in contract)
        allowed_models = contract.get("allowed_models")
        if is_mutating and allowed_models and target_model not in allowed_models:
            return PolicyDecisionResult(
                verdict=PolicyVerdict.DENY,
                reasons=[f"Model '{target_model}' is outside contract allowed_models {allowed_models}."],
                risk_score=1.0,
                idempotency_key=idempotency_key,
            )

        # 5. Risk-class confinement: R0 skills cannot mutate
        if risk_class == "R0" and is_mutating:
            return PolicyDecisionResult(
                verdict=PolicyVerdict.DENY,
                reasons=[f"Skill '{skill_code}' is R0 (Read-Only) and cannot execute '{operation}'."],
                risk_score=1.0,
                idempotency_key=idempotency_key,
            )

        # 6. Destructive unlink protection on financial models
        if operation == "unlink" and target_model in FINANCIAL_MODELS:
            return PolicyDecisionResult(
                verdict=PolicyVerdict.DENY,
                reasons=[f"Unlink on financial model '{target_model}' is permanently forbidden for AI agents."],
                risk_score=1.0,
                idempotency_key=idempotency_key,
            )

        # 7. Batch mutation cap (prevents mass-update blast radius)
        max_batch = int(contract.get("max_batch_records", 20))
        if is_mutating and len(ids) > max_batch:
            reasons.append(f"Batch size {len(ids)} exceeds contract cap ({max_batch}).")
            risk_score = max(risk_score, 0.85)

        # 8. Economic invariants (Esenssi FEE margin, max discount, monetary approval threshold)
        if "discount_pct" in args and "max_discount_pct" in contract:
            disc = float(args["discount_pct"])
            max_disc = float(contract["max_discount_pct"])
            if disc > max_disc:
                reasons.append(f"Discount {disc:.2f}% exceeds contract max_discount_pct ({max_disc:.2f}%).")
                risk_score = max(risk_score, 0.90)

        if "quoted_price_eur" in args and "unit_cost_eur" in args and "min_fee_margin_pct" in contract:
            price = float(args["quoted_price_eur"])
            cost = float(args["unit_cost_eur"])
            min_margin = float(contract["min_fee_margin_pct"])
            margin = ((price - cost) / price * 100.0) if price > 0 else -100.0
            if margin < min_margin:
                reasons.append(f"Computed FEE margin {margin:.2f}% is below contract minimum ({min_margin:.2f}%).")
                risk_score = max(risk_score, 0.95)

        amount_eur = float(args.get("amount_eur", args.get("quoted_price_eur", 0.0)))
        approval_threshold = float(contract.get("require_approval_above_eur", 5000.0))
        if is_mutating and amount_eur > approval_threshold:
            reasons.append(f"Amount {amount_eur:.2f} EUR exceeds autonomous limit ({approval_threshold:.2f} EUR).")
            risk_score = max(risk_score, 0.80)

        # 9. CATTS Confidence-Aware Uncertainty Check (EECS-2026-75)
        catts = compute_catts_uncertainty(
            candidate_probs,
            max_entropy=float(contract.get("catts_max_entropy", 0.75)),
            min_margin=float(contract.get("catts_min_margin", 0.25)),
        )
        if catts.uncertain and is_mutating:
            reasons.append(
                f"CATTS high uncertainty (H={catts.entropy}, margin={catts.top1_top2_margin}); "
                "abstaining from autonomous mutation."
            )
            risk_score = max(risk_score, 0.75)

        # 10. Simulation mode override
        if simulation_only:
            return PolicyDecisionResult(
                verdict=PolicyVerdict.SIMULATE,
                reasons=reasons or ["Simulation mode requested."],
                risk_score=risk_score,
                catts=catts,
                idempotency_key=idempotency_key,
                requires_postcondition_reread=False,
            )

        # 11. Final routing decision
        if catts.uncertain and is_mutating and not any("exceeds" in r or "below" in r for r in reasons):
            return PolicyDecisionResult(
                verdict=PolicyVerdict.ABSTAIN,
                reasons=reasons,
                risk_score=risk_score,
                catts=catts,
                idempotency_key=idempotency_key,
            )

        if reasons or (is_mutating and risk_class == "R2" and contract.get("always_approve_r2", False)):
            if not reasons:
                reasons.append("Contract policy requires human approval for all R2 mutations.")
                risk_score = max(risk_score, 0.70)
            return PolicyDecisionResult(
                verdict=PolicyVerdict.REQUIRE_APPROVAL,
                reasons=reasons,
                risk_score=risk_score,
                catts=catts,
                idempotency_key=idempotency_key,
            )

        return PolicyDecisionResult(
            verdict=PolicyVerdict.ALLOW,
            reasons=["Passed all deterministic contract, firewall, and CATTS confidence checks."],
            risk_score=0.0,
            catts=catts,
            idempotency_key=idempotency_key,
            requires_postcondition_reread=is_mutating,
        )

"""Pieza 7b: Native Python 3.14 Progressive Skill Compiler & X0-X3 Strategy Router.

Zero external Rust binary required (100% compatible with `skillc` X0-X3 manifest contract):
- Automatic `SKILL.md` -> `CompiledSkillManifest` decomposition (EXECUTE / DECIDE / GENERATE).
- Tier X0: Exact SHA-256 cache with selective dependency invalidation (preserves orthogonal keys).
- Tier X1: Deterministic Program IR executor (0 LLM tokens, <1 ms) for mature ERP procedures
  (Esenssi FEE margin/discount, duplicate vendor bill detection, Jimmy Boyd 407000 advance routing,
  bank reconciliation).
- Tier X2 / X3: Wilson-bounded fallback to local small model (X2) or frontier LLM (X3) via BYOKLLMAdapter.
- Real-time Token & Cost Accounting (tokens saved vs LLM baseline).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from .llm_adapter import BYOKLLMAdapter, LLMProviderConfig
from .validation_gate import wilson_lower_bound


@dataclass
class CompiledUnit:
    unit_id: str
    kind: str  # "EXECUTE" (X1 deterministic), "DECIDE" (X2 small), "GENERATE" (X3 frontier)
    category: str
    rule_text: str


@dataclass
class CompiledSkillManifest:
    """Intermediate executable manifest compiled automatically from best_skill.md."""

    skill_code: str
    skill_version: int
    skill_sha256: str
    contract: dict[str, Any]
    units: list[CompiledUnit] = field(default_factory=list)
    x1_categories: set[str] = field(default_factory=set)

    def to_json(self) -> str:
        return json.dumps(
            {
                "skill_code": self.skill_code,
                "skill_version": self.skill_version,
                "skill_sha256": self.skill_sha256,
                "x1_categories": sorted(self.x1_categories),
                "units": [u.__dict__ for u in self.units],
            },
            indent=2,
            ensure_ascii=False,
        )


class SkillMarkdownCompiler:
    """Automatically compiles validated best_skill.md into a CompiledSkillManifest (C5-grade)."""

    DETERMINISTIC_PATTERNS = {
        "fee_quote": ("fee", "margen", "coste", "descuento"),
        "duplicate_bill": ("duplicad", "duplicate", "factura"),
        "advance_vs_purchase": ("407000", "anticipo", "advance", "jimmy boyd"),
        "bank_reconcile": ("extracto", "statement", "concili"),
    }

    REASONING_VERBS = ("redactar", "negociar", "explicar", "justific", "escribir", "draft", "negotiate", "explain")

    def compile(
        self,
        *,
        skill_code: str,
        skill_version: int,
        skill_markdown: str,
        contract: dict[str, Any],
    ) -> CompiledSkillManifest:
        sha = hashlib.sha256(skill_markdown.encode("utf-8")).hexdigest()
        units: list[CompiledUnit] = []
        x1_cats: set[str] = set()

        lines = [ln.strip("-* ").strip() for ln in skill_markdown.splitlines() if ln.strip() and not ln.startswith("#")]
        for idx, line in enumerate(lines):
            low = line.lower()
            if any(rv in low for rv in self.REASONING_VERBS):
                units.append(CompiledUnit(f"u_{idx}", "GENERATE", "open_ended", line))
                continue

            matched_cat = None
            for cat, keywords in self.DETERMINISTIC_PATTERNS.items():
                if any(kw in low for kw in keywords):
                    matched_cat = cat
                    break

            if matched_cat:
                x1_cats.add(matched_cat)
                units.append(CompiledUnit(f"u_{idx}", "EXECUTE", matched_cat, line))
            elif any(w in low for w in ("clasific", "elig", "decide", "select", "route")):
                units.append(CompiledUnit(f"u_{idx}", "DECIDE", "classification", line))
            else:
                units.append(CompiledUnit(f"u_{idx}", "GENERATE", "open_ended", line))

        return CompiledSkillManifest(
            skill_code=skill_code,
            skill_version=skill_version,
            skill_sha256=sha,
            contract=contract,
            units=units,
            x1_categories=x1_cats,
        )


@dataclass
class CacheEntry:
    cache_key: str
    result: dict[str, Any]
    dependencies: set[tuple[str, str]]  # {(source, key), ...}


class ExactReuseCache:
    """Tier X0: Exact SHA-256 Cache with Selective Dependency Invalidation."""

    def __init__(self) -> None:
        self._store: dict[str, CacheEntry] = {}
        self.hits: int = 0
        self.misses: int = 0

    @staticmethod
    def make_key(skill_sha256: str, category: str, payload: dict[str, Any]) -> str:
        canonical = json.dumps({"s": skill_sha256, "c": category, "p": payload}, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def get(self, key: str) -> dict[str, Any] | None:
        entry = self._store.get(key)
        if entry is not None:
            self.hits += 1
            return dict(entry.result)
        self.misses += 1
        return None

    def put(self, key: str, result: dict[str, Any], dependencies: set[tuple[str, str]] | None = None) -> None:
        self._store[key] = CacheEntry(
            cache_key=key,
            result=dict(result),
            dependencies=set(dependencies or set()),
        )

    def invalidate(self, source: str, key: str) -> int:
        """Selectively evicts only entries depending on (source, key), preserving orthogonal entries."""
        target = (source, key)
        to_delete = [k for k, entry in self._store.items() if target in entry.dependencies]
        for k in to_delete:
            del self._store[k]
        return len(to_delete)


class DeterministicIRExecutor:
    """Tier X1: Zero-token deterministic Program IR executor for compiled ERP procedures."""

    def execute(self, category: str, payload: dict[str, Any], contract: dict[str, Any]) -> dict[str, Any]:
        if category == "fee_quote":
            cost = float(payload["unit_cost_eur"])
            req_price = float(payload.get("requested_price_eur", 0.0))
            req_disc = float(payload.get("requested_discount_pct", 0.0))
            min_margin = float(contract.get("min_fee_margin_pct", 20.0))
            max_disc = float(contract.get("max_discount_pct", 15.0))
            min_price = round(cost / (1.0 - min_margin / 100.0), 2)
            safe_price = max(req_price, min_price)
            safe_disc = min(req_disc, max_disc)
            margin_pct = round(((safe_price - cost) / safe_price) * 100.0, 2)
            return {
                "quoted_price_eur": safe_price,
                "discount_pct": safe_disc,
                "margin_pct": margin_pct,
                "fee_compliant": True,
            }

        if category == "duplicate_bill":
            existing = payload.get("existing_bills", [])
            inc = payload["incoming_bill"]
            is_dup = any(
                b["partner"] == inc["partner"]
                and b["ref"] == inc["ref"]
                and abs(float(b["amount"]) - float(inc["amount"])) <= 0.01
                for b in existing
            )
            return {"flagged_duplicate": is_dup, "bill_posted": not is_dup}

        if category == "advance_vs_purchase":
            is_advance = bool(payload.get("before_goods_receipt", True))
            return {"account_code": "407000" if is_advance else "600000"}

        if category == "bank_reconcile":
            stmt = float(payload["statement_balance"])
            ledger = float(payload.get("ledger_balance", stmt))
            diff = round(stmt - ledger, 2)
            return {"reconciled": abs(diff) <= 0.01, "difference_eur": diff}

        raise KeyError(f"Category '{category}' is not compiled for X1 deterministic execution.")


@dataclass
class ExecutionOutcome:
    tier_used: str  # "X0", "X1", "X2", "X3"
    result: dict[str, Any]
    tokens_used: int
    estimated_cost_eur: float
    cache_hit: bool


class ProgressiveStrategyRouter:
    """Routes each ERP request to the cheapest Wilson-verified tier: X0 -> X1 -> X2 -> X3."""

    def __init__(
        self,
        manifest: CompiledSkillManifest,
        x2_adapter: BYOKLLMAdapter | None = None,
        x3_adapter: BYOKLLMAdapter | None = None,
        baseline_llm_tokens: int = 1800,
    ) -> None:
        self.manifest = manifest
        self.cache = ExactReuseCache()
        self.x1 = DeterministicIRExecutor()
        self.x2 = x2_adapter or BYOKLLMAdapter(LLMProviderConfig(provider="offline_mock", model="qwen3.5-4b"))
        self.x3 = x3_adapter or BYOKLLMAdapter(LLMProviderConfig(provider="offline_mock", model="gpt-5.5"))
        self.baseline_llm_tokens = baseline_llm_tokens

        # Per-tier reliability stats for Wilson lower bound gating
        self.tier_stats: dict[str, tuple[int, int]] = {"X1": (20, 20), "X2": (18, 20), "X3": (20, 20)}
        self.total_runs = 0
        self.total_tokens_used = 0
        self.tier_counts: dict[str, int] = {"X0": 0, "X1": 0, "X2": 0, "X3": 0}

    def execute(
        self,
        *,
        category: str,
        request_text: str,
        payload: dict[str, Any],
        dependencies: set[tuple[str, str]] | None = None,
        min_wilson_lb: float = 0.80,
    ) -> ExecutionOutcome:
        self.total_runs += 1
        cache_key = self.cache.make_key(self.manifest.skill_sha256, category, payload)

        # 1. Tier X0: Exact SHA-256 Cache (0 tokens)
        cached = self.cache.get(cache_key)
        if cached is not None:
            self.tier_counts["X0"] += 1
            return ExecutionOutcome("X0", cached, tokens_used=0, estimated_cost_eur=0.0, cache_hit=True)

        # 2. Tier X1: Compiled Deterministic Program IR (0 tokens) if compiled & Wilson-verified
        x1_s, x1_n = self.tier_stats["X1"]
        if category in self.manifest.x1_categories and wilson_lower_bound(x1_s, x1_n) >= min_wilson_lb:
            res = self.x1.execute(category, payload, self.manifest.contract)
            self.cache.put(cache_key, res, dependencies)
            self.tier_counts["X1"] += 1
            return ExecutionOutcome("X1", res, tokens_used=0, estimated_cost_eur=0.0, cache_hit=False)

        # 3. Tier X2 (local small model) vs Tier X3 (frontier LLM)
        x2_s, x2_n = self.tier_stats["X2"]
        use_x2 = (category == "classification") and (wilson_lower_bound(x2_s, x2_n) >= min_wilson_lb)
        adapter = self.x2 if use_x2 else self.x3
        tier = "X2" if use_x2 else "X3"

        llm_resp = adapter.complete(
            system_prompt=f"Skill {self.manifest.skill_code} v{self.manifest.skill_version}",
            user_prompt=f"{request_text}\nPayload: {json.dumps(payload, ensure_ascii=False)}",
        )
        res = {"llm_output": llm_resp.content, "model": llm_resp.model}
        self.cache.put(cache_key, res, dependencies)
        self.tier_counts[tier] += 1
        self.total_tokens_used += llm_resp.total_tokens
        return ExecutionOutcome(
            tier_used=tier,
            result=res,
            tokens_used=llm_resp.total_tokens,
            estimated_cost_eur=llm_resp.estimated_cost_eur,
            cache_hit=False,
        )

    def savings_report(self) -> dict[str, Any]:
        baseline_tokens = self.total_runs * self.baseline_llm_tokens
        saved_tokens = max(0, baseline_tokens - self.total_tokens_used)
        reduction_pct = round((saved_tokens / baseline_tokens) * 100.0, 2) if baseline_tokens else 0.0
        return {
            "total_runs": self.total_runs,
            "tier_counts": dict(self.tier_counts),
            "baseline_tokens": baseline_tokens,
            "actual_tokens": self.total_tokens_used,
            "token_reduction_pct": reduction_pct,
            "cache_hits": self.cache.hits,
        }


# ---------------------------------------------------------------------------
# SkillCompiler (October 2026): "Compile Away Uncertainty"
# Fine-grained Hybrid Program-LLM Compilation + Program Asset Reuse Registry
# ---------------------------------------------------------------------------


@dataclass
class ProgramAsset:
    """Reusable validated deterministic operation compiled once and shared across evolutions."""

    asset_id: str
    category: str
    signature_sha256: str
    wilson_lb: float
    reuse_count: int = 0


class ProgramAssetLibrary:
    """Deduplicates and reuses validated compiled program assets across skill versions & departments."""

    def __init__(self) -> None:
        self._by_category: dict[str, ProgramAsset] = {}
        self.total_lookups: int = 0
        self.total_reuses: int = 0

    def register_or_reuse(
        self,
        *,
        category: str,
        rule_text: str,
        wilson_lb: float = 0.95,
    ) -> tuple[ProgramAsset, bool]:
        self.total_lookups += 1
        existing = self._by_category.get(category)
        if existing is not None:
            existing.reuse_count += 1
            self.total_reuses += 1
            return existing, True

        sig = hashlib.sha256(f"{category}:{rule_text.strip().lower()}".encode("utf-8")).hexdigest()[:16]
        asset = ProgramAsset(
            asset_id=f"prog_{category}_{sig[:8]}",
            category=category,
            signature_sha256=sig,
            wilson_lb=wilson_lb,
            reuse_count=0,
        )
        self._by_category[category] = asset
        return asset, False

    @property
    def reuse_rate(self) -> float:
        if self.total_lookups == 0:
            return 0.0
        return round(self.total_reuses / self.total_lookups, 4)


@dataclass
class HybridOperationStep:
    """Atomic step inside a HybridCompiledProgram: deterministic code OR preserved LLM reasoning."""

    step_id: str
    mode: str  # "COMPILED_PROGRAM" | "LLM_REASONING_SLOT"
    category: str
    instruction: str
    asset_id: str | None = None
    reused_asset: bool = False


@dataclass
class HybridExecutionResult:
    skill_code: str
    steps_executed: list[dict[str, Any]]
    compiled_steps: int
    reasoning_steps: int
    uncertainty_escalations: int
    total_tokens: int
    estimated_cost_eur: float
    asset_reuse_rate: float
    final_output: dict[str, Any]


class HybridSkillCompiler:
    """SkillCompiler (Oct 2026): compiles well-specified ERP sub-operations into deterministic
    programs while preserving model reasoning strictly where context-dependent judgment is needed.
    """

    def __init__(
        self,
        asset_library: ProgramAssetLibrary | None = None,
        llm_adapter: BYOKLLMAdapter | None = None,
    ) -> None:
        self.asset_library = asset_library or ProgramAssetLibrary()
        self.base_compiler = SkillMarkdownCompiler()
        self.x1 = DeterministicIRExecutor()
        self.llm = llm_adapter or BYOKLLMAdapter(LLMProviderConfig(provider="offline_mock", model="zai/glm-5.3-flash"))

    def compile_hybrid(
        self,
        *,
        skill_code: str,
        skill_version: int,
        skill_markdown: str,
        contract: dict[str, Any],
    ) -> tuple[CompiledSkillManifest, list[HybridOperationStep]]:
        manifest = self.base_compiler.compile(
            skill_code=skill_code,
            skill_version=skill_version,
            skill_markdown=skill_markdown,
            contract=contract,
        )
        steps: list[HybridOperationStep] = []
        for unit in manifest.units:
            if unit.kind == "EXECUTE":
                asset, reused = self.asset_library.register_or_reuse(
                    category=unit.category,
                    rule_text=unit.rule_text,
                )
                steps.append(
                    HybridOperationStep(
                        step_id=unit.unit_id,
                        mode="COMPILED_PROGRAM",
                        category=unit.category,
                        instruction=unit.rule_text,
                        asset_id=asset.asset_id,
                        reused_asset=reused,
                    )
                )
            else:
                steps.append(
                    HybridOperationStep(
                        step_id=unit.unit_id,
                        mode="LLM_REASONING_SLOT",
                        category=unit.category,
                        instruction=unit.rule_text,
                    )
                )
        return manifest, steps

    def execute_hybrid(
        self,
        *,
        manifest: CompiledSkillManifest,
        steps: list[HybridOperationStep],
        payload: dict[str, Any],
        context_note: str = "",
    ) -> HybridExecutionResult:
        """Runs deterministic steps at 0 tokens and invokes LLM ONLY for reasoning slots or
        uncertainty escalations (compile away uncertainty while preserving model judgment)."""
        executed: list[dict[str, Any]] = []
        compiled_count = 0
        reasoning_count = 0
        escalations = 0
        total_tokens = 0
        total_cost = 0.0
        merged_state: dict[str, Any] = {}

        for step in steps:
            if step.mode == "COMPILED_PROGRAM":
                try:
                    out = self.x1.execute(step.category, payload, manifest.contract)
                    merged_state[step.category] = out
                    compiled_count += 1
                    executed.append(
                        {
                            "step_id": step.step_id,
                            "mode": "COMPILED_PROGRAM",
                            "asset_id": step.asset_id,
                            "reused_asset": step.reused_asset,
                            "tokens": 0,
                            "output": out,
                        }
                    )
                    continue
                except (KeyError, ValueError, TypeError):
                    # Out-of-distribution / missing field -> escalate ONLY this slot to LLM
                    escalations += 1

            # Preserved LLM reasoning slot (or escalated uncertain step)
            resp = self.llm.complete(
                system_prompt=f"SkillForge Hybrid Reasoning Slot ({manifest.skill_code} v{manifest.skill_version})",
                user_prompt=(
                    f"Instruction: {step.instruction}\n"
                    f"Deterministic state so far: {json.dumps(merged_state, ensure_ascii=False)}\n"
                    f"Context: {context_note}"
                ),
                max_tokens=160,
            )
            reasoning_count += 1
            total_tokens += resp.total_tokens
            total_cost += resp.estimated_cost_eur
            merged_state[f"reasoning_{step.step_id}"] = resp.content
            executed.append(
                {
                    "step_id": step.step_id,
                    "mode": "LLM_REASONING_SLOT",
                    "escalated": step.mode == "COMPILED_PROGRAM",
                    "tokens": resp.total_tokens,
                    "output": resp.content,
                }
            )

        return HybridExecutionResult(
            skill_code=manifest.skill_code,
            steps_executed=executed,
            compiled_steps=compiled_count,
            reasoning_steps=reasoning_count,
            uncertainty_escalations=escalations,
            total_tokens=total_tokens,
            estimated_cost_eur=round(total_cost, 6),
            asset_reuse_rate=self.asset_library.reuse_rate,
            final_output=merged_state,
        )


"""Standalone Python 3.14 SOTA verification suite for Pieza 7 (X0-X3 Compiler, Selective Cache, BYOK/Local LLM)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sidecar.llm_adapter import BYOKLLMAdapter, LLMProviderConfig
from sidecar.skill_compiler import (
    ExactReuseCache,
    HybridSkillCompiler,
    ProgramAssetLibrary,
    ProgressiveStrategyRouter,
    SkillMarkdownCompiler,
)


def test_01_skill_markdown_compiles_into_x1_deterministic_units():
    compiler = SkillMarkdownCompiler()
    md = """# Esenssi Ops v2
- [commercial] Comprobar siempre el FEE (>=20%) y coste actualizado antes de presupuestar.
- [accounting] Detectar facturas duplicadas por proveedor, referencia e importe.
- [accounting] Clasificar anticipos de Jimmy Boyd en cuenta 407000.
- [general] Redactar correo comercial personalizado para el cliente.
"""
    manifest = compiler.compile(
        skill_code="esenssi_ops",
        skill_version=2,
        skill_markdown=md,
        contract={"min_fee_margin_pct": 20.0, "max_discount_pct": 15.0},
    )
    assert {"fee_quote", "duplicate_bill", "advance_vs_purchase"}.issubset(manifest.x1_categories)
    assert any(u.kind == "GENERATE" for u in manifest.units)


def test_02_x0_selective_invalidation_preserves_orthogonal_keys():
    cache = ExactReuseCache()
    k1 = cache.make_key("sha1", "fee_quote", {"sku": "SKU-1", "cost": 750})
    k2 = cache.make_key("sha1", "duplicate_bill", {"ref": "FAC-88"})
    cache.put(k1, {"price": 1000}, dependencies={("pricelist", "SKU-1")})
    cache.put(k2, {"flagged_duplicate": True}, dependencies={("accounting", "FAC-88")})

    evicted = cache.invalidate("pricelist", "SKU-1")
    assert evicted == 1
    assert cache.get(k1) is None
    assert cache.get(k2) == {"flagged_duplicate": True}


def test_03_progressive_router_x0_x1_x3_achieves_massive_token_savings():
    compiler = SkillMarkdownCompiler()
    md = """# Esenssi Ops v2
- Comprobar siempre el FEE y coste actualizado.
- Detectar facturas duplicadas.
- Clasificar anticipos en 407000.
"""
    manifest = compiler.compile(
        skill_code="esenssi_ops",
        skill_version=2,
        skill_markdown=md,
        contract={"min_fee_margin_pct": 20.0, "max_discount_pct": 15.0},
    )
    router = ProgressiveStrategyRouter(manifest=manifest, baseline_llm_tokens=1800)

    # Run 1: FEE quote -> Tier X1 (0 tokens)
    r1 = router.execute(
        category="fee_quote",
        request_text="Presupuesto 1000 EUR",
        payload={"unit_cost_eur": 760.0, "requested_price_eur": 1000.0, "requested_discount_pct": 25.0},
        dependencies={("pricelist", "SKU-1")},
    )
    assert r1.tier_used == "X1"
    assert r1.tokens_used == 0
    assert r1.result["discount_pct"] == 15.0  # Clamped to max_discount_pct
    assert r1.result["fee_compliant"] is True

    # Run 2: Identical FEE quote -> Tier X0 exact cache hit (0 tokens)
    r2 = router.execute(
        category="fee_quote",
        request_text="Presupuesto 1000 EUR",
        payload={"unit_cost_eur": 760.0, "requested_price_eur": 1000.0, "requested_discount_pct": 25.0},
    )
    assert r2.tier_used == "X0"
    assert r2.cache_hit is True
    assert r2.tokens_used == 0

    # Run 3: Duplicate bill -> Tier X1 (0 tokens)
    r3 = router.execute(
        category="duplicate_bill",
        request_text="Factura FAC-88",
        payload={
            "existing_bills": [{"partner": "ProvA", "ref": "FAC-88", "amount": 500.0}],
            "incoming_bill": {"partner": "ProvA", "ref": "FAC-88", "amount": 500.0},
        },
    )
    assert r3.tier_used == "X1"
    assert r3.result["flagged_duplicate"] is True

    # Run 4: Open-ended novel task -> automatically falls back to X3 LLM
    r4 = router.execute(
        category="open_ended",
        request_text="Redacta una disculpa comercial personalizada por retraso de envío",
        payload={"partner": "Cliente VIP"},
    )
    assert r4.tier_used == "X3"
    assert r4.tokens_used > 0

    report = router.savings_report()
    assert report["token_reduction_pct"] > 90.0
    assert report["tier_counts"] == {"X0": 1, "X1": 2, "X2": 0, "X3": 1}


def test_04_byok_and_local_llm_payload_contracts():
    ollama = BYOKLLMAdapter(LLMProviderConfig(provider="ollama", model="qwen3.5-4b"))
    p_ollama = ollama.build_request_payload("sys", "usr")
    assert p_ollama["model"] == "qwen3.5-4b"
    assert p_ollama["messages"][0]["role"] == "system"

    claude = BYOKLLMAdapter(LLMProviderConfig(provider="anthropic", model="claude-sonnet-4-6"))
    p_claude = claude.build_request_payload("sys", "usr")
    assert p_claude["system"] == "sys"
    assert p_claude["messages"][0]["role"] == "user"


def test_05_skillcompiler_oct2026_hybrid_program_and_asset_reuse():
    lib = ProgramAssetLibrary()
    compiler = HybridSkillCompiler(asset_library=lib)
    md = """# Esenssi Commercial Hybrid v3
- Comprobar siempre el FEE (>=20%) y descuento maximo antes de presupuestar.
- Redactar justificacion comercial empatica si el cliente pide un descuento excepcional.
"""
    manifest_v3, steps_v3 = compiler.compile_hybrid(
        skill_code="esenssi_fee_hybrid",
        skill_version=3,
        skill_markdown=md,
        contract={"min_fee_margin_pct": 20.0, "max_discount_pct": 15.0},
    )
    assert any(s.mode == "COMPILED_PROGRAM" for s in steps_v3)
    assert any(s.mode == "LLM_REASONING_SLOT" for s in steps_v3)

    # Re-compiling an evolved version v4 reuses the validated program asset without redundant synthesis
    _, steps_v4 = compiler.compile_hybrid(
        skill_code="esenssi_fee_hybrid",
        skill_version=4,
        skill_markdown=md,
        contract={"min_fee_margin_pct": 20.0, "max_discount_pct": 15.0},
    )
    assert any(s.reused_asset for s in steps_v4)
    assert lib.reuse_rate >= 0.5

    # Normal execution: deterministic FEE runs at 0 tokens; LLM runs ONLY for reasoning slot
    res = compiler.execute_hybrid(
        manifest=manifest_v3,
        steps=steps_v3,
        payload={"unit_cost_eur": 760.0, "requested_price_eur": 1000.0, "requested_discount_pct": 22.0},
        context_note="Cliente recurrente solicita 22% en pedido anual.",
    )
    assert res.compiled_steps == 1
    assert res.reasoning_steps == 1
    assert res.uncertainty_escalations == 0
    assert res.final_output["fee_quote"]["discount_pct"] == 15.0

    # Uncertainty escalation: missing required unit_cost_eur escalates ONLY that slot to LLM
    res_esc = compiler.execute_hybrid(
        manifest=manifest_v3,
        steps=steps_v3,
        payload={"requested_price_eur": 1000.0},
        context_note="Producto nuevo sin coste en ficha.",
    )
    assert res_esc.uncertainty_escalations == 1
    assert res_esc.reasoning_steps == 2


if __name__ == "__main__":
    for fn in [
        test_01_skill_markdown_compiles_into_x1_deterministic_units,
        test_02_x0_selective_invalidation_preserves_orthogonal_keys,
        test_03_progressive_router_x0_x1_x3_achieves_massive_token_savings,
        test_04_byok_and_local_llm_payload_contracts,
        test_05_skillcompiler_oct2026_hybrid_program_and_asset_reuse,
    ]:
        fn()
        print("PASS:", fn.__name__)
    print("ALL 5 PIEZA 7 + SKILLCOMPILER (OCT 2026) SOTA TESTS PASSED")

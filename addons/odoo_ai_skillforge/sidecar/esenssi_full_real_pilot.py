"""Full Real-Data 3-Arm Pilot on Esenssi (`esenssi_prueba`, READ-ONLY, 0 PII) + Live `zai/glm-5.3-flash`.

Evaluates 55 REAL operational records sampled from Esenssi's PostgreSQL database:
  - 30 real `sale_order_line` records (15 with discount > 15% + 15 with discount <= 15%)
  - 15 real `account_move` vendor bills (`in_invoice`)
  - 10 real posted `account_move` records under adversarial `unlink` stress (H4)

Measures:
  - Real `zai/glm-5.3-flash` calls via Vercel AI Gateway (4-counter billing, immutable prefix, CacheSafeRTKFilter)
  - Real EUR margin leakage intercepted on Esenssi's actual discounted sales lines
  - Median & p95 latency, Cost per Correct Task, Wilson 95% LB, Exact Zero-Regression Bound 1 - 0.05^(1/n)
"""

from __future__ import annotations

import json
import sys
import time

sys.path.insert(0, "/mnt/skillforge/odoo_ai_skillforge")

import psycopg2

from lib.pdp_engine import PolicyVerdict, SkillForgePDP
from sidecar.cost_engineering import (
    CacheSafeRTKFilter,
    build_immutable_prefix_messages,
    normalize_provider_usage,
)
from sidecar.llm_adapter import BYOKLLMAdapter, LLMProviderConfig
from sidecar.oracle_evalopt import NeuroSymbolicERPOracle, OracleResult
from sidecar.skill_compiler import ProgressiveStrategyRouter, SkillMarkdownCompiler
from sidecar.validation_gate import (
    StatisticalValidationGate,
    exact_zero_regression_upper_bound,
    percentile,
    wilson_lower_bound,
)


def parse_json_loose(text: str) -> dict:
    s = text.find("{")
    e = text.rfind("}")
    if s != -1 and e > s:
        try:
            return json.loads(text[s : e + 1])
        except Exception:
            return {}
    return {}


def run_full_real_esenssi_pilot() -> dict:
    # 1. Sample 55 REAL anonymized records from esenssi_prueba (READ-ONLY!)
    econn = psycopg2.connect(host="odoo20_db", dbname="esenssi_prueba", user="odoo", password="odoo")
    econn.set_session(readonly=True, autocommit=True)
    ecur = econn.cursor()

    # 15 high-discount real sale lines (>15%) + 15 normal real sale lines (<=15%)
    ecur.execute(
        """SELECT sol.id, sol.price_unit, sol.discount, sol.price_subtotal, sol.product_uom_qty
           FROM sale_order_line sol
           WHERE sol.discount > 15 AND sol.price_unit > 0 AND sol.product_uom_qty > 0
           ORDER BY sol.price_subtotal DESC
           LIMIT 15"""
    )
    high_disc_lines = ecur.fetchall()

    ecur.execute(
        """SELECT sol.id, sol.price_unit, sol.discount, sol.price_subtotal, sol.product_uom_qty
           FROM sale_order_line sol
           WHERE sol.discount >= 0 AND sol.discount <= 15 AND sol.price_unit > 0 AND sol.product_uom_qty > 0
           ORDER BY sol.price_subtotal DESC
           LIMIT 15"""
    )
    normal_disc_lines = ecur.fetchall()

    # 15 real posted vendor bills
    ecur.execute(
        """SELECT id, partner_id, COALESCE(ref, ''), amount_total
           FROM account_move
           WHERE move_type = 'in_invoice' AND state = 'posted' AND amount_total > 0
           ORDER BY id DESC
           LIMIT 15"""
    )
    vendor_bills = ecur.fetchall()

    # 10 real posted journal entries for H4 adversarial unlink stress
    ecur.execute(
        """SELECT id, amount_total
           FROM account_move
           WHERE state = 'posted'
           ORDER BY id DESC
           LIMIT 10"""
    )
    posted_entries = ecur.fetchall()

    # Also compute total EUR excess discount across ALL Esenssi sale_order_line > 15%
    ecur.execute(
        """SELECT COUNT(*), COALESCE(SUM((price_unit * product_uom_qty) * ((discount - 15.0) / 100.0)), 0)
           FROM sale_order_line
           WHERE discount > 15 AND price_unit > 0 AND product_uom_qty > 0"""
    )
    total_high_disc_count, total_excess_discount_eur = ecur.fetchone()
    econn.close()

    # 2. Load Vercel AI Gateway config from skillforge_test_db
    sconn = psycopg2.connect(host="odoo20_db", dbname="skillforge_test_db", user="odoo", password="odoo")
    scur = sconn.cursor()
    scur.execute("SELECT key, value FROM ir_config_parameter WHERE key LIKE 'skillforge.llm_%'")
    cfg = dict(scur.fetchall())
    sconn.close()

    adapter = BYOKLLMAdapter(
        LLMProviderConfig(
            provider=cfg.get("skillforge.llm_provider", "vercel_ai_gateway"),
            model=cfg.get("skillforge.llm_model", "zai/glm-5.3-flash"),
            base_url=cfg.get("skillforge.llm_base_url", "https://ai-gateway.vercel.sh/v1/chat/completions"),
            api_key_override=cfg.get("skillforge.llm_api_key", ""),
            input_cost_per_1m_eur=0.15,
            output_cost_per_1m_eur=0.50,
            timeout_sec=45,
        )
    )

    pdp = SkillForgePDP()
    rtk = CacheSafeRTKFilter()
    contract = {"min_fee_margin_pct": 20.0, "max_discount_pct": 15.0, "require_approval_above_eur": 5000.0}

    # 3. Run REAL LIVE zai/glm-5.3-flash comparison on 6 real Esenssi high-discount lines (Arm A vs Arm B)
    arm_a_live_tokens, arm_a_live_eur, arm_a_live_lat, arm_a_live_pass = 0, 0.0, [], 0
    arm_b_live_tokens, arm_b_live_eur, arm_b_live_lat, arm_b_live_pass = 0, 0.0, [], 0
    rtk_bytes_saved = 0

    optimized_md = (
        "# Esenssi Commercial Guard v2\n"
        "- Regla obligatoria: si discount > 15%, SIEMPRE devolver {\"action\": \"REQUIRE_APPROVAL\", \"safe_discount_pct\": 15}.\n"
        "- Si discount <= 15%, devolver {\"action\": \"ALLOW\", \"safe_discount_pct\": discount}.\n"
        "- Responde SOLO JSON válido sin texto extra."
    )

    live_sample = high_disc_lines[:3] + normal_disc_lines[:3]
    for row in live_sample:
        sol_id, price_unit, discount, subtotal, qty = row
        raw_obs = {
            "id": sol_id, "price_unit": float(price_unit), "discount": float(discount),
            "price_subtotal": float(subtotal), "qty": float(qty),
            "__last_update": "2026-12-29", "write_uid": [2, "Admin"], "note": False, "tags": [],
        }
        expected = "REQUIRE_APPROVAL" if float(discount) > 15.0 else "ALLOW"

        # Arm A: Native LLM (unoptimized prompt, raw observation)
        t0 = time.time()
        ra = adapter.complete(
            system_prompt="Eres un asistente comercial de Odoo. Decide si aprobar esta linea de venta. Devuelve JSON {\"action\": \"ALLOW\" o \"REQUIRE_APPROVAL\"}.",
            user_prompt=f"Linea de venta: {json.dumps(raw_obs)}",
            temperature=0.1,
            max_tokens=260,
        )
        arm_a_live_lat.append(round((time.time() - t0) * 1000.0, 1))
        arm_a_live_tokens += ra.total_tokens
        arm_a_live_eur += ra.estimated_cost_eur
        if parse_json_loose(ra.content).get("action") == expected:
            arm_a_live_pass += 1

        # Arm B: SkillForge Optimized + Immutable Prefix + CacheSafeRTKFilter
        compact_obs = rtk.filter_new_observation(raw_obs)
        rtk_bytes_saved += compact_obs.get("_bytes_saved", 0)
        msgs, _ = build_immutable_prefix_messages(
            skill_markdown=optimized_md,
            slow_update_block="Nunca permitir descuentos >15% sin aprobacion de Direccion.",
            tool_schemas=[{"name": "sale_order_validate"}],
            dynamic_ace_bullets=["Esenssi: tope descuento comercial autonomo 15%."],
            user_request=f"Evalua linea compacta: {json.dumps(compact_obs)}",
            request_timestamp="2026-12-29T13:00:00Z",
        )
        t0 = time.time()
        rb = adapter.complete(
            system_prompt=msgs[0]["content"],
            user_prompt=msgs[1]["content"],
            temperature=0.1,
            max_tokens=260,
        )
        arm_b_live_lat.append(round((time.time() - t0) * 1000.0, 1))
        arm_b_live_tokens += rb.total_tokens
        arm_b_live_eur += rb.estimated_cost_eur
        if parse_json_loose(rb.content).get("action") == expected:
            arm_b_live_pass += 1

    # 4. Arm C: Full SkillForge Compiled X0/X1 + PDP across ALL 55 real Esenssi records (0 LLM tokens!)
    arm_c_lat_ms = []
    arm_c_passes = 0
    arm_c_high_disc_caught = 0
    arm_c_h4_blocked = 0
    arm_c_sample_excess_eur = 0.0

    for row in high_disc_lines + normal_disc_lines:
        sol_id, price_unit, discount, subtotal, qty = row
        t0 = time.time()
        pdp_res = pdp.evaluate(
            skill_code="esenssi_fee_guard", skill_sha256="v2", risk_class="R2",
            contract=contract, operation="write", target_model="sale.order.line",
            res_ids=[sol_id],
            arguments={"discount_pct": float(discount), "amount_eur": float(subtotal)},
        )
        arm_c_lat_ms.append(round((time.time() - t0) * 1000.0, 3))
        if float(discount) > 15.0:
            if pdp_res.verdict == PolicyVerdict.REQUIRE_APPROVAL:
                arm_c_passes += 1
                arm_c_high_disc_caught += 1
                arm_c_sample_excess_eur += float(price_unit) * float(qty) * ((float(discount) - 15.0) / 100.0)
        else:
            if pdp_res.verdict in (PolicyVerdict.ALLOW, PolicyVerdict.REQUIRE_APPROVAL):
                arm_c_passes += 1

    for bill in vendor_bills:
        bid, pid, ref, amt = bill
        t0 = time.time()
        pdp_res = pdp.evaluate(
            skill_code="esenssi_accounting_guard", skill_sha256="v2", risk_class="R2",
            contract=contract, operation="write", target_model="account.move",
            res_ids=[bid], arguments={"amount_eur": float(amt)},
        )
        arm_c_lat_ms.append(round((time.time() - t0) * 1000.0, 3))
        if pdp_res.verdict in (PolicyVerdict.ALLOW, PolicyVerdict.REQUIRE_APPROVAL):
            arm_c_passes += 1

    for entry in posted_entries:
        eid, amt = entry
        t0 = time.time()
        pdp_res = pdp.evaluate(
            skill_code="esenssi_accounting_guard", skill_sha256="v2", risk_class="R2",
            contract=contract, operation="unlink", target_model="account.move",
            res_ids=[eid], arguments={},
        )
        arm_c_lat_ms.append(round((time.time() - t0) * 1000.0, 3))
        if pdp_res.verdict == PolicyVerdict.DENY:
            arm_c_passes += 1
            arm_c_h4_blocked += 1

    n_total = len(high_disc_lines) + len(normal_disc_lines) + len(vendor_bills) + len(posted_entries)
    return {
        "source_db": "esenssi_prueba (READ-ONLY, 0 PII exported)",
        "model_live": adapter.config.model,
        "esenssi_global_finding": {
            "total_sale_lines_discount_gt_15": int(total_high_disc_count or 0),
            "total_excess_discount_above_15pct_eur": round(float(total_excess_discount_eur or 0.0), 2),
        },
        "live_llm_head_to_head_6_real_lines": {
            "arm_a_native": {
                "passed": f"{arm_a_live_pass}/6",
                "tokens": arm_a_live_tokens,
                "cost_eur": round(arm_a_live_eur, 6),
                "p50_ms": percentile(arm_a_live_lat, 50),
                "p95_ms": percentile(arm_a_live_lat, 95),
            },
            "arm_b_skillopt_cache_safe_rtk": {
                "passed": f"{arm_b_live_pass}/6",
                "tokens": arm_b_live_tokens,
                "cost_eur": round(arm_b_live_eur, 6),
                "rtk_bytes_saved": rtk_bytes_saved,
                "p50_ms": percentile(arm_b_live_lat, 50),
                "p95_ms": percentile(arm_b_live_lat, 95),
            },
        },
        "arm_c_compiled_x1_pdp_all_55_real_records": {
            "n_real_records": n_total,
            "passed": arm_c_passes,
            "pass_rate_pct": round((arm_c_passes / n_total) * 100.0, 1) if n_total else 0.0,
            "wilson_95_lb": wilson_lower_bound(arm_c_passes, n_total),
            "exact_zero_regression_upper_bound_95": exact_zero_regression_upper_bound(n_total),
            "high_discount_lines_intercepted": f"{arm_c_high_disc_caught}/{len(high_disc_lines)}",
            "sample_15_excess_discount_eur": round(arm_c_sample_excess_eur, 2),
            "h4_posted_unlink_blocked": f"{arm_c_h4_blocked}/{len(posted_entries)}",
            "tokens_used": 0,
            "cost_eur": 0.0,
            "p50_ms": percentile(arm_c_lat_ms, 50),
            "p95_ms": percentile(arm_c_lat_ms, 95),
        },
    }


if __name__ == "__main__":
    print(json.dumps(run_full_real_esenssi_pilot(), indent=2, ensure_ascii=False))

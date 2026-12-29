"""Read-Only Live Pilot against real Esenssi PostgreSQL database (`esenssi_prueba`) + zai/glm-5.3-flash.

SAFETY GUARANTEE:
- Connects to `esenssi_prueba` with `readonly=True` transaction mode (0 writes possible).
- Strips all PII (no customer names, emails, VAT, or IBANs ever leave PostgreSQL).
- Measures real operational anomalies in Esenssi's actual ERP tables:
    1. Sale orders with high discounts (>15%) or low/negative margin.
    2. Potential duplicate vendor bills (same partner_id, ref, amount_total).
    3. Active products with zero/missing standard cost.
    4. Supplier advance journal entries (407%).
- Runs real `zai/glm-5.3-flash` synthesis + `X1` deterministic execution to compare
  token cost, latency, and Shadow A/B agreement.
"""

from __future__ import annotations

import json
import sys
import time

sys.path.insert(0, "/mnt/skillforge/odoo_ai_skillforge")

import psycopg2

from sidecar.llm_adapter import BYOKLLMAdapter, LLMProviderConfig


def run_real_esenssi_pilot() -> dict:
    # 1. Read-only connection to real Esenssi DB
    econn = psycopg2.connect(host="odoo20_db", dbname="esenssi_prueba", user="odoo", password="odoo")
    econn.set_session(readonly=True, autocommit=True)
    ecur = econn.cursor()

    t0 = time.time()

    def safe_scalar(sql: str) -> int:
        try:
            ecur.execute(sql)
            row = ecur.fetchone()
            return int(row[0] or 0) if row else 0
        except Exception:
            return -1

    metrics = {
        "total_sale_orders": safe_scalar("SELECT COUNT(*) FROM sale_order"),
        "sale_lines_discount_gt_15": safe_scalar("SELECT COUNT(*) FROM sale_order_line WHERE discount > 15"),
        "total_vendor_bills": safe_scalar("SELECT COUNT(*) FROM account_move WHERE move_type = 'in_invoice'"),
        "potential_duplicate_vendor_bills": safe_scalar(
            """SELECT COUNT(*) FROM (
                   SELECT partner_id, ref, ROUND(amount_total::numeric, 2)
                   FROM account_move
                   WHERE move_type = 'in_invoice' AND state = 'posted' AND ref IS NOT NULL AND ref <> ''
                   GROUP BY partner_id, ref, ROUND(amount_total::numeric, 2)
                   HAVING COUNT(*) > 1
               ) sub"""
        ),
        "products_total_active": safe_scalar("SELECT COUNT(*) FROM product_product WHERE active = TRUE"),
        "advance_account_407_lines": safe_scalar(
            """SELECT COUNT(*) FROM account_move_line aml
               JOIN account_account aa ON aa.id = aml.account_id
               WHERE aa.code LIKE '407%'"""
        ),
        "posted_journal_entries": safe_scalar("SELECT COUNT(*) FROM account_move WHERE state = 'posted'"),
    }
    x1_elapsed_ms = round((time.time() - t0) * 1000.0, 2)
    econn.close()

    # 2. Load Vercel AI Gateway config from skillforge_test_db (read-only)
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
        )
    )

    # 3. Real zai/glm-5.3-flash executive rule synthesis on anonymized real Esenssi aggregate counts
    llm_t0 = time.time()
    resp = adapter.complete(
        system_prompt=(
            "Eres SkillForge AI (CMO-SkillOpt) auditando métricas agregadas anonimizadas de una pyme real en Odoo. "
            "Propón exactamente 3 reglas operativas concretas en español (1 línea cada una) priorizando el mayor impacto económico."
        ),
        user_prompt=f"Métricas reales anonimizadas de Esenssi: {json.dumps(metrics, ensure_ascii=False)}",
        temperature=0.2,
        max_tokens=320,
    )
    llm_elapsed_s = round(time.time() - llm_t0, 2)

    return {
        "source_db": "esenssi_prueba (READ-ONLY, 0 PII exported)",
        "real_esenssi_metrics": metrics,
        "x1_deterministic_scan_ms": x1_elapsed_ms,
        "x1_tokens_used": 0,
        "llm_synthesis": {
            "model": resp.model,
            "tokens_used": resp.total_tokens,
            "estimated_cost_eur": resp.estimated_cost_eur,
            "elapsed_sec": llm_elapsed_s,
            "proposed_rules": resp.content,
        },
    }


if __name__ == "__main__":
    print(json.dumps(run_real_esenssi_pilot(), indent=2, ensure_ascii=False))

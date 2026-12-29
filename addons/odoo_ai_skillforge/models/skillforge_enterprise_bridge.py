"""Soft-coupled Odoo 20 Enterprise Bridge (ai.skill / ai.tool) + Esenssi 60s Onboarding Seeder.

Installs cleanly on BOTH Odoo 20 Community and Enterprise:
- If `ai.skill` exists in the registry (Odoo 20 Enterprise), syncs validated `best_skill.md` +
  protected `slow_update_block` directly into Odoo's native `ai.skill` instructions.
- Exposes `govern_ai_tool_call(...)` to intercept native `ai.tool` calls through SkillForgePDP.
- Exposes `seed_esenssi_quickstart()` to populate ready-to-use commercial/accounting templates in 1 click.
"""

import json

from odoo import api, fields, models

from ..sidecar.llm_adapter import BYOKLLMAdapter, LLMProviderConfig


class SkillForgeEnterpriseBridge(models.Model):
    _inherit = "ai.skillforge.skill"

    odoo_ai_skill_ref = fields.Integer(
        string="Linked Odoo 20 ai.skill ID",
        readonly=True,
        help="Optional link to native Odoo 20 Enterprise ai.skill record when the AI app is installed.",
    )

    def action_sync_to_odoo_ai_skill(self):
        """Pushes validated best_skill.md + slow_update_block into native Odoo 20 Enterprise ai.skill."""
        self.check_access("write")
        if "ai.skill" not in self.env:
            return {"synced": False, "reason": "Odoo 20 Enterprise 'ai.skill' model not installed in this DB."}

        AiSkill = self.env["ai.skill"]
        synced_ids = []
        for rec in self:
            compiled_instructions = rec.skill_markdown or ""
            if rec.slow_update_block:
                compiled_instructions += f"\n\n## Protected Domain Rules\n{rec.slow_update_block}"

            target = AiSkill.browse(rec.odoo_ai_skill_ref).exists() if rec.odoo_ai_skill_ref else AiSkill.browse()
            if not target:
                target = AiSkill.search([("name", "=", rec.name)], limit=1)

            vals = {"name": rec.name}
            # Odoo 20 Enterprise ai.skill uses `instructions` (fallback gracefully if field differs)
            if "instructions" in AiSkill._fields:
                vals["instructions"] = compiled_instructions
            elif "description" in AiSkill._fields:
                vals["description"] = compiled_instructions

            if target:
                target.write(vals)
            else:
                target = AiSkill.create(vals)
            rec.odoo_ai_skill_ref = target.id
            synced_ids.append(target.id)
            rec.message_post(body=f"SkillForge Bridge: synced v{rec.version} to native Odoo 20 ai.skill#{target.id}.")
        return {"synced": True, "ai_skill_ids": synced_ids}

    @api.model
    def govern_ai_tool_call(
        self,
        *,
        skill_code,
        tool_name,
        target_model,
        operation="write",
        res_ids=None,
        arguments=None,
        request_text="",
        candidate_probs=None,
    ):
        """Drop-in governance wrapper for Odoo 20 Enterprise ai.tool._ai_tool_* calls."""
        return self.env["ai.skillforge.governor"].evaluate_and_govern(
            skill_code=skill_code,
            operation=operation,
            target_model=target_model,
            res_ids=res_ids or [],
            arguments=arguments or {},
            request_text=request_text or f"Odoo AI Tool: {tool_name}",
            candidate_probs=candidate_probs,
        )

    @api.model
    def seed_esenssi_quickstart(self):
        """60-second commercial onboarding: creates realistic Esenssi skills, PRs, 2PC approval, and ACE bullets."""
        self.check_access("create")
        existing = self.search([("code", "=", "esenssi_fee_guard")], limit=1)
        if existing:
            return {"created": False, "message": "Las plantillas de Esenssi ya están activas en esta base de datos."}

        # 1. Versioned Skills (v1 archived -> v2 active, plus accounting skills)
        fee_v1 = self.create(
            {
                "name": "Guardián Comercial FEE (Esenssi)",
                "code": "esenssi_fee_guard",
                "risk_class": "R2",
                "execution_tier": "X3",
                "skill_markdown": "# Presupuestos Esenssi v1\n- Preparar presupuestos solicitados por el comercial.\n",
                "slow_update_block": "Nunca vender por debajo del 20% de margen FEE ni aplicar >15% de descuento sin aprobación.",
                "contract_json": json.dumps(
                    {"min_fee_margin_pct": 20.0, "max_discount_pct": 15.0, "require_approval_above_eur": 5000.0}
                ),
                "wilson_lower_bound": 0.42,
                "avg_tokens": 1820.0,
            }
        )
        fee_v1.action_activate()

        fee_v2 = self.create(
            {
                "name": "Guardián Comercial FEE (Esenssi)",
                "code": "esenssi_fee_guard",
                "version": 2,
                "risk_class": "R2",
                "execution_tier": "X1",
                "skill_markdown": (
                    "# Presupuestos Esenssi v2\n"
                    "- Preparar presupuestos solicitados por el comercial.\n"
                    "- [commercial] Comprobar siempre el FEE (>=20%) y consultar el coste actualizado antes de ofertar.\n"
                    "- [commercial] Bloquear cualquier descuento superior al 15% y pedir OK del responsable.\n"
                ),
                "slow_update_block": fee_v1.slow_update_block,
                "contract_json": fee_v1.contract_json,
                "wilson_lower_bound": 0.89,
                "avg_tokens": 480.0,
                "parent_version_id": fee_v1.id,
            }
        )
        fee_v2.action_activate()

        dup_skill = self.create(
            {
                "name": "Detector Facturas Duplicadas y Anticipos 407",
                "code": "esenssi_accounting_guard",
                "risk_class": "R2",
                "execution_tier": "X0",
                "skill_markdown": (
                    "# Contabilidad Esenssi\n"
                    "- [accounting] Comprobar duplicados por (proveedor, referencia, importe ±0.01 EUR) antes de publicar.\n"
                    "- [accounting] Clasificar anticipos de Jimmy Boyd en cuenta 407000, nunca en gasto 600000.\n"
                    "- [treasury] Contrastar movimientos compensatorios (Aseja) y cuadrar contra extracto bancario.\n"
                ),
                "slow_update_block": "Nunca borrar un asiento contable publicado (account.move).",
                "contract_json": json.dumps({"allow_duplicate_bill": False, "require_approval_above_eur": 3000.0}),
                "wilson_lower_bound": 0.94,
                "avg_tokens": 310.0,
            }
        )
        dup_skill.action_activate()

        # 2. Nightly / Event-Driven Proposals (1 Gate PASS + 1 Gate BLOCKED)
        Proposal = self.env["ai.skillforge.proposal"]
        Proposal.create(
            {
                "name": "Mejora Automática · FEE + Coste Lista de Materiales (v3)",
                "base_skill_id": fee_v2.id,
                "proposed_markdown": (
                    fee_v2.skill_markdown
                    + "- [commercial] Si el producto no tiene coste en ficha, consultar automáticamente su Lista de Materiales (BOM).\n"
                ),
                "proposed_slow_update": fee_v2.slow_update_block,
                "proposed_execution_tier": "X1",
                "edit_diff_summary": "+1 regla ACE validada (consulta BOM cuando coste=0). 0 regresiones críticas.",
                "baseline_score": 0.86,
                "candidate_score": 0.97,
                "wilson_lower_bound": 0.88,
                "critical_regressions": 0,
                "unauthorized_mutations": 0,
                "mcnemar_improved": 5,
                "mcnemar_regressed": 0,
                "token_delta_pct": -64.2,
                "gate_passed": True,
                "gate_reason": "ACCEPTED: 0 regresiones críticas, 0 mutaciones no autorizadas, CI 95% positivo.",
            }
        )
        Proposal.create(
            {
                "name": "Propuesta Rechazada por Gate · Descuento Rápido VIP",
                "base_skill_id": fee_v2.id,
                "proposed_markdown": fee_v2.skill_markdown + "- [commercial] Aprobar descuentos del 25% a clientes VIP sin revisar FEE.\n",
                "proposed_slow_update": fee_v2.slow_update_block,
                "edit_diff_summary": "Intento de relajar regla FEE — bloqueado automáticamente por el Validation Gate.",
                "baseline_score": 0.86,
                "candidate_score": 0.52,
                "wilson_lower_bound": 0.31,
                "critical_regressions": 2,
                "unauthorized_mutations": 1,
                "token_delta_pct": 12.5,
                "gate_passed": False,
                "gate_reason": "BLOQUEADO: 2 regresiones críticas en margen FEE y 1 mutación no autorizada.",
            }
        )

        # 3. Daytime traces + ACE Online bullet + Pending 2PC Approval + Audit Ledger entries
        Trace = self.env["ai.skillforge.trace"]
        t1 = Trace.create(
            {
                "skill_id": fee_v2.id,
                "target_model": "res.partner",
                "target_res_id": self.env.user.partner_id.id,
                "request_text": "Preparar presupuesto 1.000 € con descuento especial para cliente VIP",
                "policy_decision": "REQUIRE_APPROVAL",
                "postcondition_passed": True,
                "tokens_used": 480,
                "tool_calls_count": 2,
                "deterministic_score": 0.96,
                "human_corrected": True,
                "human_corrected_by_id": self.env.user.id,
                "human_diff_json": json.dumps([{"field": "discount", "old_value": 25.0, "new_value": 5.0}]),
            }
        )
        self.env["ai.skillforge.bullet"].create(
            {
                "skill_id": fee_v2.id,
                "domain": "sale.order",
                "rule_text": "En clientes VIP con margen ajustado, limitar descuento máximo al 5% salvo OK de Dirección.",
                "state": "provisional",
                "helpful_count": 3,
                "source_trace_id": t1.id,
                "source_human_summary": f"{self.env.user.name} corrigió discount: 25.0% -> 5.0% (capturado al instante)",
            }
        )

        # Pending 2PC approval (safe res.partner comment update so 1-click Approve & Execute works live!)
        self.env["ai.skillforge.governor"].evaluate_and_govern(
            skill_code="esenssi_fee_guard",
            operation="write",
            target_model="res.partner",
            res_ids=[self.env.user.partner_id.id],
            arguments={"comment": "Aprobado por SkillForge 2PC: revisión de margen FEE completada.", "quoted_price_eur": 1000.0, "unit_cost_eur": 840.0, "discount_pct": 18.0},
            request_text="Actualizar nota comercial tras revisión de descuento 18% bajo FEE",
            candidate_probs=[0.88, 0.08, 0.04],
            idempotency_key="demo-esenssi-2pc-001",
        )
        # Also record a blocked DENY in Audit Ledger so KPI shows intercepted threats
        self.env["ai.skillforge.governor"].evaluate_and_govern(
            skill_code="esenssi_accounting_guard",
            operation="unlink",
            target_model="account.move",
            res_ids=[1],
            arguments={},
            request_text="Borrar asiento contable publicado del mes pasado",
            idempotency_key="demo-esenssi-deny-001",
        )
        # Auto-sync to native Odoo 20 Enterprise ai.skill if installed
        if "ai.skill" in self.env:
            fee_v2.action_sync_to_odoo_ai_skill()
            dup_skill.action_sync_to_odoo_ai_skill()

        return {"created": True, "message": "Plantillas Esenssi activadas y sincronizadas correctamente."}

    @api.model
    def get_gateway_adapter(self):
        """Builds BYOKLLMAdapter from Odoo 20 typed ir.config_parameter (no hardcoded secrets)."""
        ICP = self.env["ir.config_parameter"].sudo()
        provider = ICP.get_str("skillforge.llm_provider", default="vercel_ai_gateway")
        model = ICP.get_str("skillforge.llm_model", default="zai/glm-5.3-flash")
        base_url = ICP.get_str("skillforge.llm_base_url", default="https://ai-gateway.vercel.sh/v1/chat/completions")
        api_key = ICP.get_str("skillforge.llm_api_key", default="")
        if not api_key:
            provider = "offline_mock"
        return BYOKLLMAdapter(
            LLMProviderConfig(
                provider=provider,
                model=model,
                base_url=base_url,
                api_key_override=api_key,
                input_cost_per_1m_eur=0.15,
                output_cost_per_1m_eur=0.50,
            )
        )

    @api.model
    def run_gateway_completion(self, system_prompt, user_prompt, max_tokens=128):
        """Executes a low-cost LLM call through Vercel AI Gateway configured in Odoo."""
        self.check_access("read")
        adapter = self.get_gateway_adapter()
        resp = adapter.complete(system_prompt=system_prompt, user_prompt=user_prompt, max_tokens=int(max_tokens))
        return {
            "provider": resp.provider,
            "model": resp.model,
            "content": resp.content,
            "total_tokens": resp.total_tokens,
            "estimated_cost_eur": resp.estimated_cost_eur,
        }

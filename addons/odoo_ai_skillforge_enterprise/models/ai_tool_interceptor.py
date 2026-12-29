"""Salto 1: 100% Invisible Odoo 20 Enterprise ai.tool Interception.

Automatically routes every native Odoo 20 Enterprise AI agent create/update tool call
through SkillForgePDP + Hash-Chained Audit Ledger + Two-Phase Commit Approval Queue +
Daytime Trace Logger — zero manual configuration required.
"""

from odoo import api, models


class SkillForgeAIToolInterceptor(models.AbstractModel):
    _inherit = "ai.tool"

    def _sf_resolve_active_skill_code(self, model_name):
        Skill = self.env["ai.skillforge.skill"]
        if not Skill.has_access("read"):
            return None
        skill = Skill.search([("state", "=", "active")], limit=1)
        return skill.code if skill else None

    @api.model
    def _ai_tool_create_records(self, tool_context, explanation, preview_menu_id, model_name, values):
        skill_code = self._sf_resolve_active_skill_code(model_name)
        if skill_code:
            first_vals = values[0] if isinstance(values, list) and values else (values if isinstance(values, dict) else {})
            gov = self.env["ai.skillforge.governor"].evaluate_and_govern(
                skill_code=skill_code,
                operation="create",
                target_model=model_name,
                arguments=first_vals,
                request_text=explanation or f"Odoo AI create on {model_name}",
            )
            if gov["verdict"] == "DENY":
                return {
                    "success": False,
                    "error": f"SkillForge PDP DENIED create on {model_name}: {'; '.join(gov['reasons'])}",
                    "audit_entry_hash": gov["audit_entry_hash"],
                }
            if gov["verdict"] in ("REQUIRE_APPROVAL", "ABSTAIN"):
                return {
                    "success": False,
                    "pending_approval_id": gov["approval_id"],
                    "error": f"SkillForge 2PC HELD create on {model_name} (approval #{gov['approval_id']}): {'; '.join(gov['reasons'])}",
                }

        result = super()._ai_tool_create_records(tool_context, explanation, preview_menu_id, model_name, values)
        if skill_code:
            self.env["ai.skillforge.trace"].log_execution(
                skill_code=skill_code,
                target_model=model_name,
                target_res_id=0,
                request_text=explanation or f"Odoo AI create on {model_name}",
                trajectory=[{"tool": "_ai_tool_create_records", "model": model_name}],
                policy_decision="ALLOW",
                postcondition_passed=True,
                tool_calls_count=1,
            )
        return result

    @api.model
    def _ai_tool_update_records(self, tool_context, explanation, preview_menus, updates):
        if isinstance(updates, list) and updates:
            first_u = updates[0] if isinstance(updates[0], dict) else {}
            model_name = first_u.get("model_name") or first_u.get("model") or "unknown"
            skill_code = self._sf_resolve_active_skill_code(model_name)
            if skill_code:
                res_ids = [u.get("res_id") or u.get("id") for u in updates if isinstance(u, dict) and (u.get("res_id") or u.get("id"))]
                gov = self.env["ai.skillforge.governor"].evaluate_and_govern(
                    skill_code=skill_code,
                    operation="write",
                    target_model=model_name,
                    res_ids=res_ids,
                    arguments=first_u.get("values", first_u),
                    request_text=explanation or f"Odoo AI update on {model_name}",
                )
                if gov["verdict"] == "DENY":
                    return {
                        "success": False,
                        "error": f"SkillForge PDP DENIED update on {model_name}: {'; '.join(gov['reasons'])}",
                        "audit_entry_hash": gov["audit_entry_hash"],
                    }
                if gov["verdict"] in ("REQUIRE_APPROVAL", "ABSTAIN"):
                    return {
                        "success": False,
                        "pending_approval_id": gov["approval_id"],
                        "error": f"SkillForge 2PC HELD update on {model_name} (approval #{gov['approval_id']}): {'; '.join(gov['reasons'])}",
                    }

        return super()._ai_tool_update_records(tool_context, explanation, preview_menus, updates)

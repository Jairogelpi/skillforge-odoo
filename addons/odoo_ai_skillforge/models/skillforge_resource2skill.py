"""Resource2Skill (arXiv:2606.29538v4) — Passive Expert Employee Workflow Distillation (Case 3).

Observes how experienced employees resolve recurring tasks in Odoo (via mail.tracking.value
state/field transitions without any prior AI agent involvement) and distills recurring
operational procedures into candidate SkillForge proposals staged for ValidationGate testing.
"""

from collections import Counter
from datetime import timedelta

from odoo import api, fields, models


class SkillForgeResource2Skill(models.AbstractModel):
    _name = "ai.skillforge.resource2skill"
    _description = "Resource2Skill Passive Expert Workflow Distiller (arXiv:2606.29538)"

    @api.model
    def distill_expert_workflows(self, target_model="res.partner", user_id=False, days=14, min_occurrences=1, use_llm=False):
        """Mines recurring human field transitions and synthesizes a candidate skill proposal."""
        since = fields.Datetime.now() - timedelta(days=int(days))
        Message = self.env["mail.message"].sudo()
        # Odoo 20 native tracking: mail.message with message_type='tracking'
        domain = [
            ("model", "=", target_model),
            ("create_date", ">=", since),
            ("message_type", "=", "tracking"),
        ]
        if user_id:
            domain.append(("create_uid", "=", int(user_id)))

        messages = Message.search(domain, order="create_date asc", limit=500)
        pattern_counts = Counter()
        for msg in messages:
            summary = str(msg.preview or msg.body or "tracked_transition").strip()[:140]
            pattern_counts[("tracking", "prev", summary)] += 1

        recurring = [
            (fname, old_v, new_v, cnt)
            for (fname, old_v, new_v), cnt in pattern_counts.most_common(8)
            if cnt >= int(min_occurrences)
        ]
        if not recurring:
            return {"distilled": False, "reason": f"No recurring human patterns found on {target_model}."}

        rules = [
            f"- [{target_model}] Cuando el campo `{f}` sea `{o}`, validar y transicionar a `{n}` (observado {c}× en empleados expertos)."
            for f, o, n, c in recurring
        ]
        distilled_md = f"# Habilidad Destilada (Resource2Skill) — {target_model}\n" + "\n".join(rules) + "\n"

        if use_llm:
            resp = self.env["ai.skillforge.skill"].run_gateway_completion(
                system_prompt="Condensa estas observaciones de empleados expertos de Odoo en una lista breve de reglas procedimentales.",
                user_prompt=distilled_md,
                max_tokens=256,
            )
            if resp.get("content"):
                distilled_md = resp["content"]

        # Find or create a base skill to attach the staged candidate proposal (requires Gate before deploy!)
        Skill = self.env["ai.skillforge.skill"]
        base_code = f"r2s_{target_model.replace('.', '_')}"
        base_skill = Skill.search([("code", "=", base_code), ("company_id", "=", self.env.company.id)], limit=1)
        if not base_skill:
            base_skill = Skill.create(
                {
                    "name": f"Procedimiento Experto ({target_model})",
                    "code": base_code,
                    "risk_class": "R1",
                    "execution_tier": "X2",
                    "skill_markdown": f"# Base {target_model}\nHabilidad inicial vacía para destilación Resource2Skill.\n",
                }
            )

        proposal = self.env["ai.skillforge.proposal"].create(
            {
                "name": f"Resource2Skill · Destilado de Empleados ({target_model})",
                "base_skill_id": base_skill.id,
                "proposed_markdown": distilled_md,
                "edit_diff_summary": f"Destiladas {len(recurring)} transiciones recurrentes observadas pasivamente.",
                "gate_passed": False,
                "gate_reason": "Pendiente de validación en sandbox PG TEMPLATE antes de activar.",
            }
        )
        return {
            "distilled": True,
            "patterns_count": len(recurring),
            "proposal_id": proposal.id,
            "base_skill_code": base_code,
        }

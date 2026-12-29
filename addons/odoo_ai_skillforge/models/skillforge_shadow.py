"""Shadow A/B Testing Engine in Production (Zero-Mutation Candidate Comparison).

Runs a candidate skill silently alongside the active production skill on live traffic,
comparing decisions without mutating Odoo until empirical non-inferiority is proved.
"""

from odoo import api, fields, models


class SkillForgeShadowRun(models.Model):
    _name = "ai.skillforge.shadow"
    _description = "SkillForge Production Shadow A/B Comparison"
    _order = "create_date desc, id desc"

    active_skill_id = fields.Many2one("ai.skillforge.skill", required=True, ondelete="cascade")
    proposal_id = fields.Many2one("ai.skillforge.proposal", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one("res.company", related="active_skill_id.company_id", store=True, index=True)
    request_text = fields.Text(required=True)
    active_verdict = fields.Char(required=True)
    candidate_verdict = fields.Char(required=True)
    agreed = fields.Boolean(compute="_compute_agreed", store=True)
    active_tokens = fields.Integer(default=0)
    candidate_tokens = fields.Integer(default=0)
    candidate_regressed = fields.Boolean(default=False)

    @api.depends("active_verdict", "candidate_verdict")
    def _compute_agreed(self):
        for rec in self:
            rec.agreed = rec.active_verdict == rec.candidate_verdict

    @api.model
    def record_shadow_comparison(
        self,
        *,
        proposal_id,
        request_text,
        active_verdict,
        candidate_verdict,
        active_tokens=0,
        candidate_tokens=0,
        candidate_regressed=False,
    ):
        proposal = self.env["ai.skillforge.proposal"].browse(int(proposal_id)).exists()
        if not proposal:
            return self.browse()
        return self.create(
            {
                "active_skill_id": proposal.base_skill_id.id,
                "proposal_id": proposal.id,
                "request_text": request_text,
                "active_verdict": active_verdict,
                "candidate_verdict": candidate_verdict,
                "active_tokens": int(active_tokens),
                "candidate_tokens": int(candidate_tokens),
                "candidate_regressed": bool(candidate_regressed),
            }
        )

    @api.model
    def get_proposal_shadow_summary(self, proposal_id):
        runs = self.search([("proposal_id", "=", int(proposal_id))])
        total = len(runs)
        if not total:
            return {"total": 0, "agreement_pct": 0.0, "regressions": 0, "avg_token_saved": 0.0}
        agreed = sum(1 for r in runs if r.agreed)
        regr = sum(1 for r in runs if r.candidate_regressed)
        avg_saved = round(sum(r.active_tokens - r.candidate_tokens for r in runs) / total, 1)
        return {
            "total": total,
            "agreement_pct": round((agreed / total) * 100.0, 1),
            "regressions": regr,
            "avg_token_saved": avg_saved,
        }

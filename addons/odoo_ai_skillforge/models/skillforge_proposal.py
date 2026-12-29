from odoo import api, fields, models
from odoo.exceptions import UserError


class SkillForgeProposal(models.Model):
    _name = "ai.skillforge.proposal"
    _description = "SkillForge Staged Nightly Proposal (Validation-Gated)"
    _inherit = ["mail.thread"]
    _order = "create_date desc, id desc"

    name = fields.Char(required=True, tracking=True)
    base_skill_id = fields.Many2one(
        "ai.skillforge.skill",
        string="Base Skill Version",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        related="base_skill_id.company_id",
        store=True,
        index=True,
    )
    proposed_markdown = fields.Text(string="Proposed best_skill.md", required=True)
    proposed_slow_update = fields.Text(string="Proposed Slow-Update Block")
    proposed_execution_tier = fields.Selection(
        [
            ("X0", "X0 — SHA-256 Exact Cache"),
            ("X1", "X1 — Deterministic Program IR (skillc)"),
            ("X2", "X2 — Local Small Model"),
            ("X3", "X3 — Frontier LLM"),
        ],
        string="Proposed Tier",
    )
    edit_diff_summary = fields.Text(string="Bounded Edits Summary")
    state = fields.Selection(
        [
            ("pending", "Pending Human Approval"),
            ("approved", "Approved & Deployed"),
            ("rejected", "Rejected"),
        ],
        default="pending",
        required=True,
        tracking=True,
        index=True,
    )

    # Validation Gate Metrics (populated by nightly sidecar)
    baseline_score = fields.Float(digits=(5, 4), readonly=True)
    candidate_score = fields.Float(digits=(5, 4), readonly=True)
    score_delta = fields.Float(compute="_compute_score_delta", store=True, digits=(5, 4))
    wilson_lower_bound = fields.Float(string="Wilson LB (95%)", digits=(5, 4), readonly=True)
    critical_regressions = fields.Integer(default=0, readonly=True)
    unauthorized_mutations = fields.Integer(default=0, readonly=True)
    mcnemar_improved = fields.Integer(string="Paired Improved (b)", default=0, readonly=True)
    mcnemar_regressed = fields.Integer(string="Paired Regressed (c)", default=0, readonly=True)
    token_delta_pct = fields.Float(string="Token Delta (%)", digits=(6, 2), readonly=True)
    gate_passed = fields.Boolean(readonly=True, index=True)
    gate_reason = fields.Char(readonly=True)
    rejection_reason = fields.Text(
        string="Supervisor Rejection Reason (MEM-GEPA)",
        help="Optional business nuance recorded when rejecting a proposal, fed into Mutation Experience Memory.",
    )
    deployed_skill_id = fields.Many2one("ai.skillforge.skill", string="Deployed Version", readonly=True)

    @api.depends("baseline_score", "candidate_score")
    def _compute_score_delta(self):
        for rec in self:
            rec.score_delta = (rec.candidate_score or 0.0) - (rec.baseline_score or 0.0)

    def _assert_deployable(self):
        self.ensure_one()
        if self.state != "pending":
            raise UserError("Only pending proposals can be approved and deployed.")
        if not self.gate_passed:
            raise UserError(f"Deployment blocked by Validation Gate: {self.gate_reason or 'gate_passed is False'}.")
        if self.critical_regressions > 0:
            raise UserError(
                f"Deployment blocked: {self.critical_regressions} critical regression(s) detected on D_crit."
            )
        if self.unauthorized_mutations > 0:
            raise UserError(
                f"Deployment blocked: {self.unauthorized_mutations} unauthorized mutation(s) detected (H4 safety veto)."
            )

    def action_approve_and_deploy(self):
        """Hard-gated deployment: creates skill v+1, activates it, and archives previous version."""
        self.check_access("write")
        deployed_records = self.env["ai.skillforge.skill"]
        for rec in self:
            rec._assert_deployable()
            base = rec.base_skill_id
            latest_version = max(
                self.env["ai.skillforge.skill"]
                .search([("code", "=", base.code), ("company_id", "=", base.company_id.id)])
                .mapped("version")
                or [base.version]
            )
            new_skill = self.env["ai.skillforge.skill"].create(
                {
                    "name": base.name,
                    "code": base.code,
                    "version": latest_version + 1,
                    "company_id": base.company_id.id,
                    "risk_class": base.risk_class,
                    "execution_tier": rec.proposed_execution_tier or base.execution_tier,
                    "skill_markdown": rec.proposed_markdown,
                    "slow_update_block": rec.proposed_slow_update or base.slow_update_block,
                    "contract_json": base.contract_json,
                    "wilson_lower_bound": rec.wilson_lower_bound,
                    "parent_version_id": base.id,
                }
            )
            new_skill.action_activate()
            rec.write({"state": "approved", "deployed_skill_id": new_skill.id})
            rec.message_post(
                body=(
                    f"SkillForge: approved and deployed {new_skill.code} v{new_skill.version} "
                    f"(score {rec.baseline_score:.4f} -> {rec.candidate_score:.4f}, "
                    f"Wilson LB {rec.wilson_lower_bound:.4f}, tokens {rec.token_delta_pct:+.1f}%)."
                )
            )
            deployed_records |= new_skill
        return deployed_records

    def action_reject(self, reason=""):
        self.check_access("write")
        for rec in self:
            if rec.state != "pending":
                continue
            vals = {"state": "rejected"}
            clean_reason = (reason or "").strip()
            if clean_reason:
                vals["rejection_reason"] = clean_reason
                # Feed human business nuance directly into MEM-GEPA / ACE Online memory
                if "ai.skillforge.bullet" in self.env:
                    self.env["ai.skillforge.bullet"].sudo().create(
                        {
                            "skill_id": rec.base_skill_id.id,
                            "department": "general",
                            "domain": "mem_gepa_rejection",
                            "rule_text": f"Restricción humana al rechazar '{rec.name}': {clean_reason}",
                            "state": "provisional",
                            "source_human_summary": f"{self.env.user.name} rechazó propuesta: {clean_reason}",
                        }
                    )
            rec.write(vals)
            note = f"SkillForge: proposal rejected by supervisor. Reason: {clean_reason}" if clean_reason else "SkillForge: proposal rejected by supervisor."
            rec.message_post(body=note)
        return True

    def action_rollback_deployed(self):
        self.check_access("write")
        for rec in self:
            if not rec.deployed_skill_id:
                raise UserError("This proposal has not been deployed.")
            rec.deployed_skill_id.action_rollback()
        return True

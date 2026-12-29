import hashlib
import json

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class SkillForgeSkill(models.Model):
    _name = "ai.skillforge.skill"
    _description = "SkillForge Versioned Agent Skill"
    _inherit = ["mail.thread"]
    _order = "code asc, version desc"

    _unique_code_version_company = models.Constraint(
        "UNIQUE (code, version, company_id)",
        "A skill with the same code and version already exists for this company.",
    )

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(required=True, index=True, tracking=True)
    version = fields.Integer(default=1, required=True, readonly=True, tracking=True)
    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
        index=True,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("active", "Active"),
            ("archived", "Archived (Rollback Target)"),
        ],
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )
    risk_class = fields.Selection(
        [
            ("R0", "R0 — Read Only"),
            ("R1", "R1 — Standard Write"),
            ("R2", "R2 — High Risk / Financial"),
        ],
        default="R1",
        required=True,
        tracking=True,
    )
    execution_tier = fields.Selection(
        [
            ("X0", "X0 — SHA-256 Exact Cache"),
            ("X1", "X1 — Deterministic Program IR (skillc)"),
            ("X2", "X2 — Local Small Model"),
            ("X3", "X3 — Frontier LLM"),
        ],
        default="X3",
        required=True,
        tracking=True,
    )
    skill_markdown = fields.Text(
        string="best_skill.md",
        required=True,
        help="Compact natural-language procedural skill artifact (typically 300-2,000 tokens).",
    )
    slow_update_block = fields.Text(
        string="Protected Slow-Update Block",
        help="Longitudinal domain lessons preserved across epochs; fast step edits cannot overwrite this field.",
    )
    contract_json = fields.Text(
        string="ERP Agent OS Contract (JSON)",
        default="{}",
        help="Deterministic policy schema, risk thresholds, and postcondition invariants.",
    )
    content_sha256 = fields.Char(
        string="Content SHA-256",
        compute="_compute_content_sha256",
        store=True,
        index=True,
    )
    wilson_lower_bound = fields.Float(
        string="Wilson Lower Bound (95%)",
        digits=(5, 4),
        readonly=True,
    )
    avg_tokens = fields.Float(string="Avg Tokens / Run", digits=(10, 2), readonly=True)
    avg_tool_calls = fields.Float(string="Avg Tool Calls / Run", digits=(6, 2), readonly=True)
    parent_version_id = fields.Many2one(
        "ai.skillforge.skill",
        string="Previous Version",
        readonly=True,
        ondelete="set null",
    )
    trace_ids = fields.One2many("ai.skillforge.trace", "skill_id", string="Execution Traces")
    trace_count = fields.Integer(compute="_compute_trace_count")

    @api.depends("skill_markdown", "slow_update_block", "contract_json", "risk_class", "execution_tier")
    def _compute_content_sha256(self):
        for rec in self:
            payload = "\n---\n".join(
                [
                    rec.skill_markdown or "",
                    rec.slow_update_block or "",
                    rec.contract_json or "{}",
                    rec.risk_class or "",
                    rec.execution_tier or "",
                ]
            )
            rec.content_sha256 = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @api.depends("trace_ids")
    def _compute_trace_count(self):
        grouped = self.env["ai.skillforge.trace"]._read_group(
            [("skill_id", "in", self.ids)],
            ["skill_id"],
            ["__count"],
        )
        counts = {skill.id: count for skill, count in grouped}
        for rec in self:
            rec.trace_count = counts.get(rec.id, 0)

    @api.constrains("contract_json")
    def _check_contract_json(self):
        for rec in self:
            if rec.contract_json:
                try:
                    parsed = json.loads(rec.contract_json)
                except ValueError as exc:
                    raise ValidationError(f"Contract JSON is invalid: {exc}") from exc
                if not isinstance(parsed, dict):
                    raise ValidationError("Contract JSON must be a JSON object.")

    def action_activate(self):
        self.check_access("write")
        for rec in self:
            siblings = self.search(
                [
                    ("code", "=", rec.code),
                    ("company_id", "=", rec.company_id.id),
                    ("state", "=", "active"),
                    ("id", "!=", rec.id),
                ]
            )
            if siblings:
                siblings.write({"state": "archived"})
            rec.state = "active"
            rec.message_post(body=f"SkillForge: activated version v{rec.version} (SHA-256: {rec.content_sha256[:12]}).")

    def action_rollback(self):
        """1-click rollback to parent_version_id."""
        self.check_access("write")
        for rec in self:
            if not rec.parent_version_id:
                raise UserError(f"Skill '{rec.code}' v{rec.version} has no previous version to roll back to.")
            target = rec.parent_version_id
            rec.state = "archived"
            target.action_activate()
            rec.message_post(body=f"SkillForge: rolled back from v{rec.version} to v{target.version}.")
        return True

    def action_view_traces(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": f"Traces — {self.code} v{self.version}",
            "res_model": "ai.skillforge.trace",
            "view_mode": "list,form",
            "domain": [("skill_id", "=", self.id)],
        }

    def export_sidecar_bundle(self):
        """Returns a deterministic dictionary payload for the nightly SkillOpt-Sleep sidecar."""
        self.ensure_one()
        self.check_access("read")
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "version": self.version,
            "risk_class": self.risk_class,
            "execution_tier": self.execution_tier,
            "skill_markdown": self.skill_markdown,
            "slow_update_block": self.slow_update_block or "",
            "contract": json.loads(self.contract_json or "{}"),
            "content_sha256": self.content_sha256,
            "wilson_lower_bound": self.wilson_lower_bound,
        }

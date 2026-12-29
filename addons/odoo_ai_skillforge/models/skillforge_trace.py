import json

from odoo import api, fields, models


class SkillForgeTrace(models.Model):
    _name = "ai.skillforge.trace"
    _description = "SkillForge Daytime Execution Trace & Human Correction Harvester"
    _order = "create_date desc, id desc"

    skill_id = fields.Many2one(
        "ai.skillforge.skill",
        required=True,
        index=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        "res.company",
        related="skill_id.company_id",
        store=True,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Triggered By",
        default=lambda self: self.env.user,
        required=True,
    )
    target_model = fields.Char(required=True, index=True, help="Odoo model touched by the agent (e.g. sale.order).")
    target_res_id = fields.Integer(index=True, help="Record ID touched by the agent.")
    request_text = fields.Text(required=True, string="User Request")
    trajectory_json = fields.Text(string="Tool Calls & Observations (JSON)", default="[]")
    policy_decision = fields.Selection(
        [
            ("ALLOW", "ALLOW"),
            ("DENY", "DENY"),
            ("REQUIRE_APPROVAL", "REQUIRE_APPROVAL"),
            ("SIMULATE", "SIMULATE"),
        ],
        default="ALLOW",
        required=True,
        index=True,
    )
    postcondition_passed = fields.Boolean(default=True, index=True)
    tokens_used = fields.Integer(default=0)
    tool_calls_count = fields.Integer(default=0)
    deterministic_score = fields.Float(digits=(5, 4), default=0.0)

    # Human correction capture from mail.tracking.value
    human_corrected = fields.Boolean(default=False, index=True, readonly=True)
    human_corrected_by_id = fields.Many2one("res.users", string="Corrected By", readonly=True)
    human_corrected_date = fields.Datetime(readonly=True)
    human_diff_json = fields.Text(
        string="Human Correction Diff (mail.tracking.value)",
        readonly=True,
        help="Structured list of field diffs applied by a human after the agent executed.",
    )
    harvested_for_sleep = fields.Boolean(default=False, index=True)

    @api.model
    def log_execution(
        self,
        skill_code,
        target_model,
        target_res_id,
        request_text,
        trajectory=None,
        policy_decision="ALLOW",
        postcondition_passed=True,
        tokens_used=0,
        tool_calls_count=0,
        deterministic_score=0.0,
    ):
        """Lightweight single-call daytime logger for Odoo 20 agents or MCP tools."""
        self.check_access("create")
        skill = self.env["ai.skillforge.skill"].search(
            [
                ("code", "=", skill_code),
                ("company_id", "in", [self.env.company.id, False]),
                ("state", "=", "active"),
            ],
            limit=1,
        )
        if not skill:
            return self.browse()
        return self.create(
            {
                "skill_id": skill.id,
                "target_model": target_model,
                "target_res_id": target_res_id or 0,
                "request_text": request_text,
                "trajectory_json": json.dumps(trajectory or [], ensure_ascii=False),
                "policy_decision": policy_decision,
                "postcondition_passed": bool(postcondition_passed),
                "tokens_used": int(tokens_used),
                "tool_calls_count": int(tool_calls_count),
                "deterministic_score": float(deterministic_score),
            }
        )

    @staticmethod
    def _extract_tracking_val(tracking, prefix):
        """Extracts human-readable old/new value from an Odoo mail.tracking.value record."""
        for suffix in ("char", "text", "float", "integer", "monetary", "datetime"):
            val = getattr(tracking, f"{prefix}_value_{suffix}", False)
            if val not in (False, None, ""):
                return val
        return None

    def action_harvest_human_corrections(self):
        """Batched O(1)-query harvester: inspects mail.tracking.value after trace creation."""
        self.check_access("write")
        valid_traces = self.filtered(lambda t: t.target_model and t.target_res_id)
        if not valid_traces:
            return 0

        Message = self.env["mail.message"].sudo()
        models_set = list(set(valid_traces.mapped("target_model")))
        res_ids_set = list(set(valid_traces.mapped("target_res_id")))
        min_date = min(valid_traces.mapped("create_date"))

        # Odoo 20 native tracking: mail.message with message_type='tracking'
        tracking_msgs = Message.search(
            [
                ("model", "in", models_set),
                ("res_id", "in", res_ids_set),
                ("create_date", ">", min_date),
                ("message_type", "=", "tracking"),
            ],
            order="create_date asc",
        )
        msgs_by_target = {}
        for msg in tracking_msgs:
            msgs_by_target.setdefault((msg.model, msg.res_id), []).append(msg)

        updated_count = 0
        for trace in valid_traces:
            candidate_msgs = [
                m for m in msgs_by_target.get((trace.target_model, trace.target_res_id), [])
                if m.create_date > trace.create_date
            ]
            if not candidate_msgs:
                continue

            diffs = []
            last_user = False
            last_date = False
            for msg in candidate_msgs:
                author_user = msg.create_uid
                diffs.append(
                    {
                        "field": "tracked_change",
                        "old_value": "",
                        "new_value": str(msg.body or msg.preview or ""),
                        "corrected_by": author_user.name if author_user else "Unknown",
                        "timestamp": fields.Datetime.to_string(msg.create_date),
                    }
                )
                last_user = author_user
                last_date = msg.create_date

            if diffs:
                trace.write(
                    {
                        "human_corrected": True,
                        "human_corrected_by_id": last_user.id if last_user else False,
                        "human_corrected_date": last_date,
                        "human_diff_json": json.dumps(diffs, ensure_ascii=False, indent=2),
                    }
                )
                # Real-time ACE Online: mint provisional bullet immediately (moment-to-moment learning)
                summary_parts = [
                    f"{d['field']}: {d['old_value']} -> {d['new_value']}" for d in diffs[:3]
                ]
                human_summary = f"{last_user.name if last_user else 'Supervisor'} corrected " + ", ".join(summary_parts)
                self.env["ai.skillforge.bullet"].sudo().create(
                    {
                        "skill_id": trace.skill_id.id,
                        "domain": trace.target_model,
                        "rule_text": f"Follow human override pattern on {trace.target_model}: {'; '.join(summary_parts)}.",
                        "state": "provisional",
                        "source_trace_id": trace.id,
                        "source_human_summary": human_summary,
                    }
                )
                # Ambient Chatter feedback on target record (if it supports mail.thread)
                if trace.target_model in self.env:
                    target_rec = self.env[trace.target_model].sudo().browse(trace.target_res_id).exists()
                    if target_rec and hasattr(target_rec, "message_post"):
                        target_rec.message_post(
                            body=(
                                f"SkillForge AI captured your correction ({', '.join(summary_parts)}) "
                                "for live online learning and validation."
                            ),
                            subtype_xmlid="mail.mt_note",
                        )
                updated_count += 1
        return updated_count

    @api.model
    def _cron_harvest_human_corrections(self, limit=200):
        """Scheduled action: scans recent unharvested traces for post-execution human overrides."""
        traces = self.search(
            [
                ("harvested_for_sleep", "=", False),
                ("human_corrected", "=", False),
                ("target_res_id", ">", 0),
            ],
            limit=limit,
        )
        if traces:
            traces.action_harvest_human_corrections()
        return True

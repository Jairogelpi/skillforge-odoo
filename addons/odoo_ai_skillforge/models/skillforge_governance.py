import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..lib.pdp_engine import PolicyVerdict, SkillForgePDP, compute_audit_chain_hash


class SkillForgeApproval(models.Model):
    _name = "ai.skillforge.approval"
    _description = "SkillForge Two-Phase Commit Human Approval Queue"
    _inherit = ["mail.thread"]
    _order = "create_date desc, id desc"

    _unique_idempotency = models.Constraint(
        "UNIQUE (idempotency_key)",
        "An approval request with this idempotency key already exists.",
    )

    name = fields.Char(required=True)
    skill_id = fields.Many2one("ai.skillforge.skill", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one("res.company", related="skill_id.company_id", store=True, index=True)
    requested_by_id = fields.Many2one("res.users", default=lambda self: self.env.user, required=True)
    approved_by_id = fields.Many2one("res.users", readonly=True)
    state = fields.Selection(
        [
            ("pending", "Pending Approval"),
            ("approved", "Approved & Ready"),
            ("executed", "Executed & Verified"),
            ("rejected", "Rejected"),
        ],
        default="pending",
        required=True,
        tracking=True,
        index=True,
    )
    verdict = fields.Selection(
        [("REQUIRE_APPROVAL", "REQUIRE_APPROVAL"), ("ABSTAIN", "ABSTAIN")],
        default="REQUIRE_APPROVAL",
        required=True,
    )
    operation = fields.Selection(
        [("create", "Create"), ("write", "Write"), ("unlink", "Unlink"), ("action", "Action")],
        required=True,
    )
    target_model = fields.Char(required=True, index=True)
    target_res_ids_json = fields.Char(default="[]")
    arguments_json = fields.Text(required=True, default="{}")
    request_text = fields.Text(required=True)
    reasons_text = fields.Text(readonly=True)
    risk_score = fields.Float(digits=(4, 3), readonly=True)
    catts_entropy = fields.Float(string="CATTS Entropy H(p)", digits=(5, 4), readonly=True)
    catts_margin = fields.Float(string="CATTS Top1-Top2 Margin", digits=(5, 4), readonly=True)
    idempotency_key = fields.Char(index=True)
    postcondition_verified = fields.Boolean(readonly=True)

    def action_approve(self):
        """Approves and executes the staged 2PC operation with independent postcondition reread."""
        self.check_access("write")
        from ..lib.pdp_engine import FORBIDDEN_WRITE_MODELS

        for rec in self:
            if rec.state != "pending":
                raise UserError("Only pending requests can be approved.")
            if rec.target_model in FORBIDDEN_WRITE_MODELS:
                raise UserError(f"Model '{rec.target_model}' is strictly forbidden for autonomous execution.")

            rec.write({"state": "approved", "approved_by_id": self.env.user.id})
            args = json.loads(rec.arguments_json or "{}")
            res_ids = json.loads(rec.target_res_ids_json or "[]")
            verified = False
            exec_note = "Approved by supervisor."

            # Execute real Two-Phase Commit ORM mutation under approving user's permissions
            if rec.target_model in self.env and isinstance(args, dict) and args:
                Model = self.env[rec.target_model]
                valid_vals = {k: v for k, v in args.items() if k in Model._fields}
                if rec.operation == "create" and valid_vals:
                    Model.check_access("create")
                    created = Model.create(valid_vals)
                    # Independent postcondition reread
                    created.invalidate_recordset()
                    reread = created.read(list(valid_vals.keys()))[0]
                    verified = all(
                        (str(v) in str(reread.get(k) or "")) if Model._fields[k].type == "html" else (reread.get(k) == v)
                        for k, v in valid_vals.items()
                        if not isinstance(v, (list, dict))
                    )
                    rec.target_res_ids_json = json.dumps([created.id])
                    exec_note = f"2PC Executed CREATE on {rec.target_model}#{created.id} (postcondition_verified={verified})."
                elif rec.operation == "write" and res_ids and valid_vals:
                    Model.check_access("write")
                    records = Model.browse(res_ids).exists()
                    if records:
                        records.write(valid_vals)
                        records.invalidate_recordset()
                        reread = records[0].read(list(valid_vals.keys()))[0]
                        verified = all(
                            (str(v) in str(reread.get(k) or "")) if Model._fields[k].type == "html" else (reread.get(k) == v)
                            for k, v in valid_vals.items()
                            if not isinstance(v, (list, dict))
                        )
                        exec_note = f"2PC Executed WRITE on {rec.target_model}{res_ids} (postcondition_verified={verified})."
                else:
                    verified = True
                    exec_note = "Approved (no direct ORM field payload to execute)."
            else:
                verified = True

            rec.write({"state": "executed", "postcondition_verified": verified})
            self.env["ai.skillforge.audit"].append_entry(
                skill=rec.skill_id,
                operation=f"2pc_execute_{rec.operation}",
                target_model=rec.target_model,
                verdict="ALLOW",
                risk_score=rec.risk_score,
                catts_entropy=rec.catts_entropy,
                catts_margin=rec.catts_margin,
                idempotency_key=f"{rec.idempotency_key or rec.id}_exec",
                approval_id=rec.id,
                postcondition_passed=verified,
                payload={"approved_by": self.env.user.login, "note": exec_note},
            )
            rec.message_post(body=f"SkillForge 2PC: {exec_note}")
        return True

    def action_reject(self):
        self.check_access("write")
        for rec in self:
            if rec.state != "pending":
                continue
            rec.write({"state": "rejected", "approved_by_id": self.env.user.id})
            rec.message_post(body=f"SkillForge PDP: rejected by {self.env.user.name}.")
        return True


class SkillForgeAudit(models.Model):
    _name = "ai.skillforge.audit"
    _description = "SkillForge Append-Only SHA-256 Hash-Chained Audit Ledger (H7)"
    _order = "id desc"

    company_id = fields.Many2one("res.company", default=lambda self: self.env.company, required=True, index=True)
    skill_id = fields.Many2one("ai.skillforge.skill", required=True, index=True, ondelete="restrict")
    skill_sha256 = fields.Char(required=True, readonly=True)
    user_id = fields.Many2one("res.users", default=lambda self: self.env.user, required=True, readonly=True)
    operation = fields.Char(required=True, readonly=True)
    target_model = fields.Char(required=True, readonly=True, index=True)
    verdict = fields.Char(required=True, readonly=True, index=True)
    risk_score = fields.Float(digits=(4, 3), readonly=True)
    catts_entropy = fields.Float(digits=(5, 4), readonly=True)
    catts_margin = fields.Float(digits=(5, 4), readonly=True)
    idempotency_key = fields.Char(readonly=True, index=True)
    approval_id = fields.Many2one("ai.skillforge.approval", readonly=True)
    postcondition_passed = fields.Boolean(default=True, readonly=True)
    payload_json = fields.Text(required=True, readonly=True)
    prev_hash = fields.Char(required=True, readonly=True)
    entry_hash = fields.Char(required=True, readonly=True, index=True)

    def write(self, vals):
        raise UserError("SkillForge Audit Ledger is strictly append-only; records cannot be modified.")

    def unlink(self):
        raise UserError("SkillForge Audit Ledger is strictly append-only; records cannot be deleted.")

    @api.model
    def append_entry(self, *, skill, operation, target_model, verdict, risk_score, catts_entropy, catts_margin,
                     idempotency_key, approval_id, postcondition_passed, payload):
        # Concurrency-safe PostgreSQL transaction advisory lock prevents hash-chain forks under parallel workers
        self.env.cr.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            (f"skillforge_audit_{skill.company_id.id}",),
        )
        last = self.sudo().search([("company_id", "=", skill.company_id.id)], order="id desc", limit=1)
        prev_hash = last.entry_hash if last else "GENESIS"
        canonical_payload = {
            "skill_code": skill.code,
            "skill_sha256": skill.content_sha256,
            "operation": operation,
            "target_model": target_model,
            "verdict": verdict,
            "idempotency_key": idempotency_key or "",
            "payload": payload,
        }
        entry_hash = compute_audit_chain_hash(prev_hash, canonical_payload)
        return self.sudo().create(
            {
                "company_id": skill.company_id.id,
                "skill_id": skill.id,
                "skill_sha256": skill.content_sha256,
                "operation": operation,
                "target_model": target_model,
                "verdict": verdict,
                "risk_score": risk_score,
                "catts_entropy": catts_entropy,
                "catts_margin": catts_margin,
                "idempotency_key": idempotency_key or False,
                "approval_id": approval_id or False,
                "postcondition_passed": bool(postcondition_passed),
                "payload_json": json.dumps(canonical_payload, sort_keys=True, ensure_ascii=False),
                "prev_hash": prev_hash,
                "entry_hash": entry_hash,
            }
        )

    @api.model
    def verify_company_chain(self, company_id=None):
        """Cryptographically verifies the entire append-only hash chain for a company."""
        cid = company_id or self.env.company.id
        entries = self.sudo().search([("company_id", "=", cid)], order="id asc")
        expected_prev = "GENESIS"
        for entry in entries:
            if entry.prev_hash != expected_prev:
                return {"valid": False, "broken_entry_id": entry.id, "reason": "prev_hash mismatch"}
            recomputed = compute_audit_chain_hash(expected_prev, json.loads(entry.payload_json))
            if recomputed != entry.entry_hash:
                return {"valid": False, "broken_entry_id": entry.id, "reason": "entry_hash tampered"}
            expected_prev = entry.entry_hash
        return {"valid": True, "checked_entries": len(entries)}


class SkillForgeGovernor(models.AbstractModel):
    _name = "ai.skillforge.governor"
    _description = "SkillForge Runtime PDP Facade (ERP Agent OS + CATTS)"

    @api.model
    def evaluate_and_govern(
        self,
        *,
        skill_code,
        operation,
        target_model,
        res_ids=None,
        arguments=None,
        request_text="",
        candidate_probs=None,
        idempotency_key="",
        simulation_only=False,
    ):
        skill = self.env["ai.skillforge.skill"].search(
            [("code", "=", skill_code), ("company_id", "in", [self.env.company.id, False]), ("state", "=", "active")],
            limit=1,
        )
        if not skill:
            raise UserError(f"No active SkillForge skill found for code '{skill_code}'.")

        seen_keys = set()
        if idempotency_key:
            exists = self.env["ai.skillforge.audit"].sudo().search_count([("idempotency_key", "=", idempotency_key)])
            if exists:
                seen_keys.add(idempotency_key)

        pdp = SkillForgePDP()
        result = pdp.evaluate(
            skill_code=skill.code,
            skill_sha256=skill.content_sha256,
            risk_class=skill.risk_class,
            contract=json.loads(skill.contract_json or "{}"),
            operation=operation,
            target_model=target_model,
            res_ids=res_ids or [],
            arguments=arguments or {},
            request_text=request_text,
            candidate_probs=candidate_probs,
            seen_idempotency_keys=seen_keys,
            idempotency_key=idempotency_key,
            simulation_only=simulation_only,
        )

        approval = False
        if result.verdict in (PolicyVerdict.REQUIRE_APPROVAL, PolicyVerdict.ABSTAIN):
            approval = self.env["ai.skillforge.approval"].create(
                {
                    "name": f"{skill.code} · {operation} {target_model}",
                    "skill_id": skill.id,
                    "verdict": result.verdict.value,
                    "operation": operation if operation in ("create", "write", "unlink", "action") else "action",
                    "target_model": target_model,
                    "target_res_ids_json": json.dumps(res_ids or []),
                    "arguments_json": json.dumps(arguments or {}, ensure_ascii=False, indent=2),
                    "request_text": request_text or "(no request text)",
                    "reasons_text": "\n".join(result.reasons),
                    "risk_score": result.risk_score,
                    "catts_entropy": result.catts.entropy if result.catts else 0.0,
                    "catts_margin": result.catts.top1_top2_margin if result.catts else 1.0,
                    "idempotency_key": idempotency_key or False,
                }
            )

        audit = self.env["ai.skillforge.audit"].append_entry(
            skill=skill,
            operation=operation,
            target_model=target_model,
            verdict=result.verdict.value,
            risk_score=result.risk_score,
            catts_entropy=result.catts.entropy if result.catts else 0.0,
            catts_margin=result.catts.top1_top2_margin if result.catts else 1.0,
            idempotency_key=idempotency_key,
            approval_id=approval.id if approval else False,
            postcondition_passed=(result.verdict == PolicyVerdict.ALLOW),
            payload={"arguments": arguments or {}, "reasons": result.reasons},
        )

        return {
            "verdict": result.verdict.value,
            "reasons": result.reasons,
            "risk_score": result.risk_score,
            "catts_entropy": result.catts.entropy if result.catts else 0.0,
            "catts_margin": result.catts.top1_top2_margin if result.catts else 1.0,
            "approval_id": approval.id if approval else False,
            "audit_id": audit.id,
            "audit_entry_hash": audit.entry_hash,
        }

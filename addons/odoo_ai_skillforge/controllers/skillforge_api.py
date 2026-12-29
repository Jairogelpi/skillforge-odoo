import difflib
import json

from odoo import http
from odoo.http import request

from ..lib.pdp_engine import SkillForgePDP
from ..sidecar.skill_compiler import SkillMarkdownCompiler


class SkillForgeController(http.Controller):
    """Odoo 20 JSON-RPC endpoints for the nightly SkillOpt-Sleep sidecar."""

    @http.route("/skillforge/api/v1/skills/active", type="jsonrpc", auth="user")
    def get_active_skills(self, code=None):
        Skill = request.env["ai.skillforge.skill"]
        Skill.check_access("read")
        domain = [("state", "=", "active")]
        if code:
            domain.append(("code", "=", code))
        skills = Skill.search(domain)
        return [s.export_sidecar_bundle() for s in skills]

    @http.route("/skillforge/api/v1/traces/harvest", type="jsonrpc", auth="user")
    def harvest_traces(self, limit=200, mark_harvested=True):
        Trace = request.env["ai.skillforge.trace"]
        Trace.check_access("read")
        if mark_harvested:
            Trace.check_access("write")
        traces = Trace.search([("harvested_for_sleep", "=", False)], limit=int(limit))
        # Ensure latest human overrides from mail.tracking.value are captured first
        if traces and Trace.has_access("write"):
            traces.filtered(lambda t: not t.human_corrected).action_harvest_human_corrections()

        payload = []
        for t in traces:
            payload.append(
                {
                    "id": t.id,
                    "skill_code": t.skill_id.code,
                    "skill_version": t.skill_id.version,
                    "target_model": t.target_model,
                    "target_res_id": t.target_res_id,
                    "request_text": t.request_text,
                    "trajectory": json.loads(t.trajectory_json or "[]"),
                    "policy_decision": t.policy_decision,
                    "postcondition_passed": t.postcondition_passed,
                    "tokens_used": t.tokens_used,
                    "tool_calls_count": t.tool_calls_count,
                    "deterministic_score": t.deterministic_score,
                    "human_corrected": t.human_corrected,
                    "human_diff": json.loads(t.human_diff_json or "[]"),
                }
            )
        if mark_harvested and traces:
            traces.write({"harvested_for_sleep": True})
        return {"count": len(payload), "traces": payload}

    @http.route("/skillforge/api/v1/proposals/stage", type="jsonrpc", auth="user")
    def stage_proposal(
        self,
        skill_code,
        name,
        proposed_markdown,
        proposed_slow_update="",
        edit_diff_summary="",
        baseline_score=0.0,
        candidate_score=0.0,
        wilson_lower_bound=0.0,
        critical_regressions=0,
        unauthorized_mutations=0,
        mcnemar_improved=0,
        mcnemar_regressed=0,
        token_delta_pct=0.0,
        gate_passed=False,
        gate_reason="",
        proposed_execution_tier=False,
    ):
        Skill = request.env["ai.skillforge.skill"]
        Proposal = request.env["ai.skillforge.proposal"]
        Proposal.check_access("create")

        base_skill = Skill.search(
            [("code", "=", skill_code), ("state", "=", "active")],
            limit=1,
        )
        if not base_skill:
            return {"status": "error", "message": f"No active skill found for code '{skill_code}'."}

        proposal = Proposal.create(
            {
                "name": name,
                "base_skill_id": base_skill.id,
                "proposed_markdown": proposed_markdown,
                "proposed_slow_update": proposed_slow_update,
                "proposed_execution_tier": proposed_execution_tier or False,
                "edit_diff_summary": edit_diff_summary,
                "baseline_score": float(baseline_score),
                "candidate_score": float(candidate_score),
                "wilson_lower_bound": float(wilson_lower_bound),
                "critical_regressions": int(critical_regressions),
                "unauthorized_mutations": int(unauthorized_mutations),
                "mcnemar_improved": int(mcnemar_improved),
                "mcnemar_regressed": int(mcnemar_regressed),
                "token_delta_pct": float(token_delta_pct),
                "gate_passed": bool(gate_passed),
                "gate_reason": gate_reason,
            }
        )
        return {"status": "staged", "proposal_id": proposal.id, "gate_passed": proposal.gate_passed}

    @http.route("/skillforge/api/v1/pdp/evaluate", type="jsonrpc", auth="user")
    def evaluate_pdp(
        self,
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
        """Real-time SOTA Policy Decision Point endpoint (ERP Agent OS + CATTS + Hash Ledger)."""
        Governor = request.env["ai.skillforge.governor"]
        return Governor.evaluate_and_govern(
            skill_code=skill_code,
            operation=operation,
            target_model=target_model,
            res_ids=res_ids or [],
            arguments=arguments or {},
            request_text=request_text,
            candidate_probs=candidate_probs,
            idempotency_key=idempotency_key,
            simulation_only=bool(simulation_only),
        )

    @http.route("/skillforge/api/v1/audit/verify", type="jsonrpc", auth="user")
    def verify_audit_chain(self):
        Audit = request.env["ai.skillforge.audit"]
        Audit.check_access("read")
        return Audit.verify_company_chain()

    @http.route("/skillforge/api/v1/systray/summary", type="jsonrpc", auth="user")
    def systray_summary(self):
        Proposal = request.env["ai.skillforge.proposal"]
        Approval = request.env["ai.skillforge.approval"]
        Bullet = request.env["ai.skillforge.bullet"]
        Proposal.check_access("read")
        Approval.check_access("read")

        pending_proposals = Proposal.search([("state", "=", "pending")], limit=5)
        pending_approvals = Approval.search([("state", "=", "pending")], limit=5)
        provisional_bullets = Bullet.search_count([("state", "=", "provisional")]) if Bullet.has_access("read") else 0

        return {
            "total_pending": len(pending_proposals) + len(pending_approvals),
            "provisional_bullets": provisional_bullets,
            "proposals": [
                {
                    "id": p.id,
                    "name": p.name,
                    "gate_passed": p.gate_passed and p.critical_regressions == 0 and p.unauthorized_mutations == 0,
                    "candidate_score": p.candidate_score,
                    "token_delta_pct": p.token_delta_pct,
                }
                for p in pending_proposals
            ],
            "approvals": [
                {
                    "id": a.id,
                    "name": a.name,
                    "verdict": a.verdict,
                    "target_model": a.target_model,
                    "risk_score": a.risk_score,
                }
                for a in pending_approvals
            ],
        }

    @http.route("/skillforge/api/v1/dashboard/briefing", type="jsonrpc", auth="user")
    def dashboard_briefing(self):
        Skill = request.env["ai.skillforge.skill"]
        Proposal = request.env["ai.skillforge.proposal"]
        Trace = request.env["ai.skillforge.trace"]
        Approval = request.env["ai.skillforge.approval"]
        Audit = request.env["ai.skillforge.audit"]
        Bullet = request.env["ai.skillforge.bullet"]

        Skill.check_access("read")
        Proposal.check_access("read")

        active_skills = Skill.search([("state", "=", "active")])
        all_skills = Skill.search([], order="version asc", limit=30)
        proposals = Proposal.search([], order="create_date desc", limit=50)
        approvals = Approval.search([("state", "=", "pending")], order="create_date desc", limit=20)
        bullets = Bullet.search([("state", "=", "provisional")], order="create_date desc", limit=15)
        recent_traces = Trace.search([], order="create_date desc", limit=100)
        recent_corrections = Trace.search([("human_corrected", "=", True)], order="create_date desc", limit=10)

        # Tier distribution across active skills & traces
        tier_counts = {"X0": 0, "X1": 0, "X2": 0, "X3": 0}
        for s in active_skills:
            if s.execution_tier in tier_counts:
                tier_counts[s.execution_tier] += 1
        total_runs = len(recent_traces)
        actual_tokens = sum(recent_traces.mapped("tokens_used"))
        baseline_tokens = max(total_runs * 1800, actual_tokens)
        saved_tokens = max(0, baseline_tokens - actual_tokens)
        token_savings_pct = round((saved_tokens / baseline_tokens) * 100.0, 1) if baseline_tokens else 0.0
        # Conservative EUR savings vs Odoo IAP (~1 EUR per 2000-token multi-step agent run)
        eur_saved = round((saved_tokens / 1800.0) * 1.0, 2)

        # Risks blocked counter from Audit Ledger
        blocked_deny = Audit.search_count([("verdict", "=", "DENY")])
        blocked_approval = Audit.search_count([("verdict", "=", "REQUIRE_APPROVAL")])
        blocked_abstain = Audit.search_count([("verdict", "=", "ABSTAIN")])

        # Evolution curve points (version history or seeded demo progression if fresh DB)
        evolution_points = []
        for s in all_skills:
            evolution_points.append(
                {
                    "label": f"{s.code} v{s.version}",
                    "score": round(s.wilson_lower_bound or 0.5, 3),
                    "tokens": round(s.avg_tokens or 1200.0, 1),
                }
            )
        if len(evolution_points) < 2:
            evolution_points = [
                {"label": "Day 0 (Native)", "score": 0.35, "tokens": 1800},
                {"label": "Day 1 (Online ACE)", "score": 0.68, "tokens": 1240},
                {"label": "Day 2 (CMO Gate)", "score": 0.89, "tokens": 780},
                {"label": "Day 3 (X1 Compiled)", "score": 0.96, "tokens": 410},
            ]

        def build_semantic_diff(old_text, new_text):
            diff_lines = []
            for line in difflib.ndiff((old_text or "").splitlines(), (new_text or "").splitlines()):
                if line.startswith("+ "):
                    diff_lines.append({"type": "add", "text": line[2:]})
                elif line.startswith("- "):
                    diff_lines.append({"type": "del", "text": line[2:]})
                elif line.startswith("  "):
                    diff_lines.append({"type": "ctx", "text": line[2:]})
            return diff_lines

        proposal_items = []
        for p in proposals:
            proposal_items.append(
                {
                    "id": p.id,
                    "name": p.name,
                    "base_skill_name": f"{p.base_skill_id.code} v{p.base_skill_id.version}",
                    "state": p.state,
                    "baseline_score": p.baseline_score,
                    "candidate_score": p.candidate_score,
                    "score_delta": p.score_delta,
                    "wilson_lower_bound": p.wilson_lower_bound,
                    "critical_regressions": p.critical_regressions,
                    "unauthorized_mutations": p.unauthorized_mutations,
                    "token_delta_pct": p.token_delta_pct,
                    "gate_passed": p.gate_passed,
                    "gate_reason": p.gate_reason or "",
                    "deployed_skill_id": p.deployed_skill_id.id if p.deployed_skill_id else False,
                    "slow_update_block": p.proposed_slow_update or p.base_skill_id.slow_update_block or "",
                    "diff_lines": build_semantic_diff(p.base_skill_id.skill_markdown, p.proposed_markdown),
                    "edit_diff_summary": p.edit_diff_summary or "",
                }
            )

        return {
            "kpis": {
                "active_skills": len(active_skills),
                "pending_proposals": sum(1 for p in proposals if p.state == "pending"),
                "pending_approvals": len(approvals),
                "provisional_bullets": len(bullets),
                "human_corrections": Trace.search_count([("human_corrected", "=", True)]),
                "token_savings_pct": token_savings_pct,
                "eur_saved": eur_saved,
                "blocked_deny": blocked_deny,
                "blocked_approval": blocked_approval,
                "blocked_abstain": blocked_abstain,
                "tier_counts": tier_counts,
            },
            "evolution_points": evolution_points,
            "proposals": proposal_items,
            "approvals": [
                {
                    "id": a.id,
                    "name": a.name,
                    "verdict": a.verdict,
                    "operation": a.operation,
                    "target_model": a.target_model,
                    "department": (
                        "commercial" if "sale" in (a.target_model or "") or "partner" in (a.target_model or "")
                        else ("accounting" if "account" in (a.target_model or "") else "purchasing")
                    ),
                    "risk_score": a.risk_score,
                    "catts_entropy": a.catts_entropy,
                    "catts_margin": a.catts_margin,
                    "reasons_text": a.reasons_text or "",
                }
                for a in approvals
            ],
            "online_bullets": [
                {
                    "id": b.id,
                    "skill_code": b.skill_id.code,
                    "department": b.department,
                    "domain": b.domain,
                    "rule_text": b.rule_text,
                    "helpful_count": b.helpful_count,
                    "has_pgvector": b.has_pgvector_index,
                    "source_human_summary": b.source_human_summary or "Capturado en vivo",
                }
                for b in bullets
            ],
            "trace_timelines": [
                {
                    "id": t.id,
                    "skill_code": t.skill_id.code,
                    "target_model": t.target_model,
                    "target_res_id": t.target_res_id,
                    "department": (
                        "commercial" if "sale" in (t.target_model or "") or "partner" in (t.target_model or "")
                        else ("accounting" if "account" in (t.target_model or "") else "purchasing")
                    ),
                    "request_text": t.request_text,
                    "policy_decision": t.policy_decision,
                    "tokens_used": t.tokens_used,
                    "tool_calls_count": t.tool_calls_count,
                    "deterministic_score": t.deterministic_score,
                    "human_corrected": t.human_corrected,
                    "corrected_by": t.human_corrected_by_id.name if t.human_corrected_by_id else "",
                    "steps": json.loads(t.trajectory_json or "[]") or [
                        {"tool": "pdp_policy_check", "detail": f"Veredicto: {t.policy_decision}"},
                        {"tool": f"orm_execute:{t.target_model}", "detail": f"Registro #{t.target_res_id}"},
                    ],
                    "human_diff": json.loads(t.human_diff_json or "[]"),
                }
                for t in recent_traces[:20]
            ],
            "recent_corrections": [
                {
                    "id": t.id,
                    "target_model": t.target_model,
                    "target_res_id": t.target_res_id,
                    "corrected_by": t.human_corrected_by_id.name if t.human_corrected_by_id else "Supervisor",
                    "diff_json": t.human_diff_json or "[]",
                }
                for t in recent_corrections
            ],
        }

    @http.route("/skillforge/api/v1/bullets/search", type="jsonrpc", auth="user")
    def search_bullets_semantic(self, query_text="", top_k=5):
        Bullet = request.env["ai.skillforge.bullet"]
        return Bullet.search_relevant_bullets(query_text=query_text, top_k=int(top_k))

    @http.route("/skillforge/api/v1/simulate", type="jsonrpc", auth="user")
    def simulate_what_if(
        self,
        category="fee_quote",
        operation="create",
        target_model="sale.order",
        quoted_price_eur=1000.0,
        unit_cost_eur=850.0,
        discount_pct=18.0,
        candidate_probs=None,
        skill_code=None,
    ):
        """Live What-If Simulator (SIMULATE): zero DB mutations, real PDP + CATTS + X0-X3 routing."""
        Skill = request.env["ai.skillforge.skill"]
        Skill.check_access("read")
        skill = Skill.search(
            [("code", "=", skill_code), ("state", "=", "active")] if skill_code else [("state", "=", "active")],
            limit=1,
        )
        contract = json.loads(skill.contract_json or "{}") if skill else {
            "min_fee_margin_pct": 20.0,
            "max_discount_pct": 15.0,
            "require_approval_above_eur": 5000.0,
        }
        skill_md = skill.skill_markdown if skill else (
            "- Comprobar siempre el FEE (>=20%) y coste actualizado.\n"
            "- Detectar facturas duplicadas.\n"
            "- Clasificar anticipos en 407000.\n"
        )
        pdp = SkillForgePDP()
        res = pdp.evaluate(
            skill_code=skill.code if skill else "esenssi_fee_sim",
            skill_sha256=skill.content_sha256 if skill else "sim",
            risk_class=skill.risk_class if skill else "R2",
            contract=contract,
            operation=operation,
            target_model=target_model,
            arguments={
                "quoted_price_eur": float(quoted_price_eur),
                "unit_cost_eur": float(unit_cost_eur),
                "discount_pct": float(discount_pct),
            },
            candidate_probs=candidate_probs or [0.88, 0.08, 0.04],
            simulation_only=False,
        )
        manifest = SkillMarkdownCompiler().compile(
            skill_code=skill.code if skill else "esenssi_fee_sim",
            skill_version=skill.version if skill else 1,
            skill_markdown=skill_md,
            contract=contract,
        )
        tier = "X1" if category in manifest.x1_categories else "X3"
        est_tokens = 0 if tier == "X1" else 1450
        est_eur_saved = 1.0 if tier == "X1" else 0.15
        return {
            "verdict": res.verdict.value,
            "reasons": res.reasons,
            "risk_score": res.risk_score,
            "catts_entropy": res.catts.entropy if res.catts else 0.0,
            "catts_margin": res.catts.top1_top2_margin if res.catts else 1.0,
            "catts_uncertain": res.catts.uncertain if res.catts else False,
            "execution_tier": tier,
            "estimated_tokens": est_tokens,
            "estimated_eur_saved": est_eur_saved,
        }

    @http.route("/skillforge/api/v1/onboarding/seed", type="jsonrpc", auth="user")
    def seed_esenssi(self):
        Skill = request.env["ai.skillforge.skill"]
        return Skill.seed_esenssi_quickstart()

    @http.route("/skillforge/api/v1/llm/test", type="jsonrpc", auth="user")
    def test_llm_gateway(self, prompt="Responde solo OK"):
        Skill = request.env["ai.skillforge.skill"]
        return Skill.run_gateway_completion(
            system_prompt="Eres SkillForge AI en Odoo 20. Responde de forma ultra concisa.",
            user_prompt=prompt,
            max_tokens=32,
        )

    @http.route("/skillforge/api/v1/pack/export", type="jsonrpc", auth="user")
    def export_partner_pack(self, skill_code):
        Skill = request.env["ai.skillforge.skill"]
        skill = Skill.search([("code", "=", skill_code), ("state", "=", "active")], limit=1)
        if not skill:
            return {"status": "error", "message": f"No active skill found for '{skill_code}'."}
        return {"status": "ok", "pack": skill.export_anonymized_pack()}

    @http.route("/skillforge/api/v1/pack/import", type="jsonrpc", auth="user")
    def import_partner_pack(self, pack_data):
        Skill = request.env["ai.skillforge.skill"]
        imported = Skill.import_partner_pack(pack_data)
        return {"status": "imported", "skill_id": imported.id, "code": imported.code, "version": imported.version}

    @http.route("/skillforge/api/v1/cfo/digest", type="jsonrpc", auth="user")
    def get_cfo_digest(self, days=7):
        return request.env["ai.skillforge.cfo.digest"].generate_weekly_digest(days=int(days))

    @http.route("/skillforge/api/v1/cfo/send", type="jsonrpc", auth="user")
    def send_cfo_digest_now(self):
        digest = request.env["ai.skillforge.cfo.digest"]._cron_send_weekly_cfo_digest()
        return {"status": "sent", "subject": digest["subject"]}

    @http.route("/skillforge/api/v1/proposals/reject", type="jsonrpc", auth="user")
    def reject_proposal_with_reason(self, proposal_id, reason=""):
        Proposal = request.env["ai.skillforge.proposal"]
        Proposal.check_access("write")
        rec = Proposal.browse(int(proposal_id)).exists()
        if not rec:
            return {"status": "error", "message": "Proposal not found"}
        rec.action_reject(reason=reason)
        return {"status": "rejected", "mem_gepa_recorded": bool((reason or "").strip())}

    @http.route("/skillforge/api/v1/aggregate", type="jsonrpc", auth="user")
    def aggregate_records_safe(self, model_name, domain=None, groupby=None, aggregates=None, limit=50):
        """Priority #3 (Odoo 20 native): Server-side aggregation via formatted_read_group / _read_group.
        Returns compact totals + counts + opaque handles without dumping raw lines into LLM context.
        """
        if model_name not in request.env:
            return {"status": "error", "message": f"Unknown model '{model_name}'."}
        Model = request.env[model_name]
        Model.check_access("read")
        dom = domain or []
        gb = groupby or []
        aggs = aggregates or ["__count"]
        if hasattr(Model, "formatted_read_group"):
            rows = Model.formatted_read_group(dom, groupby=gb, aggregates=aggs, limit=int(limit))
        else:
            raw = Model._read_group(dom, groupby=gb, aggregates=aggs, limit=int(limit))
            rows = [list(r) for r in raw]
        return {"status": "ok", "model": model_name, "group_count": len(rows), "groups": rows}

    @http.route("/skillforge/api/v1/resource2skill/distill", type="jsonrpc", auth="user")
    def distill_resource2skill(self, target_model="res.partner", days=14, use_llm=False):
        return request.env["ai.skillforge.resource2skill"].distill_expert_workflows(
            target_model=target_model,
            days=int(days),
            use_llm=bool(use_llm),
        )

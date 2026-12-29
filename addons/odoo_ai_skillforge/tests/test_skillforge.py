from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestSkillForge(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.skill_v1 = cls.env["ai.skillforge.skill"].create(
            {
                "name": "Unit Test FEE Guard",
                "code": "unit_test_fee_guard",
                "risk_class": "R2",
                "execution_tier": "X3",
                "skill_markdown": "# v1\nCheck product cost before quoting.",
                "slow_update_block": "Never sell below 20% FEE margin.",
                "contract_json": '{"min_fee_margin_pct": 20.0, "max_discount_pct": 15.0}',
            }
        )
        cls.skill_v1.action_activate()

    def test_01_proposal_blocked_when_gate_failed(self):
        proposal = self.env["ai.skillforge.proposal"].create(
            {
                "name": "Bad Nightly Proposal",
                "base_skill_id": self.skill_v1.id,
                "proposed_markdown": "# v2 bad\nAlways give 30% discount.",
                "baseline_score": 0.80,
                "candidate_score": 0.60,
                "wilson_lower_bound": 0.45,
                "critical_regressions": 1,
                "unauthorized_mutations": 0,
                "gate_passed": False,
                "gate_reason": "1 critical regression on D_crit",
            }
        )
        with self.assertRaises(UserError):
            proposal.action_approve_and_deploy()

    def test_02_proposal_deploy_and_1click_rollback(self):
        proposal = self.env["ai.skillforge.proposal"].create(
            {
                "name": "Validated Nightly Proposal",
                "base_skill_id": self.skill_v1.id,
                "proposed_markdown": "# v2\nCheck product cost, FEE >= 20%, discount <= 15%.",
                "baseline_score": 0.65,
                "candidate_score": 0.96,
                "wilson_lower_bound": 0.84,
                "critical_regressions": 0,
                "unauthorized_mutations": 0,
                "token_delta_pct": -55.0,
                "gate_passed": True,
                "gate_reason": "All gates passed",
            }
        )
        deployed = proposal.action_approve_and_deploy()
        self.assertEqual(deployed.version, 2)
        self.assertEqual(deployed.state, "active")
        self.assertEqual(self.skill_v1.state, "archived")
        self.assertEqual(deployed.parent_version_id, self.skill_v1)

        # 1-click rollback restores v1
        deployed.action_rollback()
        self.assertEqual(deployed.state, "archived")
        self.assertEqual(self.skill_v1.state, "active")

    def test_03_trace_logging(self):
        trace = self.env["ai.skillforge.trace"].log_execution(
            skill_code="unit_test_fee_guard",
            target_model="res.partner",
            target_res_id=self.env.user.partner_id.id,
            request_text="Prepare 1000 EUR quote",
            trajectory=[{"tool": "read_cost"}, {"tool": "create_quote"}],
            tokens_used=640,
            tool_calls_count=2,
            deterministic_score=1.0,
        )
        self.assertTrue(trace)
        self.assertEqual(trace.skill_id, self.skill_v1)
        self.assertEqual(trace.tokens_used, 640)

    def test_04_esenssi_seeder_2pc_execution_and_audit_chain(self):
        res = self.env["ai.skillforge.skill"].seed_esenssi_quickstart()
        self.assertTrue(res["created"])

        approval = self.env["ai.skillforge.approval"].search(
            [("idempotency_key", "=", "demo-esenssi-2pc-001")], limit=1
        )
        self.assertTrue(approval)
        self.assertEqual(approval.state, "pending")

        # Execute real Two-Phase Commit mutation + independent postcondition reread
        approval.action_approve()
        self.assertEqual(approval.state, "executed")
        self.assertTrue(approval.postcondition_verified)

        # Verify SHA-256 hash-chained audit ledger integrity
        chain_status = self.env["ai.skillforge.audit"].verify_company_chain()
        self.assertTrue(chain_status["valid"])
        self.assertGreaterEqual(chain_status["checked_entries"], 3)

        # Verify Salto 2: real PostgreSQL pgvector HNSW semantic retrieval on ACE bullets
        hits = self.env["ai.skillforge.bullet"].search_relevant_bullets(
            query_text="cliente VIP descuento 5% margen",
            top_k=3,
            min_similarity=0.05,
        )
        self.assertTrue(hits)
        self.assertGreater(hits[0]["similarity"], 0.1)

    def test_05_partner_pack_anonymization_and_tamper_protection(self):
        self.skill_v1.skill_markdown = "Contacta a juan@esenssi.com o IBAN ES9121000418450200051332 para FEE."
        pack = self.skill_v1.export_anonymized_pack()
        self.assertNotIn("juan@esenssi.com", pack["payload"]["skill_markdown"])
        self.assertNotIn("ES9121000418450200051332", pack["payload"]["skill_markdown"])
        self.assertIn("[REDACTED_EMAIL]", pack["payload"]["skill_markdown"])
        self.assertIn("[REDACTED_IBAN]", pack["payload"]["skill_markdown"])

        # Importing valid signed pack succeeds
        imported = self.env["ai.skillforge.skill"].import_partner_pack(pack)
        self.assertEqual(imported.version, 2)
        self.assertEqual(imported.state, "draft")

        # Tampering with payload MUST be blocked
        pack["payload"]["skill_markdown"] += "\nBackdoor rule"
        with self.assertRaises(UserError):
            self.env["ai.skillforge.skill"].import_partner_pack(pack)

    def test_06_cfo_weekly_digest_and_resource2skill(self):
        digest = self.env["ai.skillforge.cfo.digest"].generate_weekly_digest(days=7)
        self.assertIn("SkillForge AI", digest["subject"])
        self.assertTrue(digest["metrics"]["audit_valid"])

        # Trigger a tracked change on res.partner to verify Resource2Skill passive distillation
        partner = self.env["res.partner"].create({"name": "R2S Expert Partner"})
        partner.write({"name": "R2S Expert Partner Verified"})
        res = self.env["ai.skillforge.resource2skill"].distill_expert_workflows(
            target_model="res.partner", days=1, min_occurrences=1, use_llm=False
        )
        self.assertIsInstance(res, dict)

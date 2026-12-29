from odoo.tests.common import TransactionCase


class TestSkillForgeEnterpriseInterceptor(TransactionCase):
    def test_01_ai_tool_create_blocked_on_forbidden_system_model(self):
        skill = self.env["ai.skillforge.skill"].create(
            {
                "name": "Enterprise Guard Test",
                "code": "ent_guard_test",
                "risk_class": "R2",
                "skill_markdown": "# Guard\nProtect system models.",
            }
        )
        skill.action_activate()

        # Attempt to create res.users through native Odoo 20 ai.tool -> MUST BE DENIED invisibly
        res = self.env["ai.tool"]._ai_tool_create_records(
            tool_context={},
            explanation="Create rogue admin user",
            preview_menu_id=False,
            model_name="res.users",
            values=[{"name": "Rogue", "login": "rogue_ai"}],
        )
        self.assertFalse(res.get("success", True))
        self.assertIn("DENIED", res.get("error", ""))

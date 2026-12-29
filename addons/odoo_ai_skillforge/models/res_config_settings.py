from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    skillforge_llm_provider = fields.Selection(
        [
            ("vercel_ai_gateway", "Vercel AI Gateway (Token Pass / Multi-Model)"),
            ("ollama", "Ollama / vLLM Local (On-Premise, 0 fuga de datos)"),
            ("openai_compatible", "OpenAI / OpenRouter / Azure (BYOK)"),
            ("anthropic", "Anthropic Claude (BYOK)"),
            ("offline_mock", "Modo Offline / Demo (0 coste API)"),
        ],
        string="Proveedor LLM",
        default="vercel_ai_gateway",
        config_parameter="skillforge.llm_provider",
    )
    skillforge_llm_model = fields.Char(
        string="Modelo LLM",
        default="zai/glm-5.3-flash",
        config_parameter="skillforge.llm_model",
        help="Ej.: zai/glm-5.3-flash ($0.15/1M), deepseek/deepseek-v4.1-flash, amazon/ergo-1.0 o qwen3.5-4b local.",
    )
    skillforge_llm_base_url = fields.Char(
        string="Endpoint API",
        default="https://ai-gateway.vercel.sh/v1/chat/completions",
        config_parameter="skillforge.llm_base_url",
    )
    skillforge_llm_api_key = fields.Char(
        string="API Key (oculta)",
        config_parameter="skillforge.llm_api_key",
        help="Se guarda únicamente en ir.config_parameter de PostgreSQL. Nunca se expone en código.",
    )
    skillforge_drift_threshold = fields.Float(
        string="Umbral de deriva para micro-consolidación",
        default=0.10,
        config_parameter="skillforge.drift_threshold",
        help="Porcentaje mínimo de error o correcciones humanas para disparar un ciclo SkillOpt.",
    )
    skillforge_auto_sync_enterprise = fields.Boolean(
        string="Sincronizar automáticamente con Odoo 20 Enterprise (ai.skill)",
        default=True,
        config_parameter="skillforge.auto_sync_enterprise",
    )

    def action_test_skillforge_llm(self):
        """Tests the configured LLM provider directly from Odoo 20 Settings."""
        self.ensure_one()
        self.execute()
        res = self.env["ai.skillforge.skill"].run_gateway_completion(
            system_prompt="Responde en 3 palabras.",
            user_prompt="Di: SkillForge Odoo20 OK",
            max_tokens=128,
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": f"Conexión OK ({res['model']})",
                "message": (
                    f"Respuesta: «{res['content'][:80]}» · "
                    f"{res['total_tokens']} tokens · €{res['estimated_cost_eur']:.6f}"
                ),
                "type": "success",
                "sticky": False,
            },
        }

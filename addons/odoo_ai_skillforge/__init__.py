from . import controllers, models


def uninstall_hook(env):
    """Odoo leaves the parameters that nobody declared, and one of them is the key of the AI provider."""
    env["ir.config_parameter"].search([("key", "=like", "skillforge.%")]).unlink()

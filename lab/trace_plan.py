"""Use the exact compiler shipped with the add-on, without importing Odoo."""

import runpy
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "addons/odoo_ai_skillforge/tools"
sys.path.insert(0, str(TOOLS))
compiler = runpy.run_path(str(TOOLS / "trace_plan.py"))
Learner, fit = compiler["Learner"], compiler["fit"]

"""Run as the Odoo service user in the same environment. No database or API calls."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "addons/odoo_ai_skillforge/tools"))
import program  # noqa: E402


def main():
    request = "Set contact #5 color to 9"
    recipe = program.compile_slots({"color": 0}, [[1], [2], [3]])
    try:
        actual = program.run(program.parse(request)[0], "res.partner", recipe, request, None)
        if actual != {"model": "res.partner", "ids": [5], "values": {"color": 9}}:
            raise RuntimeError("Unexpected interpreter result")
    except Exception as exc:
        print(f"Monty unavailable ({type(exc).__name__}). Check requirements.txt, "
              "MONTY_BIN and executable permissions.", file=sys.stderr)
        return 1
    finally:
        program.close_pool()
    print("Monty passed the isolated update check.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Families of the ten areas of the plan, written by another model. flow_writer.py stays as it was for the reserve of INV-02B.

python lab/flow_writer_erp.py OUT.py REPORT.json dev AREA[,AREA...]   To work on the engine. They prove nothing.
python lab/flow_writer_erp.py OUT.py REPORT.json final                50 with the quotas of the plan. Only after freezing the engine.
Needs AI_GATEWAY_API_KEY, the container and FLOW_DB=forge_erp. No filter asks SkillForge anything.
"""

import ast
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import flow_bench
import flow_writer as writer

LAB = Path(__file__).parent
# How many of each the plan asks for, and what they are about.
AREAS = {
    "ventas": (7, "presupuestos y pedidos de venta y sus líneas (sale.order, sale.order.line)"),
    "compras": (6, "solicitudes de compra, sus líneas y tarifas de proveedor (purchase.order, purchase.order.line, product.supplierinfo)"),
    "inventario": (6, "entregas, recepciones y traslados con sus movimientos, reglas de reabastecimiento, ubicaciones y existencias "
                      "(stock.picking, stock.move, stock.warehouse.orderpoint, stock.location, stock.quant solo para leer)"),
    "contabilidad": (7, "facturas y abonos de cliente y de proveedor en borrador, sus líneas, fechas y referencias (account.move, account.move.line)"),
    "fabricacion": (5, "listas de materiales con sus componentes y órdenes de fabricación en borrador o confirmadas (mrp.bom, mrp.bom.line, mrp.production)"),
    "crm": (4, "oportunidades, etapas y equipos (crm.lead, crm.stage, crm.team)"),
    "rrhh": (3, "empleados, departamentos, responsables y puestos (hr.employee, hr.department, hr.job)"),
    "proyectos": (3, "proyectos, tareas, etapas y partes de horas (project.project, project.task, project.task.type, account.analytic.line)"),
    "analisis": (5, "totales, medias, máximos, repartos, umbrales o agrupaciones entre varios documentos, cuyo resultado se escribe en otro"),
    "personalizados": (4, "procesos propios de una empresa que leen de un tipo de documento y crean o cambian otro distinto, de áreas diferentes"),
}
NOTES = """
Notas de Odoo 20:
- stock.move no tiene name. La cantidad pedida es product_uom_qty. Un traslado se confirma con action_confirm().
- No valides traslados ni termines órdenes de fabricación. mrp.production: product_qty, state, date_start, origin; se confirma con action_confirm().
- project.task: user_ids (varios usuarios), stage_id, priority ("0" o "1"), allocated_hours, date_deadline. No lleva is_closed en las búsquedas.
- hr.employee: parent_id es el responsable; department_id y job_id se escriben en el empleado.
- Cada búsqueda de la solución se limita a los documentos que nombra la petición: por cliente, categoría, proyecto, departamento u otro nombre único.
"""


def write(job):
    area, turn, many = job
    families, reserved = ((LAB / f"{n}.py").read_text(encoding="utf-8") for n in ("flow_families", "flow_reserved"))
    sample = "\n\n".join(re.search(rf"def {n}\(.*?(?=\n\n\ndef |\n\n\nFAMILIES)", families, re.S)[0] for n in ("discount_tier", "top_leads", "buy_for_order"))
    worlds = (families.split("def quote_two")[0].split("CITIES =")[1] + reserved.split("from flow_families")[1].split("\n", 1)[1].split("# Sales")[0]
              + (LAB / "flow_erp.py").read_text(encoding="utf-8").split("import World as Base")[1])
    used = re.findall(r'f"([^"]{40,})', families + reserved + "".join(p.read_text(encoding="utf-8") for p in LAB.glob("flow_reserved2*.py")) + "".join(
        p.read_text(encoding="utf-8") for p in LAB.glob("flow_dev*.py")))
    text = writer.ask(writer.WRITER, writer.RULES + NOTES + "Ayudas disponibles:\nCITIES =" + worlds + "\nEjemplos de forma:\n" + sample,
                      f"Escribe {many} funciones distintas sobre: {AREAS[area][1]}.\nVaría la dificultad: un tercio sencillas, un tercio medias y un tercio con varios "
                      "pasos o documentos relacionados. No repitas estos procesos ya usados:\n- " + "\n- ".join(u[:110] for u in used)
                      + "\n\nResponde solo con un bloque de código Python con las funciones, sin FAMILIES ni imports.")
    code = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    source = code[1] if code else text
    out = []
    # Each one alone, so that one that is not Python does not spoil the rest.
    for i, part in enumerate(re.findall(r"^def .*?(?=^def |\Z)", source, re.S | re.M)):
        name = f"{area}_{turn * 20 + i + 1:02d}"
        try:
            node = ast.parse(part).body[0]
        except SyntaxError:
            print("not Python", name, flush=True)
            continue
        out.append((name, re.sub(rf"\b{node.name}\b", name, ast.get_source_segment(part, node)), writer.safe(node)))
    return out


def module(items, what):
    return (f'"""{what} Written by {writer.WRITER}. See docs/protocol-inv02d.md."""\n\n'
            "from datetime import timedelta\n\nfrom odoo import fields\n\nfrom flow_erp import World\nfrom flow_families import CITIES, spanish\n"
            "from flow_reserved import each\n\n\n" + "\n\n\n".join(source for _, source in items)
            + "\n\n\nFAMILIES = (\n    " + ",\n    ".join(name for name, _ in items) + ",\n)\n")


def main(out, report, stage, areas=None):
    final = stage == "final"
    areas = list(AREAS) if final else areas.split(",")
    with ThreadPoolExecutor(6) as pool:
        # Twice what is needed: some do not work or are not clear.
        written = [item for items in pool.map(write, [(a, t, 8) for a in areas for t in range(2 if final else 1)]) for item in items]
    told = {name: "" if ok else "usa algo no permitido" for name, _, ok in written}
    items = [(name, source) for name, source, ok in written if ok]
    draft = LAB / "flow_draft.py"
    draft.write_text(module(items, "Draft."), encoding="utf-8")
    checks = {}
    with ThreadPoolExecutor(6) as pool:
        for rows in pool.map(lambda i: flow_bench.run(dict(module="flow_draft", model="none", seed="x", check=True, only=[n for n, _ in items[i::6]])),
                             range(min(6, len(items)))):
            checks.update({row["family"]: row for row in rows})
    draft.replace(Path(report).with_suffix(".draft.py"))
    for name, _ in items:
        row = checks.get(name, {"error": "no se ejecutó"})
        masks = {re.sub(r"\d+([.,/]\d+)*", "0", re.sub("«.*?»", "«»", text)) for text in row.get("texts", [])}
        told[name] = ("la solución falla: " + row["error"][-300:] if "error" in row else "a veces no cambia nada" if row["empty"]
                      else "la redacción cambia" if len(masks) != 1 else "")
    good = [(name, source) for name, source in items if not told[name]]
    with ThreadPoolExecutor(6) as pool:
        for name, ok, why in pool.map(writer.judge, [(n, s, checks[n]["texts"]) for n, s in good]):
            told[name] = "" if ok else "no clara o no correcta: " + why
    good = [item for item in good if not told[item[0]]]
    chosen = [item for a in areas for item in [g for g in good if g[0].rsplit("_", 1)[0] == a][: AREAS[a][0] if final else None]]
    have = {a: sum(n.rsplit("_", 1)[0] == a for n, _ in chosen) for a in areas}
    Path(out).write_text(module(chosen, "Reserve." if final else "To work on the engine."), encoding="utf-8", newline="\n")
    Path(report).write_text(json.dumps(dict(writer=writer.WRITER, judge=writer.JUDGE, written=len(written), good=len(good), areas=have,
                                            chosen=[n for n, _ in chosen], discarded={k: v for k, v in told.items() if v},
                                            usd=round(sum(writer.spent), 4)), ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(dict(written=len(written), good=len(good), areas=have, short={a: AREAS[a][0] - have[a] for a in areas if final and have[a] < AREAS[a][0]},
                          usd=round(sum(writer.spent), 4))))


if __name__ == "__main__":
    main(*sys.argv[1:])

"""To work on the engine. Written by zai/glm-5.4; rrhh_06, proyectos_04, proyectos_05 and proyectos_08 corrected by hand. See docs/protocol-inv02d.md."""

from datetime import timedelta

from odoo import fields

from flow_erp import World
from flow_families import CITIES, spanish
from flow_reserved import each


def inventario_01(w):
    v = w.partner()
    rows = [w.transfer("in", [(w.product(), w.r.randint(1, 20))], partner=v) for _ in w.some()]
    w.transfer("in", [(w.product(), w.r.randint(1, 20))], partner=w.partner())
    return (f"Confirma todas las recepciones en borrador del proveedor «{v.name}»",
            lambda: [p.action_confirm() for p in rows])


def inventario_02(w):
    p = w.product(is_storable=True)
    low, high = w.r.randint(5, 20), w.r.randint(30, 80)
    r = w.rule(p, low, w.r.randint(90, 120))
    other = w.rule(w.product(is_storable=True), low, high)
    return (f"Pon el máximo de la regla de reabastecimiento de «{p.name}» en {high}, "
            f"sin cambiar su mínimo", lambda: r.write({"product_max_qty": high}))


def inventario_03(w):
    ref = w.name("Referencia")
    p = w.transfer("out", [(w.product(), w.r.randint(1, 10))])
    w.transfer("out", [(w.product(), w.r.randint(1, 10))])
    return (f"Pon «{ref}» como documento de origen en la entrega #{p.id}",
            lambda: p.write({"origin": ref}))


def inventario_05(w):
    p = w.stocked(w.r.randint(50, 100))
    shelf = w.place()
    qty = w.r.randint(10, 30)
    return (f"Crea un traslado interno en borrador de {qty} unidades de «{p.name}» "
            f"desde la ubicación «{w.house().lot_stock_id.name}» hasta la ubicación «{shelf.name}»",
            lambda: w.transfer("internal", [(p, qty)], location_dest_id=shelf.id))


def inventario_07(w):
    v = w.partner()
    a = w.transfer("in", [(w.product(), w.r.randint(1, 10))], partner=v)
    b = w.transfer("in", [(w.product(), w.r.randint(1, 10))], partner=v)
    w.transfer("in", [(w.product(), 5)], partner=w.partner())
    total = sum(m.product_uom_qty for p in (a, b) for m in p.move_ids)
    return (f"Crea una recepción en borrador para «{v.name}» con un único movimiento de «{a.move_ids[0].product_id.name}» "
            f"de {total} unidades; luego confirma las recepciones #{a.id} y #{b.id}",
            lambda: (w.transfer("in", [(a.move_ids[0].product_id, total)], partner=v),
                     a.action_confirm(), b.action_confirm()))


def inventario_08(w):
    v = w.partner()
    a = w.transfer("out", [(w.product(), w.r.randint(2, 9))], partner=v)
    b = w.transfer("out", [(w.product(), w.r.randint(2, 9))], partner=v)
    w.transfer("out", [(w.product(), 3)], partner=w.partner())
    lines = [(m.product_id, m.product_uom_qty) for p in (a, b) for m in p.move_ids]
    return (f"Crea una entrega nueva para «{v.name}» que reúna los productos y cantidades de las entregas "
            f"#{a.id} y #{b.id}, y cancela esas dos entregas",
            lambda: (w.transfer("out", lines, partner=v), a.action_cancel(), b.action_cancel()))


def rrhh_01(w):
    a, b = w.department(), w.department()
    rows = [w.employee(department_id=a.id) for _ in w.some()]
    other = w.employee(department_id=w.department().id)
    return (f"Pasa al departamento «{b.name}» todos los empleados del departamento «{a.name}»",
            lambda: [e.write({"department_id": b.id}) for e in rows])


def rrhh_03(w):
    dep = w.department()
    days = [w.r.randint(100, 3000) for _ in range(w.r.randint(3, 6))]
    rows = [w.employee(department_id=dep.id, birthday=w.day(-d * 4)) for d in days]
    best = sorted(rows, key=lambda e: e.birthday)[0]
    return (f"Pon como responsable de todos los empleados del departamento «{dep.name}» al de mayor edad de ese departamento",
            lambda: [e.write({"parent_id": best.id}) for e in rows if e.id != best.id])


def rrhh_04(w):
    a, b = w.department(), w.department()
    boss = w.employee(department_id=a.id)
    rows = [w.employee(department_id=a.id, parent_id=boss.id) for _ in w.some()]
    lone = w.employee(department_id=a.id)
    other = w.employee(department_id=b.id, parent_id=boss.id)
    return (f"Pasa al departamento «{b.name}» los empleados que dependen de «{boss.name}»",
            lambda: [e.write({"department_id": b.id}) for e in rows])


def rrhh_05(w):
    dep, role = w.department(), w.env["hr.job"].create({"name": w.name("Puesto")})
    rows = [w.employee(department_id=dep.id) for _ in w.some()]
    limit = w.r.randint(2, 4)
    picked = sorted(rows, key=lambda e: e.id)[:limit]
    return (f"Pon el puesto «{role.name}» a los {limit} primeros empleados (por identificador) del departamento «{dep.name}»",
            lambda: [e.write({"job_id": role.id}) for e in picked])


def rrhh_06(w):
    a, b = w.department(), w.department()
    boss = w.employee(department_id=a.id, job_id=w.env["hr.job"].create({"name": w.name("Puesto")}).id)
    role = w.env["hr.job"].create({"name": w.name("Puesto")})
    rows = [w.employee(department_id=a.id, parent_id=boss.id, job_id=w.env["hr.job"].create({"name": w.name("Puesto")}).id) for _ in w.some()]
    free = [w.employee(department_id=a.id) for _ in w.some()]
    return (f"Traslada a «{b.name}» los empleados de «{a.name}» que dependan de «{boss.name}» o que no tengan puesto, "
            f"y ponles a todos ellos el puesto «{role.name}»",
            lambda: [e.write({"department_id": b.id, "job_id": role.id})
                     for e in rows + free if e.parent_id.id == boss.id or not e.job_id])


def rrhh_08(w):
    dep = w.department()
    roles = [w.env["hr.job"].create({"name": w.name("Puesto")}) for _ in range(2)]
    rows = [w.employee(department_id=dep.id, job_id=roles[i % 2].id) for i in range(w.r.randint(4, 7))]
    other = w.employee(department_id=w.department().id, job_id=roles[0].id)
    return (f"Pon el puesto «{roles[1].name}» a todos los empleados del departamento «{dep.name}» que tengan el puesto «{roles[0].name}»",
            lambda: [e.write({"job_id": roles[1].id}) for e in rows if e.job_id.id == roles[0].id])


def proyectos_02(w):
    proj = w.project()
    a, b = w.column(proj), w.column(proj)
    rows = [w.task(proj, stage_id=a.id) for _ in range(w.r.randint(2, 5))]
    w.task(proj, stage_id=w.column(proj).id)
    return (f"Pasa todas las tareas de la etapa «{a.name}» del proyecto «{proj.name}» a la etapa «{b.name}»",
            lambda: [t.write({"stage_id": b.id}) for t in rows])


def proyectos_03(w):
    proj = w.project()
    day = w.day(w.r.randint(5, 40))
    rows = [w.task(proj, date_deadline=False) for _ in range(w.r.randint(2, 5))]
    other = w.task(w.project(), date_deadline=False)
    return (f"Pon como fecha límite el {spanish(day)} en las tareas del proyecto «{proj.name}» que no tengan fecha límite",
            lambda: [t.write({"date_deadline": day}) for t in rows])


def proyectos_04(w):
    emp = w.employee()
    proj = w.project()
    rows = [w.task(proj, allocated_hours=h) for h in w.r.sample(range(2, 40), 3)]
    logs = [w.hours(t, emp, w.r.uniform(1, 5)) for t in rows]
    name = w.name("Tarea")
    return (f"Registra {w.r.randint(1, 4)} horas de trabajo del empleado «{emp.name}» en cada tarea del proyecto «{proj.name}» cuyo nombre contenga «Tarea»") if False else (
        f"Suma a las horas estimadas de cada tarea del proyecto «{proj.name}» las horas registradas por el empleado «{emp.name}» en esa tarea, y redondea la suma a 2 decimales",
        lambda: [t.write({"allocated_hours": round(t.allocated_hours + sum(l.unit_amount for l in logs if l.task_id == t), 2)}) for t in rows])


def proyectos_05(w):
    proj = w.project()
    rows = [w.task(proj, allocated_hours=w.r.uniform(1, 100)) for _ in range(w.r.randint(4, 7))]
    best = max(rows, key=lambda t: t.allocated_hours)
    return (f"Archiva todas las tareas del proyecto «{proj.name}» salvo la que tenga más horas estimadas",
            lambda: [t.write({"active": False}) for t in rows if t != best])


def proyectos_08(w):
    proj = w.project()
    emp = w.employee()
    done, open_ = w.column(proj), w.column(proj)
    rows = [w.task(proj, stage_id=open_.id) for _ in range(w.r.randint(2, 4))]
    logs = [w.hours(t, emp, h) for t, h in zip(rows, [w.r.uniform(2, 8) for _ in rows])]
    total = round(sum(l.unit_amount for l in logs), 2)
    report, title = w.task(proj, stage_id=done.id), w.name("Trabajo")
    return (f"En el proyecto «{proj.name}», pon {total} horas estimadas a la tarea #{report.id} y registra un parte de horas "
            f"del empleado «{emp.name}» en esa tarea con esas mismas horas y la descripción «{title}»",
            lambda: (report.write({"allocated_hours": total}),
                     w.env["account.analytic.line"].create({"name": title, "project_id": proj.id,
                                                            "task_id": report.id, "employee_id": emp.id, "unit_amount": total})))


FAMILIES = (
    inventario_01,
    inventario_02,
    inventario_03,
    inventario_05,
    inventario_07,
    inventario_08,
    rrhh_01,
    rrhh_03,
    rrhh_04,
    rrhh_05,
    rrhh_06,
    rrhh_08,
    proyectos_02,
    proyectos_03,
    proyectos_04,
    proyectos_05,
    proyectos_08,
)

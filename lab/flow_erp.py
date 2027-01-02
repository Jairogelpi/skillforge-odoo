"""Data of the areas that INV-02B left out: stock, manufacturing, employees and projects. They need the forge_erp database.

Made from forge with: odoo -d forge_erp -i stock,mrp,hr,hr_holidays,project,hr_timesheet
"""

from flow_reserved import World as Base


class World(Base):
    def house(self):
        return self.env["stock.warehouse"].search([], limit=1)

    def stocked(self, quantity, place=None, **values):
        """A storable product with these units on hand."""
        product = self.product(is_storable=True, **values)
        self.env["stock.quant"].create({"product_id": product.id, "inventory_quantity": quantity,
                                        "location_id": (place or self.house().lot_stock_id).id}).action_apply_inventory()
        return product

    def place(self):
        """A shelf inside the main stock."""
        return self.env["stock.location"].create({"name": self.name("Estante"), "location_id": self.house().lot_stock_id.id, "usage": "internal"})

    def transfer(self, kind, lines, partner=None, confirm=False, **values):
        """kind: "in" (receipt), "out" (delivery) or "internal". lines: (product, quantity). A draft unless confirm."""
        house = self.house()
        kind_id = {"in": house.in_type_id, "out": house.out_type_id, "internal": house.int_type_id}[kind]
        outside = {"in": "stock.stock_location_suppliers", "out": "stock.stock_location_customers"}
        shelf, other = house.lot_stock_id, self.env.ref(outside[kind]) if kind in outside else house.lot_stock_id
        origin, target = (other, shelf) if kind == "in" else (shelf, other)
        picking = self.env["stock.picking"].create({
            "picking_type_id": kind_id.id, "partner_id": partner.id if partner else False, "location_id": origin.id, "location_dest_id": target.id, **values,
            "move_ids": [(0, 0, {"product_id": p.id, "product_uom_qty": q, "location_id": values.get("location_id", origin.id),
                                 "location_dest_id": values.get("location_dest_id", target.id)}) for p, q in lines]})
        if confirm:
            picking.action_confirm()
        return picking

    def rule(self, product, low, high, **values):
        """A reordering rule with its minimum and maximum."""
        return self.env["stock.warehouse.orderpoint"].create({"product_id": product.id, "product_min_qty": low, "product_max_qty": high, **values})

    def bom(self, product, parts, **values):
        """A bill of materials. parts: (product, quantity)."""
        return self.env["mrp.bom"].create({"product_tmpl_id": product.product_tmpl_id.id, "product_qty": 1, **values,
                                           "bom_line_ids": [(0, 0, {"product_id": p.id, "product_qty": q}) for p, q in parts]})

    def make(self, product, quantity, bom=None, **values):
        """A draft manufacturing order."""
        return self.env["mrp.production"].create({"product_id": product.id, "product_qty": quantity, "bom_id": bom.id if bom else False, **values})

    def department(self, **values):
        return self.env["hr.department"].create({"name": self.name("Departamento"), **values})

    def employee(self, **values):
        return self.env["hr.employee"].create({"name": self.name("Empleado"), **values})

    def project(self, **values):
        return self.env["project.project"].create({"name": self.name("Proyecto"), **values})

    def column(self, project, **values):
        """A stage of the tasks of a project."""
        return self.env["project.task.type"].create({"name": self.name("Etapa"), "project_ids": [(4, project.id)], **values})

    def task(self, project, **values):
        return self.env["project.task"].create({"name": self.name("Tarea"), "project_id": project.id, **values})

    def hours(self, task, employee, hours, **values):
        """A timesheet line."""
        return self.env["account.analytic.line"].create({"name": self.name("Trabajo"), "project_id": task.project_id.id, "task_id": task.id,
                                                         "employee_id": employee.id, "unit_amount": hours, **values})

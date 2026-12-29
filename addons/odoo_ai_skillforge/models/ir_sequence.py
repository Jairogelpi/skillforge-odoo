# Copyright 2026 jairogelpi

from odoo import models

from ..tools.acting import acting_of


def look_at_number(record, sequence):
    """The number that a trial would get, or nothing when the number has to be used up.

    PostgreSQL does not give back a number when a trial is undone. Without this, looking at an
    order before it is made would skip a number, and the order would not have the one shown.
    """
    acting = acting_of(record.env)
    if not acting or not acting.trial or sequence.implementation != "standard":
        return None
    key = (record._name, record.id)
    used = acting.numbers.get(key, 0)
    acting.numbers[key] = used + 1
    record.invalidate_recordset(["number_next_actual"])
    return record.number_next_actual + used * sequence.number_increment


class IrSequence(models.Model):
    _inherit = "ir.sequence"

    def _next_do(self):
        number = look_at_number(self, self)
        return super()._next_do() if number is None else self.get_next_char(number)


class IrSequenceDateRange(models.Model):
    _inherit = "ir.sequence.date_range"

    def _next(self):
        number = look_at_number(self, self.sequence_id)
        return super()._next() if number is None else self.sequence_id.get_next_char(number)

# Copyright 2026 jairogelpi

from odoo import api, models

from ..tools.acting import acting_of, keep_to_compute


def watch_of(records):
    """What has to be looked at in these records, or nothing: then Odoo works as always."""
    env = records.env
    if not env.registry.ready or "skillforge.guard" not in env.registry:
        return None
    acting = acting_of(env)
    if acting and acting.quiet:
        return None
    rules = env["skillforge.rule"]._watched().get(records._name)
    if not acting and not rules and records._name not in env["skillforge.operation"]._touched():
        return None
    return env["skillforge.guard"]._watch(records, acting, rules or ())


class Base(models.AbstractModel):
    """The rules look at the records themselves, whoever writes them and wherever it comes from."""

    _inherit = "base"

    @api.model_create_multi
    def create(self, vals_list):
        watch = watch_of(self)
        records = super().create(vals_list)
        if watch:
            watch.created(records, vals_list)
        return records

    def write(self, vals):
        watch = watch_of(self) if self else None
        if not watch:
            return super().write(vals)
        written = [self._fields[name] for name in vals if name in self._fields]
        with keep_to_compute(self.env, written):
            watch.before(self, vals)
        result = super().write(vals)
        with keep_to_compute(self.env, written):
            watch.changed(self, vals)
        return result

    def unlink(self):
        watch = watch_of(self) if self else None
        if watch:
            watch.deleted(self)
        return super().unlink()

    def _compute_field_value(self, field):
        # The total of an order changes because of its lines: nobody writes on the order.
        watch = watch_of(self) if field.store else None
        if not watch or not watch.rules:
            return super()._compute_field_value(field)
        records = self.filtered("id")
        names = [f.name for f in self.pool.field_computed[field] if f.store]
        if not records or not watch.cares_about(names):
            return super()._compute_field_value(field)
        computed = [self._fields[name] for name in names]
        with keep_to_compute(self.env, computed):
            watch.before(records, names, written=False)
        result = super()._compute_field_value(field)
        with keep_to_compute(self.env, computed):
            watch.changed(records, names, written=False)
        return result

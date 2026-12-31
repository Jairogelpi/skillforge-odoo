"""Opt-in server workflow. The reviewer is a trusted host callback, never a tool argument."""

from .trace_plan import Learner, program


class Rejected(Exception):
    """The transaction must roll back, including earlier steps."""


class ProcedureSession:
    """One bounded history for a user in a single active company. Never expose via RPC."""

    def __init__(self, env, *, variant_measures=False):
        self.variant_measures = variant_measures
        self.scope = self._scope(env)
        self.history = {}
        self.seeds = {}

    @staticmethod
    def _scope(env):
        return (env.cr.dbname, env.uid, env.company.id, tuple(env.companies.ids), env.su)

    def _identity(self, env, model, text):
        parsed = program.parse(text)
        if self._scope(env) != self.scope or env.su or not parsed or type(parsed[1]) is not int:
            raise Rejected("scope")
        record = env["skillforge.tools"]._model(model, "write").browse(parsed[1])
        record.check_access("read")
        record.check_access("write")
        return (model, parsed[0]), record

    @staticmethod
    def _schema(record, names):
        meta = record.fields_get(names, attributes=["type", "readonly", "required", "size", "digits"])
        for name in names:
            if name not in meta or name in {"state", "id", "company_id"}:
                raise Rejected("field")
            field = record._fields[name]
            if (
                not field.store
                or field.type not in ("integer", "float", "monetary", "char", "text")
                or not record.has_field_access(field, "write")
            ):
                raise Rejected("field")
        return meta

    @staticmethod
    def _shape(plan):
        # Exclude labels, record identifiers, names, sample values and numeric ranges.
        return tuple(expr for _, step in plan.steps for _, expr in step)

    def export_shape(self, env, model, text):
        if not self.predict(env, model, text):
            raise Rejected("unvalidated")
        key, _ = self._identity(env, model, text)
        return self._shape(self.history[key][2].plan)

    def seed(self, env, model, text, shape):
        """Pre-register a reviewed hypothesis before seeing any local evidence."""
        key, _ = self._identity(env, model, text)
        if key in self.history or key in self.seeds or len(self.seeds) >= 128:
            raise Rejected("already started")
        if not isinstance(shape, (tuple, list)) or not 2 <= len(shape) <= 5:
            raise Rejected("shape")
        arity = {"copy": 1, "sum": 2, "difference": 2, "product": 2}
        for expr in shape:
            if (
                not isinstance(expr, (tuple, list))
                or not expr
                or type(expr[0]) is not str
                or expr[0] not in arity
                or len(expr) != arity[expr[0]] + 1
                or any(type(i) is not int or not 0 <= i < 6 for i in expr[1:])
            ):
                raise Rejected("expression")
        self.seeds[key] = tuple(tuple(expr) for expr in shape)

    def forget(self, env, model, text):
        key, _ = self._identity(env, model, text)
        self.history.pop(key, None)
        self.seeds.pop(key, None)

    def combine(self, env, model, clauses, review):
        """Compose validated clauses on a single record, with one rollback boundary."""
        if len(clauses) != 2:
            raise Rejected("length")
        actions = []
        for clause in clauses:
            plan = self.predict(env, model, clause)
            if not plan:
                raise Rejected("unknown clause")
            actions.extend(plan)
        return self.apply(env, model, clauses[0], actions, review, learn=False)

    def predict(self, env, model, text):
        key, record = self._identity(env, model, text)
        if key in self.history:
            names, schema, learner = self.history[key]
            try:
                current = self._schema(record, names)
            except Rejected:
                del self.history[key]
                raise
            if schema != current:
                del self.history[key]
                return
            return learner.predict(text)

    def apply(self, env, model, text, actions, review, *, learn=True):
        """Apply an explicitly reviewed sequence, or roll back the entire set."""
        key, record = self._identity(env, model, text)
        if not isinstance(actions, list) or not 2 <= len(actions) <= 5:
            raise Rejected("length")
        previous = self.history.get(key)
        if learn and not previous and len(self.history) >= 128:
            raise Rejected("history limit")
        expected = {}
        for step in actions:
            if (
                set(step) != {"model", "ids", "values"}
                or step["model"] != model
                or step["ids"] != record.ids
                or not isinstance(step["values"], dict)
                or len(step["values"]) != 1
            ):
                raise Rejected("target")
            expected.update(step["values"])
        if len(expected) != len(actions):
            raise Rejected("duplicate")
        names = tuple(expected)
        schema = self._schema(record, names)
        if env["skillforge.operation"]._mode() != "manual":
            raise Rejected("review required")
        evidence = []
        with env.cr.savepoint():
            record.lock_for_update()
            for step in actions:
                _result, op = env["skillforge.tools"]._call(
                    "update", step, source="SkillForge procedure", from_data={"request": text}
                )
                if not op or op.sudo().state != "waiting":
                    raise Rejected("no pending operation")
                if review(op) is not True:
                    raise Rejected("not approved")
                op.action_accept()
                audit = op.sudo()
                if audit.state != "done" or not audit.decided_by or not audit._can_undo():
                    raise Rejected("not completed")
                if not audit.row_ids:
                    raise Rejected("no evidence")
                for row in audit.row_ids:
                    # Only a single variant, explicitly scoped and independently writable.
                    if (
                        self.variant_measures
                        and model == "product.template"
                        and row.res_model == "product.product"
                        and row.kind == "changed"
                        and set(step["values"]) <= {"volume", "weight"}
                        and row.after == step["values"]
                        and record.product_variant_ids.ids == [row.res_id]
                    ):
                        record.product_variant_ids.check_access("write")
                        continue
                    if row.kind != "changed" or row.res_model != model or row.res_id != record.id:
                        raise Rejected("additional record")
                evidence.append(audit.arguments)
            record.invalidate_recordset(list(names))
            if any(record[k] != v for k, v in expected.items()) or evidence != actions:
                raise Rejected("postcondition")
        if learn:
            if not previous or previous[:2] != (names, schema):
                self.history[key] = names, schema, Learner()
            learner = self.history[key][2]
            learner.observe(text, evidence)
            if learner.plan and key in self.seeds:
                shape = self.seeds.pop(key)
                if self._shape(learner.plan) == shape:
                    # Three distinct local approvals reproduced a pre-registered mapping.
                    # They are not independent holdout trials. Manual review remains mandatory.
                    learner.transferred = True
        return evidence

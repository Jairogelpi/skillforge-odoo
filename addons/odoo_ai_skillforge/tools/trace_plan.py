"""Pure compiler for approved, ordered field updates. No ORM, generated code or external calls."""

from dataclasses import dataclass, replace
from itertools import combinations, permutations

if __package__:
    from . import program
else:
    import program


def features(inputs):
    for i, x in enumerate(inputs):
        yield ("copy", i), x
    numbers = [i for i, x in enumerate(inputs) if type(x) is int]
    for i, j in combinations(numbers, 2):
        yield ("sum", i, j), inputs[i] + inputs[j]
        yield ("product", i, j), inputs[i] * inputs[j]
    for i, j in permutations(numbers, 2):
        yield ("difference", i, j), inputs[i] - inputs[j]


@dataclass(frozen=True)
class Plan:
    pattern: str
    steps: tuple
    bounds: tuple

    def predict(self, text, parse=program.parse):
        parsed = parse(text)
        if not parsed or parsed[0] != self.pattern or type(parsed[1]) is not int:
            return
        _, target, inputs = parsed
        if any(bound and not bound[0] <= value <= bound[1] for value, bound in zip(inputs, self.bounds)):
            return
        values = dict(features(inputs))
        return [
            {"model": model, "ids": [target], "values": {name: values[expr] for name, expr in step}}
            for model, step in self.steps
        ]


def fit(traces, parse=program.parse):
    """Infer a unique expression per output. All steps target the same record."""
    if len(traces) < 3:
        return
    candidates, targets, samples = {}, set(), []
    for index, (text, actions) in enumerate(traces):
        parsed = parse(text)
        if not parsed or not 1 <= len(actions) <= 5:
            return
        pattern, target, inputs = parsed
        if type(target) is not int or target in targets or not inputs:
            return
        targets.add(target)
        samples.append(inputs)
        layout = tuple((a["model"], tuple(sorted(a["values"]))) for a in actions)
        if not index:
            signature = pattern, layout
        if signature != (pattern, layout) or any(m != layout[0][0] for m, _ in layout):
            return
        seen = set()
        available = list(features(inputs))
        for n, action in enumerate(actions):
            if (
                set(action) != {"model", "ids", "values"}
                or action["ids"] != [target]
                or not 1 <= len(action["values"]) <= 5
            ):
                return
            for name, value in action["values"].items():
                if name in seen or name in {"state", "company_id", "id"}:
                    return
                seen.add(name)
                options = {
                    expr for expr, result in available if type(result) is type(value) and result == value
                }
                candidates.setdefault((n, name), options).intersection_update(options)
    if any(len(options) != 1 for options in candidates.values()):
        return
    if {i for options in candidates.values() for i in next(iter(options))[1:]} != set(
        range(len(inputs))
    ):
        return
    bounds = []
    for column in zip(*samples):
        if len(set(column)) < 3:
            return
        bounds.append((min(column), max(column)) if type(column[0]) is int else None)
    steps = tuple(
        (model, tuple((name, next(iter(candidates[n, name]))) for name in names))
        for n, (model, names) in enumerate(layout)
    )
    return Plan(pattern, steps, tuple(bounds))


class Learner:
    """One instance per user, company, schema revision and request family."""

    def __init__(self, *, expand=True):
        self.expand = expand
        self.examples = []
        self.plan = None
        self.practice = set()
        self.resets = 0
        self.transferred = False

    def predict(self, text):
        if self.plan and (self.transferred or len(self.practice) >= 3):
            return self.plan.predict(text)

    def observe(self, text, approved):
        parsed = program.parse(text)
        if not parsed or type(parsed[1]) is not int:
            return
        if self.plan:
            if parsed[0] != self.plan.pattern:
                return
            # Expand only in shadow, after receiving an independent label.
            bounds = tuple(
                (min(lohi[0], x), max(lohi[1], x)) if lohi else None
                for lohi, x in zip(self.plan.bounds, parsed[2])
            )
            candidate = replace(self.plan, bounds=bounds) if self.expand else self.plan
            if approved and candidate.predict(text) == approved:
                self.plan = candidate
                if parsed[1] not in self.training and len(self.practice) < 3:
                    self.practice.add(parsed[1])
                return
            self.plan = None
            self.examples.clear()
            self.practice.clear()
            self.resets += 1
            self.transferred = False
        if approved:
            self.examples = [*self.examples[-2:], (text, approved)]
            self.plan = fit(self.examples)
            if self.plan:
                self.training = {program.parse(t)[1] for t, _ in self.examples}

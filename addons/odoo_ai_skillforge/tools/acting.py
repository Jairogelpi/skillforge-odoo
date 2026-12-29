# Copyright 2026 jairogelpi

"""Who is working while an AI works, and what stops it."""

from contextlib import contextmanager
from dataclasses import dataclass, field

from odoo.exceptions import UserError

KEY = "skillforge_acting"


@dataclass(eq=False)
class Acting:
    """An AI is working.

    It hangs from the cursor and not from the context: it reaches everything that happens in the
    way, and nobody can write it from outside.
    """

    source: str = ""
    # In a rehearsal the rules are written down instead of stopping it, to know all of them.
    rehearsal: bool = False
    # Nothing of it stays, so the numbers of the documents are looked at and not used up.
    trial: bool = False
    numbers: dict = field(default_factory=dict)
    # The rules to which somebody has already said yes.
    granted: frozenset = frozenset()
    # SkillForge puts something back: it is not the AI, and nobody has to say yes again.
    quiet: bool = False
    hits: list = field(default_factory=list)
    # What it touches: {(model, id): {"kind", "before", "names"}}
    rows: dict = field(default_factory=dict)


def acting_of(env):
    return env.cr.cache.get(KEY)


@contextmanager
def working(env, acting):
    earlier = env.cr.cache.get(KEY)
    env.cr.cache[KEY] = acting
    try:
        yield acting
    finally:
        env.cr.cache[KEY] = earlier


class RuleStop(UserError):
    """A rule of the company does not let this go on."""

    def __init__(self, message, hit, outcome):
        super().__init__(message)
        self.hit = hit
        self.outcome = outcome
        # What the screen needs to say it well.
        self.context = {"outcome": outcome}


def add_hit(hits, hit):
    """The same rule can be met many times in one operation: it is told once."""
    for known in hits:
        if known["rule"] == hit["rule"]:
            known["ids"] = sorted({*known["ids"], *hit["ids"]})
            facts = known["facts"] + [f for f in hit["facts"] if f not in known["facts"]]
            known["facts"] = facts[:10]
            return
    hits.append(hit)


@contextmanager
def keep_to_compute(env, changed_fields):
    """Looking at a record before a change must not use up what has to be computed after it."""
    pending = {
        dependent: records
        for changed in changed_fields
        for dependent in env.registry.get_dependent_fields(changed)
        if (records := env.records_to_compute(dependent))
    }
    yield
    for dependent, records in pending.items():
        env.add_to_compute(dependent, records)


@contextmanager
def in_the_name_of(env):
    """What Odoo works out by itself (totals, notes) is signed by who asked, not by who says yes."""
    transaction = env.transaction
    before, transaction.default_env = transaction.default_env, env
    try:
        yield
    finally:
        transaction.default_env = before

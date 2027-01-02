# Copyright 2026 jairogelpi
"""Compile literal slots, never Python source supplied by a user or an AI."""

import atexit
import os
import re
from contextlib import ExitStack
from importlib.metadata import version
from threading import Lock

TOKEN = re.compile(
    r'(?<![\w#])#([1-9][0-9]{0,8})(?!\w)'
    r'|"([^"\r\n]{1,120})"'
    r'|(?<![\w#.+-])(0|[1-9][0-9]{0,8})(?!\w|[.,][0-9])'
)
LIMITS = {"max_feed_duration_secs": 0.1, "max_memory": 1_000_000, "max_suspensions": 0}
_LOCK = Lock()
_worker = None
_pid = None
_stack = None


def close_pool():
    global _worker, _stack
    with _LOCK:
        if _stack and _pid == os.getpid():
            _stack.close()
        _stack = _worker = None


atexit.register(close_pool)


def _pool():
    """One bounded pool per Odoo process, one fresh session per request."""
    global _worker, _pid, _stack
    with _LOCK:
        if _worker is None or _pid != os.getpid():
            from pydantic_monty import Monty

            if version("pydantic-monty") != "1.7.0":
                raise RuntimeError("Unsupported Monty version")
            stack = ExitStack()
            pool = Monty(max_processes=2, checkout_timeout=1, request_timeout=2)
            _worker = stack.enter_context(pool)
            _pid = os.getpid()
            _stack = stack
        return _worker


def calculate(code):
    """A program of an AI, with nothing of Odoo, no files and no network. What it printed and its last value."""
    from pydantic_monty import Monty

    printed = []
    # Apart from the learned programs: a long one cannot leave them without a worker.
    with Monty(max_processes=1, checkout_timeout=2, request_timeout=8) as pool, pool.checkout(
        limits={"max_feed_duration_secs": 5, "max_memory": 50_000_000, "max_suspensions": 0}
    ) as session:
        value = session.feed_run(code, print_callback=lambda _, text: printed.append(text))
    return "".join([*printed, "" if value is None else str(value)])


def parse(text):
    """Keep punctuation and literal values. Normalize only the surrounding prose."""
    if len(text) > 400 or any(c in text for c in "{}\n\r"):
        return
    text = text.replace("«", '"').replace("»", '"').replace("“", '"').replace("”", '"')
    chunks, inputs = [], []
    offset = 0
    target = None
    for m in TOKEN.finditer(text):
        chunks.append(text[offset:m.start()].lower())
        offset = m.end()
        if m[1]:
            if target:
                return
            target = int(m[1])
            chunks.append("#{id}")
        else:
            inputs.append(m[2] if m[2] else int(m[3]))
            chunks.append("{%s%s}" % ("text" if m[2] else "n", len(inputs)))
    chunks.append(text[offset:].lower())
    pattern = " ".join("".join(chunks).split())
    if '"' in pattern or pattern.count("#") != bool(target) or len(inputs) > 6:
        return
    if not target:
        # The first quoted text is the exact record name. Never use fuzzy search.
        if not inputs or not isinstance(inputs[0], str):
            return
        target = inputs[0]
    return pattern, target, inputs


def infer(text, args):
    parsed = parse(text)
    if not parsed or len(args["ids"]) != 1 or not 1 <= len(args["values"]) <= 5:
        return
    pattern, target, inputs = parsed
    named = isinstance(target, str)
    if not named and args["ids"] != [target]:
        return
    slots = {}
    for field, value in sorted(args["values"].items()):
        if type(value) not in (int, float, str) or not str(value).strip():
            return
        found = [i for i, v in enumerate(inputs) if v == value and (i or not named)]
        if len(found) != 1:
            return
        slots[field] = found[0]
    if len(set(slots.values())) != len(slots) or len(inputs) != len(slots) + named:
        return
    return pattern, args["model"], slots


def compile_slots(slots, samples):
    """Keep invariant inputs fixed. Require three distinct examples for every free slot."""
    fixed = {}
    for field, index in slots.items():
        seen = {sample[index] for sample in samples}
        if len(seen) == 1:
            fixed[field] = seen.pop()
        elif len(seen) < 3:
            return
    return {"slots": slots, "fixed": fixed, "version": 2}


def matches(rows, args):
    return (
        len(rows) == 1 and rows[0]["kind"] == "changed"
        and rows[0]["model"] == args["model"] and rows[0]["id"] == args["ids"][0]
        and rows[0]["after"] == args["values"]
    )


def run(pattern, model, recipe, text, resolve):
    parsed = parse(text)
    if not parsed or pattern != parsed[0] or recipe.get("version") != 2:
        return
    _, target, inputs = parsed
    slots = recipe["slots"]
    if any(inputs[slots[k]] != v for k, v in recipe["fixed"].items()):
        return
    target_id = resolve(target) if isinstance(target, str) else target
    if not target_id:
        return
    # Field names and slot indices originate in matching approved traces.
    code = """values = {field: data[index] for field, index in slots.items()}
{'model': model, 'ids': [record], 'values': values}"""
    bound = dict(data=inputs, slots=slots, model=model, record=target_id)
    from pydantic_monty import MontyCrashedError

    # Only the pure computation can be retried. Never repeat an Odoo write.
    for attempt in range(2):
        try:
            with _pool().checkout(limits=LIMITS) as session:
                args = session.feed_run(code, inputs=bound)
            break
        except MontyCrashedError:
            if attempt:
                raise
    if args["ids"] != [target_id] or infer(text, args) != (pattern, model, slots):
        raise ValueError("Unexpected update")
    return args

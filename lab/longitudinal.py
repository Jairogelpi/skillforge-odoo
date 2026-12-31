"""Prequential evaluation with a synthetic oracle and one unannounced rule change."""
import argparse
import json
from random import Random

from trace_plan import Learner


def example(i, a, b, changed=False):
    text = f'Prepare #{i} with {a} boxes of {b} units marked "Lot {i}"'
    total = a + b if changed else a * b
    return text, [
        {"model": "x.batch", "ids": [i], "values": {"x_label": f"Lot {i}"}},
        {"model": "x.batch", "ids": [i], "values": {"x_total": total}},
    ]


def run(seed, size=10000, *, expand=True):
    rng = Random(seed)
    learner = Learner(expand=expand)
    windows = []
    for i in range(size):
        if i % 1000 == 0:
            windows.append(dict(correct=0, wrong=0, abstained=0, unknown=0))
        window = windows[-1]
        a, b = rng.randint(2, 98), rng.randint(2, 98)
        text, expected = example(i + 1, a, b, i >= size // 2)
        if i % 20 == 19:
            window["unknown"] += 1
            text += " and notify the carrier"
            expected = None
        prediction = learner.predict(text)
        if prediction is None:
            window["abstained"] += 1
        elif prediction != expected:
            window["wrong"] += 1
        else:
            window["correct"] += 1
        if expected is not None:
            learner.observe(text, expected)
    return dict(seed=seed, resets=learner.resets, windows=windows,
                totals={key: sum(w[key] for w in windows) for key in windows[0]})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fixed-bounds", action="store_true", help="Reproduce the initial failed experiment")
    cli.add_argument("--seeds", nargs="+", type=int, default=[17, 42, 91])
    args = cli.parse_args()
    print(json.dumps([run(seed, expand=not args.fixed_bounds) for seed in args.seeds], indent=2))

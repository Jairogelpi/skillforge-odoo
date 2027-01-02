"""INV-11. The comparisons of INV-03 again, now all together: with many, some look good only by chance. Without AI.

python lab/multiple.py            Each technique alone (B against A) and taken away from the set (C against D), in right answers and in cost.

Paired by job, with the sign of each difference changed at random, and corrected with Holm over all of them.
"""

import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean

DATA = Path(__file__).parents[1] / "docs" / "day-inv03.jsonl"
TIMES = 20000


def chance(differences, rng):
    """How often the signs at random give a mean difference as big as the one seen. Exact ties count."""
    values = [d for d in differences if d]
    if not values:
        return 1.0
    seen, hits = abs(sum(values)) - 1e-12, 0
    for _ in range(TIMES):
        bits = rng.getrandbits(len(values))
        hits += abs(sum(v if bits >> i & 1 else -v for i, v in enumerate(values))) >= seen
    return (hits + 1) / (TIMES + 1)


def holm(found):
    """Each p with the correction, in the order of the smallest."""
    worst, out = 0, {}
    for i, (name, p) in enumerate(sorted(found.items(), key=lambda x: x[1])):
        worst = max(worst, min(1, p * (len(found) - i)))
        out[name] = worst
    return out


def main():
    data = defaultdict(lambda: defaultdict(list))
    for line in DATA.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        data[r["variant"]][r["name"]].append(r)
    rng, found, size = random.Random(11), {}, {}
    for variant in data:
        if variant[:2] not in ("B:", "C:") or "@" in variant or "+" in variant:
            continue
        base = data["A" if variant[0] == "B" else "D"]
        names = [n for n in base if n in data[variant]]
        for field in ("right", "usd"):
            pairs = [(mean(r[field] for r in base[n]), mean(r[field] for r in data[variant][n])) for n in names]
            found[variant, field] = chance([b - a for a, b in pairs], rng)
            size[variant, field] = mean(b for _, b in pairs) / mean(a for a, _ in pairs) - 1
    fixed = holm(found)
    print(len(found), "comparisons")
    for key, p in sorted(fixed.items(), key=lambda x: x[1]):
        if found[key] < .05:
            print(json.dumps({"variant": key[0], "what": key[1], "change": round(size[key], 3), "p": round(found[key], 5), "corrected": round(p, 4), "holds": p < .05}))


if __name__ == "__main__":
    assert holm({"a": .01, "b": .04, "c": .03}) == {"a": .03, "c": .06, "b": .06}
    main()

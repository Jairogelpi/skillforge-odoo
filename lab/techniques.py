"""INV-03: what each way of learning instructions writes from the same mistakes. Needs AI_GATEWAY_API_KEY.

python lab/techniques.py learn OUT.json      Also prints what each one costs. Then day_bench.py measures them with other requests.
python lab/techniques.py judge OUT.json DAY.jsonl     EvalOpt: an evaluator as written and after looking at its mistakes.

They are small versions of the published ideas, made here. A bad result says nothing of the original ones.
"""

import json
import random
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import day_bench
import flow_bench
import flow_writer

MODEL = day_bench.MAIN
TEACHER = "anthropic/claude-sonnet-5.6"
LIMIT = "At most 150 words in short lines. Say what to do in Odoo, with fields and numbers. Nothing about one customer, product or document. Only what the evidence says."
spent = {}


def ask(who, system, user, model=MODEL):
    before = len(flow_writer.spent)
    text = flow_writer.ask(model, system, user, providers=("token-pass",) if model == MODEL else None)
    spent[who] = spent.get(who, 0) + sum(flow_writer.spent[before:])
    return text.strip()


def clean(text):
    return re.sub(r"^```\w*\n|\n```$", "", text.strip())


def evidence(rows):
    return "\n\n".join(f"REQUEST: {r['text']}\nWHAT IT DID: {json.dumps(r['got'], ensure_ascii=False)[:500]}\nRIGHT RESULT: {json.dumps(r['wanted'], ensure_ascii=False)[:500]}\nTHE PERSON SAID: {r.get('rule') or 'That is not what I asked'}" for r in rows)


def play(texts, seed, who, model=None):
    """The base agent with each text, on requests that are only for learning."""
    places = [f"forge_g{i}" for i in range(6)]

    def one(i):
        name, text = texts[i]
        spec = dict(module="flow_day", model=MODEL, seed=seed, goals="/tmp/day_learn.json", tell=True, db=places[i % 6], any_provider=True,
                    variants=[dict(name=name, on=["text"], texts={"text": text}, small=day_bench.SMALL, **({"model": model} if model else {}))])
        return flow_bench.run(spec)

    with ThreadPoolExecutor(6) as pool:
        out = list(pool.map(one, range(len(texts))))
    spent[who] = spent.get(who, 0) + sum(r["usd"] for rows in out for r in rows)
    return [(sum(r["right"] for r in rows), rows) for rows in out]


def learn(out):
    flows = json.loads((day_bench.DOCS / "goalflows-inv07.json").read_text(encoding="utf-8"))["flows"]
    subprocess.run(["docker", "exec", "-i", "sfc-app", "sh", "-c", "cat > /tmp/day_learn.json"], input=json.dumps(dict(goals=[], flows=flows)), text=True, encoding="utf-8", check=True)
    (_, one), (_, two) = play([("base", ""), ("base", "")], "learn", "collect")[:1] + play([("base", "")], "learn2", "collect")
    wrong = [r for r in one + two if not r["right"] and "text" in r]
    print("mistakes to learn from", len(wrong), "of", len(one + two), flush=True)
    texts = {}

    # TellOnce: the correction as it was said, once for each.
    told = {r["rule"]: re.sub(r"«[^»]*»|#\d+", "…", r["text"]) for r in wrong if r.get("rule")}
    texts["tellonce"] = "What the person has corrected before:\n" + "\n".join(f"- «{text}»: {rule}" for rule, text in told.items())

    # Cortex: everything that happened, consolidated at once.
    texts["cortex"] = clean(ask("cortex", f"You turn the notes of several days into the lasting knowledge of a company for an assistant that works in its Odoo. Join what repeats and forget what was only of that day. {LIMIT}", evidence(wrong)))

    # ACE: a playbook that grows by small additions, one mistake at a time.
    book = []
    for r in wrong:
        reply = clean(ask("ace", "You keep a playbook for an assistant that works in Odoo. Look at one mistake and answer with a JSON list of at most 2 new lines for the playbook, each of less than 35 words. Answer [] if the playbook already says it. Nothing about one customer, product or document.",
                          f"PLAYBOOK:\n{chr(10).join(book) or '(empty)'}\n\n{evidence([r])}"))
        try:
            book += [line for line in json.loads(reply) if isinstance(line, str) and line not in book][:2]
        except ValueError:
            pass
    texts["ace"] = "Playbook:\n" + "\n".join(f"- {line}" for line in book)

    # SkillOpt: limited edits, and only the ones that do better on other requests stay.
    def better(text, rows, who):
        return clean(ask(who, f"You improve the instructions of an assistant that works in Odoo. Change as little as possible so that it does not repeat these mistakes. Answer only with the whole new text. {LIMIT}", f"INSTRUCTIONS NOW:\n{text or '(empty)'}\n\nMISTAKES:\n{evidence(rows)}"))

    rng, now = random.Random(3), ""
    score, failed = play([("skillopt", now)], "check", "skillopt")[0]
    for turn in range(3):
        seen = [r for r in failed if not r["right"] and "text" in r] if turn else wrong
        if not seen:
            break
        new = better(now, rng.sample(seen, min(8, len(seen))), "skillopt")
        got, rows = play([("skillopt", new)], "check", "skillopt")[0]
        print("skillopt", turn, score, "->", got, flush=True)
        if got > score:
            now, score, failed = new, got, rows
    texts["skillopt"] = now

    # GEPA: several at a time. The next ones come from any that nobody beats both in results and in length.
    crowd = [""]
    found = {"": play([("gepa", "")], "check", "gepa")[0]}
    for turn in range(2):
        new = []
        for _ in range(4):
            parent = rng.choice(crowd)
            bad = [r for r in found[parent][1] if not r["right"] and "text" in r] or wrong
            new.append(better(parent, rng.sample(bad, min(4, len(bad))), "gepa"))
        for text, result in zip(new, play([("gepa", t) for t in new], "check", "gepa"), strict=True):
            found[text] = result
        crowd = [t for t in found if not any(found[u][0] >= found[t][0] and len(u) < len(t) or found[u][0] > found[t][0] and len(u) <= len(t) for u in found)]
        print("gepa", turn, sorted((found[t][0], len(t)) for t in crowd), flush=True)
    texts["gepa"] = max(found, key=lambda t: (found[t][0], -len(t)))

    # Dream: at night it reads what was approved, writes what it thinks are the rules and tries them. Nobody has told it anything.
    lines = clean(ask("dream", f"These are approved pieces of work of a company in Odoo. Write one line for each rule of the company that can be seen in them, as «When they ask …, do …». {LIMIT}", "\n".join(one[0]["taught"]))).splitlines()
    lines = [line for line in lines if line.strip()]
    texts["dream"] = "\n".join(lines)
    got = play([("dream", texts["dream"])], "check", "dream")[0][0]
    print("dream", score, got, flush=True)
    if got <= found[""][0]:
        texts["dream"] = ""

    # Distillation: a strong model writes for a small one.
    small = play([("small", "")], "learn", "distill", day_bench.SMALL)[0][1]
    texts["distill"] = clean(ask("distill", f"You are a strong model. Write for a much smaller model that works in Odoo with tools what it needs to do this work as you would. {LIMIT.replace('150', '250')}", evidence([r for r in small if not r["right"] and "text" in r][:14]), TEACHER))
    Path(out).write_text(json.dumps(dict(texts=texts, learning_usd={k: round(v, 5) for k, v in spent.items()}, words={k: len(v.split()) for k, v in texts.items()}), ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(spent), {k: len(v.split()) for k, v in texts.items()})


JUDGE = "A person asked for something in Odoo and an assistant made these changes. Are they exactly what was asked, no more and no less? Answer only yes or no."


def judge(out, day):
    """EvalOpt. Half of the work teaches the evaluator and the other half measures it. Base system and whole system apart."""
    rows = [json.loads(line) for line in Path(day).read_text(encoding="utf-8").splitlines()]
    told = {}

    def says(prompt, r, who):
        reply = ask(who, prompt, f"REQUEST: {r['text']}\nCHANGES: {json.dumps(r['got'], ensure_ascii=False)[:1500]}")
        return reply.lower().startswith("yes") == r["right"]

    for name, kinds in (("base", "AB"), ("whole", "CD")):
        mine = [r for r in rows if r["variant"][0] in kinds and "text" in r and r.get("got")]
        random.Random(4).shuffle(mine)
        wrong, good = [r for r in mine if not r["right"]], [r for r in mine if r["right"]]
        many = min(len(wrong), len(good), 80)
        mine = wrong[:many] + good[:many]
        learn_on, test = mine[::2], mine[1::2]
        with ThreadPoolExecutor(8) as pool:
            fine = list(pool.map(lambda r: says(JUDGE, r, "judge"), learn_on))
            bad = [r for r, ok in zip(learn_on, fine) if not ok][:12]
            better = clean(ask("evalopt", "You improve the instructions of an evaluator. It looks at a request and at the changes made in Odoo and answers yes or no: whether they are exactly what was asked. "
                               "Change the instructions so that it stops making these mistakes without making others. Answer only with the whole new text, which has to end asking for only yes or no. At most 200 words.",
                               f"INSTRUCTIONS NOW:\n{JUDGE}\n\nMISTAKES:\n" + "\n\n".join(f"REQUEST: {r['text']}\nCHANGES: {json.dumps(r['got'], ensure_ascii=False)[:700]}\nTHE RIGHT ANSWER WAS: {'yes' if r['right'] else 'no'}. {r.get('rule') or ''}" for r in bad))) if bad else JUDGE
            first, then = list(pool.map(lambda r: says(JUDGE, r, "judge"), test)), list(pool.map(lambda r: says(better, r, "judge"), test))
        told[name] = dict(test=len(test), before=sum(first), after=sum(then), won=sum(b and not a for a, b in zip(first, then)), lost=sum(a and not b for a, b in zip(first, then)), text=better)
        print(name, {k: v for k, v in told[name].items() if k != "text"})
    Path(out).write_text(json.dumps(dict(told, usd={k: round(v, 5) for k, v in spent.items()}), ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(spent)


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])

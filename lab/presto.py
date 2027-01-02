"""INV-01C. Real messages of people that order nothing of a business program: does anything wake up?

python lab/presto.py local PRESTO_ES.jsonl OUT.jsonl MATCHED.jsonl [...]   All of them, no AI. Keeps those that would reach it.
python lab/presto.py ask   OUT.jsonl MATCHED.jsonl [...]                  Those, as the product asks. Needs AI_GATEWAY_API_KEY.
PRESTO (Google, CC BY 4.0) is not in the repository. PRESTO_ES has one {"id", "text"} per line.
MATCHED are files of flow_phrases.py: their procedures count as learned, and so does every field of reserved_c.py.
It says nothing about understanding orders: nobody in PRESTO asks for a change in a business program.
"""

import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import flow_phrases
import reserved
import reserved_c
import flow
import intent
import orders
import retell


@lru_cache(1)
def learned(files):
    """Every field of both lists and every procedure, as if one person had taught them all."""
    skills = set()
    for noun, field, value, _ in reserved_c.DEV_TASKS + reserved_c.FINAL_TASKS:
        roles = intent.parse(f"Actualiza el {noun} #1 {field} a {value.format(n=1)}")[0].split("|")
        skills.add((roles[1], roles[2], roles[3].startswith("{n")))
    texts = sorted({(r["module"], r["family"]): r["text"] for f in files for r in flow_phrases.load(f)}.values())
    return sorted(skills), texts, {flow.read(t)[0] for t in texts}


def look(job):
    row, files = job
    skills, texts, patterns = learned(files)
    text, known = row["text"], flow.read(row["text"])
    return dict(row, parsed=bool(intent.parse(text)), local=orders.match(text, skills), plain=orders.plain(text, skills),
                same_words=bool(known and known[1] and known[0] in patterns), values=len(known[1]) if known else 0, near=len(retell.fitting(text, texts)))


def local(source, out, *files):
    rows = flow_phrases.load(source)
    with ProcessPoolExecutor(6) as pool:
        rows = list(pool.map(look, [(r, files) for r in rows], chunksize=500))
    print(len(rows), "messages,", len({r["text"] for r in rows}), "different")
    print("skills", len(learned(files)[0]), "procedures", len(learned(files)[1]))
    print({k: sum(bool(r[k]) for r in rows) for k in ("parsed", "local", "plain", "same_words", "values", "near")})
    keep = [r for r in rows if r["parsed"] or r["local"] or r["plain"] or r["same_words"] or r["near"]]
    Path(out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep), encoding="utf-8", newline="\n")


def ask(out, *files):
    _, texts, _ = learned(files)
    rows = flow_phrases.load(out)

    def one(r):
        r["request"] = r["text"]
        flow_phrases.find(r, texts)
        return r

    with ThreadPoolExecutor(16) as pool:
        rows = list(pool.map(one, rows))
    Path(out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    print(Counter((r["asked"], bool(r["told"])) for r in rows), dict(reserved.spent))


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])

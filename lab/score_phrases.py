"""Score frozen Spanish retrieval against blind prompts, without a family ID at lookup."""
from pathlib import Path
import sys
import json

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"addons/odoo_ai_skillforge/tools"))
import intent
import program


def score(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [r["index"] for r in rows] == list(range(100))
    known = {intent.parse(r["original"])[0] for r in rows[:5]}
    assert len(known)==5
    development = {program.parse(r["text"])[0] for r in rows[:50] if r["text"] and program.parse(r["text"])}
    seen = set()
    counts = {}
    for group in ("dev","held","unseen","unique_unseen"):
        selected = rows[:50] if group=="dev" else rows[50:]
        n=hits=wrong=0
        for r in selected:
            text=r["text"] or ""
            raw=program.parse(text)
            if group.endswith("unseen") and raw and raw[0] in development:
                continue
            if group=="unique_unseen" and raw:
                if raw[0] in seen:
                    continue
                seen.add(raw[0])
            parsed=intent.parse(text)
            n+=1
            if parsed and parsed[0] in known:
                if parsed==intent.parse(r["original"]):
                    hits+=1
                else:
                    wrong+=1
        counts[group]={"requests":n,"correct":hits,"wrong":wrong,"abstentions":n-hits-wrong}
    counts["quota"]=sum(r["cost"] for r in rows)
    return counts

if __name__=="__main__":
    print(json.dumps(score(Path(sys.argv[1])),indent=2))

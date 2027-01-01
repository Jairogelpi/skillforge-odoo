"""INV-01B. Compare ways to decide whether a sentence is an order, with number, noun, field and value hidden.

python lab/compare_readers.py OUT.json TEST.jsonl TRAIN.jsonl [...]    Needs torch, transformers and scikit-learn.
Thresholds come only from a tenth of the training requests. TEST has other fields, styles and traps.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer

import intent
import orders
import reserved

torch.manual_seed(7)
rng = np.random.default_rng(7)
ENCODER = EMBEDDER = "intfloat/multilingual-e5-small"
NAMES = {"ID": "[número]", "VAL": "[valor]", "FLD": "[campo]", "DOC": "[documento]"}


def skills(tasks):
    out = []
    for noun, field, value, _ in tasks:
        roles = intent.parse(f"Actualiza el {noun} #1 {field} a {value.format(n=1)}")[0].split("|")
        out.append((roles[1], roles[2], roles[3].startswith("{n")))
    return out


def load(paths, known):
    rows = [json.loads(line) for p in paths for line in Path(p).read_text(encoding="utf-8").splitlines()]
    for r in rows:
        seen = orders.read(r["text"], known)
        r["plain"] = " ".join(NAMES.get(w, w) for w in seen[0]) if seen else None
        r["order"], r["no"] = r["labels"] == ["ORDEN"] * 2, r["labels"] == ["NO"] * 2
        r["stop"] = bool(seen and orders.STOP.intersection(seen[0]))
        r["local"] = bool(orders.match(r["text"], known)) if seen else False
    return rows


def batches(texts, size, order=None):
    order = range(len(texts)) if order is None else order
    for i in range(0, len(order), size):
        yield [int(j) for j in order[i : i + size]]


def fine_tune(train, sets, epochs=2):
    tok = AutoTokenizer.from_pretrained(ENCODER)
    net = AutoModelForSequenceClassification.from_pretrained(ENCODER, num_labels=1)
    x, y = [r["plain"] for r in train], torch.tensor([float(r["order"]) for r in train])
    steps = epochs * (len(x) // 32 + 1)
    opt = torch.optim.AdamW(net.parameters(), lr=5e-5, weight_decay=0.01)
    plan = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min((s + 1) / 100, max(0, (steps - s) / steps)))
    net.train()
    done, start = 0, time.time()
    for _ in range(epochs):
        for b in batches(x, 32, rng.permutation(len(x))):
            enc = tok([x[j] for j in b], padding=True, truncation=True, max_length=72, return_tensors="pt")
            loss = torch.nn.functional.binary_cross_entropy_with_logits(net(**enc).logits[:, 0], y[b])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step(), plan.step(), opt.zero_grad()
            done += 1
            if done % 200 == 0:
                print("step", done, "of", steps, round(loss.item(), 4), round(time.time() - start), "s", flush=True)
    net.eval()
    net.save_pretrained(sys.argv[1] + ".model"), tok.save_pretrained(sys.argv[1] + ".model")
    out = []
    with torch.no_grad():
        for texts in sets:
            out.append(np.concatenate([
                net(**tok([texts[j] for j in b], padding=True, truncation=True, max_length=72, return_tensors="pt")).logits[:, 0].numpy()
                for b in batches(texts, 64)]))
    return out


def embed(sets):
    tok, net = AutoTokenizer.from_pretrained(EMBEDDER), AutoModel.from_pretrained(EMBEDDER).eval()
    out = []
    with torch.no_grad():
        for texts in sets:
            parts = []
            for b in batches(texts, 64):
                enc = tok(["query: " + texts[j] for j in b], padding=True, truncation=True, max_length=80, return_tensors="pt")
                h, m = net(**enc).last_hidden_state, enc["attention_mask"][..., None]
                parts.append(torch.nn.functional.normalize((h * m).sum(1) / m.sum(1), dim=1).numpy())
            out.append(np.concatenate(parts))
    return out


def main(out, test, paths):
    train = [r for r in load(paths, skills(reserved.TASKS[: reserved.SEEN])) if r["plain"] and (r["order"] or r["no"])]
    held = [r for r in train if r["n"] % 10 == 0]
    train = [r for r in train if r["n"] % 10]
    every = load([test], skills(reserved.TASKS[reserved.SEEN :]))
    final = [r for r in every if r["plain"]]
    total, nos = sum(r["order"] and reserved.in_domain(r) for r in every), sum(r["no"] for r in every)
    print("train", len(train), "held", len(held), "test orders", total, "others", nos, flush=True)
    texts = [[r["plain"] for r in part] for part in (train, held, final)]
    scores = {}
    vectors = embed(texts)
    linear = LogisticRegression(C=30, max_iter=3000).fit(vectors[0], [r["order"] for r in train])
    scores["embeddings"] = [linear.decision_function(v) for v in vectors[1:]]
    print("embeddings done", flush=True)
    scores["encoder"] = fine_tune(train, texts[1:])
    both = lambda k: (scores["encoder"][k] / 2 + scores["embeddings"][k] / 2)
    scores["mean"] = [both(0), both(1)]
    gold = np.array([r["order"] and reserved.in_domain(r) for r in final])
    no = np.array([r["no"] for r in final])
    stop, local = np.array([r["stop"] for r in final]), np.array([r["local"] for r in final])
    held_no = np.array([r["no"] for r in held])
    result = {"local": dict(recall=round((local & gold).sum() / total, 4), misuse=int((local & no).sum()), n=nos)}
    for name, (h, f) in scores.items():
        for rate in (0.0005, 0.001, 0.003):
            cut = np.sort(h[held_no])[::-1][int(rate * held_no.sum())]
            for extra, ok in (("", f > cut), (" no stop words", (f > cut) & ~stop), (" or local", (f > cut) & ~stop | local)):
                result[f"{name} {rate}{extra}"] = dict(
                    recall=round((ok & gold).sum() / total, 4), misuse=int((ok & no).sum()), n=nos,
                    high=round(reserved.bound(int((ok & no).sum()), nos, True), 5))
        # What no threshold could improve: chosen on the test itself, only to know the ceiling.
        cut = np.sort(f[no])[::-1][int(0.0005 * nos)]
        result[f"{name} ceiling at 0.0005"] = dict(recall=round(((f > cut) & gold).sum() / total, 4))
    Path(out).write_text(json.dumps(result, indent=1), encoding="utf-8")
    np.savez(out + ".npz", gold=gold, no=no, stop=stop, local=local, **{k: v[1] for k, v in scores.items()},
             **{"held_" + k: v[0] for k, v in scores.items()}, held_no=held_no)
    for k, v in result.items():
        print(k, v)
    f = scores["encoder"][1]
    for i in np.argsort(-f):
        if no[i] and f[i] > 2:
            print("FALSE %.1f" % f[i], final[i]["text"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])

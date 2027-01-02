"""INV-01C. Fine-tune a small local encoder to tell an order from anything else, with the four roles hidden.

python lab/train_reader.py OUT_DIR START_MODEL PHRASES.jsonl [...]    Needs torch and transformers.
A quarter of the styles and traps is left out of the fit and measured: new kinds of sentence are what fails.
SF_ALL=1 fits with everything and keeps the threshold given in SF_CUT, for the model that is frozen.
"""

import json
import os
import random
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

import intent
import orders
import reserved
import reserved_c

NAMES = {"ID": "[número]", "VAL": "[valor]", "FLD": "[campo]", "DOC": "[documento]"}


def skills(tasks):
    out = []
    for noun, field, value, _ in tasks:
        roles = intent.parse(f"Actualiza el {noun} #1 {field} a {value.format(n=1)}")[0].split("|")
        out.append((roles[1], roles[2], roles[3].startswith("{n")))
    return out


def plain(words):
    return " ".join(NAMES.get(w, w) for w in words)


def load(path, tasks):
    """Each phrase as its words with the roles hidden. What the reader gets wrong never reaches the model."""
    reserved.TASKS = tasks
    # The same field as "pedido de compra": a mistake in the list of development, noticed with the phrases made.
    skip = ("compra", "referencia del proveedor")
    mine = {i: skill for i, skill in enumerate(skills(tasks)) if tasks[i][:2] != skip}
    known, rows = list(mine.values()), []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["task"] not in mine:
            continue
        value = tasks[r["task"]][2]
        seen = orders.read(r["text"], known)
        r["order"], r["no"] = r["labels"] == ["ORDEN"] * 2, r["labels"] == ["NO"] * 2
        r["domain"] = r["order"] and reserved.in_domain(r)
        want = str(r["n"] if value == "{n}" else value.format(n=r["n"]).strip("«»"))
        r["exact"] = bool(seen) and seen[1] == mine[r["task"]] and seen[2] == r["n"] and str(seen[3]) == want
        r["plain"] = plain(seen[0]) if seen else None
        r["stop"] = bool(seen and orders.STOP.intersection(seen[0]))
        rows.append(r)
    return rows


def held(row):
    return zlib.crc32(row["style"].encode()) % 4 == 0


def scores(net, tok, texts):
    out = np.zeros(len(texts))
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    with torch.no_grad():
        for i in range(0, len(order), 64):
            b = order[i : i + 64]
            out[b] = net(**tok([texts[j] for j in b], padding=True, truncation=True, max_length=96, return_tensors="pt")).logits[:, 0].numpy()
    return out


def report(rows, s, cuts):
    total, nos = sum(r["domain"] for r in rows), sum(r["no"] for r in rows)
    for cut in cuts:
        on = [r for r, x in zip(rows, s) if x > cut and not r["stop"]]
        hits, bad = sum(r["domain"] and r["exact"] for r in on), sum(r["no"] for r in on) + sum(r["order"] and not r["exact"] for r in on)
        print(f"cut {cut:5.2f} recognized {hits / total:.4f} (low {reserved.bound(hits, total, False):.4f}) "
              f"misuse {bad}/{nos + total} (high {reserved.bound(bad, nos + total, True):.5f})", flush=True)


def main(out, start, paths):
    random.seed(7), torch.manual_seed(7)
    torch.set_num_threads(int(os.getenv("SF_THREADS", "6")))
    every = os.getenv("SF_ALL")
    rows = [r for p in paths for r in load(p, reserved_c.DEV_TASKS)]
    fresh = [r for r in rows if r["style"] in reserved_c.DEV_TRAPS + reserved_c.DEV_STYLES]
    test = [r for r in fresh if held(r)]
    train = [r for r in rows if r["plain"] and (r["order"] or r["no"]) and (every or not held(r))]
    print("train", len(train), "held", len(test), flush=True)
    tok, net = AutoTokenizer.from_pretrained(start), AutoModelForSequenceClassification.from_pretrained(start, num_labels=1)
    # Near lengths together: most of the time goes to padding.
    random.shuffle(train)
    chunks = [sorted(train[i : i + 1600], key=lambda r: len(r["plain"])) for i in range(0, len(train), 1600)]
    batches = [c[i : i + 32] for c in chunks for i in range(0, len(c), 32)]
    random.shuffle(batches)
    opt = torch.optim.AdamW(net.parameters(), lr=4e-5, weight_decay=0.01)
    plan = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: min((k + 1) / 50, (len(batches) - k) / len(batches)))
    net.train()
    began, mean = time.time(), 0
    for k, b in enumerate(batches):
        logits = net(**tok([r["plain"] for r in b], padding=True, truncation=True, max_length=96, return_tensors="pt")).logits[:, 0]
        loss = torch.nn.functional.binary_cross_entropy_with_logits(logits, torch.tensor([float(r["order"]) for r in b]))
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step(), plan.step(), opt.zero_grad()
        mean += loss.item()
        if k % 100 == 99:
            print("step", k + 1, "of", len(batches), round(mean / 100, 4), round(time.time() - began), "s", flush=True)
            mean = 0
    net.eval()
    net.save_pretrained(out), tok.save_pretrained(out)
    if every:
        return
    test = [r for r in test if r["plain"] or r["domain"] or r["no"]]
    s = np.full(len(test), -99.0)
    at = [i for i, r in enumerate(test) if r["plain"]]
    s[at] = scores(net, tok, [test[i]["plain"] for i in at])
    report(test, s, (0, 1, 2, 3, 4, 5, 6))
    worst = sorted((i for i in range(len(test)) if test[i]["no"]), key=lambda i: -s[i])[:40]
    for i in worst:
        print("NO %.1f" % s[i], test[i]["style"][:40], "|", test[i]["text"])
    for i in sorted((i for i in range(len(test)) if test[i]["domain"] and test[i]["plain"]), key=lambda i: s[i])[:40]:
        print("ORDEN %.1f" % s[i], test[i]["style"][:40], "|", test[i]["text"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])

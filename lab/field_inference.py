"""Run only artificial field requests via Token Pass. Never log the credential or raw HTTP errors."""

import concurrent.futures
import json
import os
import sys
import time
from pathlib import Path
from urllib import error, request

from field_tasks import SYSTEM, prompt, trial

URL = "https://ai-gateway.vercel.sh/v1/chat/completions"
MODEL = "zai/glm-5.3-flash"


def run(root, key, mode="compact", count=1000, indices=None):
    root.mkdir(exist_ok=True, parents=True)
    model = MODEL if mode != "router" else "deepseek/deepseek-v4.1-flash-1214"

    def query(i):
        path = root / f"{mode}-{i + 1}.json"
        if path.exists():
            return
        t = trial(i % 50, i // 50)
        if mode == "retry":
            source = root / f"compact-{i + 1}.json"
            if not source.exists() or isinstance(json.loads(source.read_bytes())["values"], dict):
                return
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt(t, mode != "verbose")},
            ],
            "temperature": 0,
            "max_tokens": 512 if mode in ("retry", "structured") else 160,
            "providerOptions": {"gateway": {"only": ["token-pass"]}},
        }
        if mode in ("retry", "structured"):
            body["response_format"] = {"type": "json_object"}
        if mode != "effort":
            body["reasoning_effort"] = "none"
        req = request.Request(
            URL,
            json.dumps(body).encode(),
            {"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        )
        start = time.monotonic()
        for attempt in range(5):
            try:
                with request.urlopen(req, timeout=90) as response:
                    d = json.load(response)
                break
            except error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504) or attempt == 4:
                    raise RuntimeError(f"HTTP {e.code}") from None
                time.sleep(5 * (attempt + 1))
        seconds = time.monotonic() - start
        raw = d["choices"][0]["message"]["content"] or ""
        try:
            values = json.loads(raw.strip().removeprefix("```json").removesuffix("```"))
        except ValueError:
            values = None
        u = d["usage"]
        row = {
            "uid": i + 1,
            "model": d["model"],
            "mode": mode,
            "seconds": seconds,
            "values": values,
            "input": u["prompt_tokens"],
            "output": u["completion_tokens"],
            "cost": u["cost"],
            "reasoning": u.get("completion_tokens_details", {}).get("reasoning_tokens"),
            "market": u.get("market_cost"),
            "cached": u.get("prompt_tokens_details", {}).get("cached_tokens", 0),
        }
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(row), encoding="utf-8")
        tmp.replace(path)

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        if indices is not None:
            list(pool.map(query, indices))
            return
        for i in range(0, count, 20):
            list(pool.map(query, range(i, min(count, i + 20))))
            print(mode, min(count, i + 20), flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), os.environ["AI_GATEWAY_API_KEY"], sys.argv[2], int(sys.argv[3]))

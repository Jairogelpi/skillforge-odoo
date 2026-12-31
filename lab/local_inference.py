"""Host relay for an isolated worker. Only local Ollama and preselected models."""
import json
from pathlib import Path
import sys
import time
import urllib.request

work = Path(sys.argv[1])
while not (work / "finished").exists():
    pending = list(work.glob("*.request"))
    if not pending:
        time.sleep(0.1)
    for path in pending:
        try:
            body = json.loads(path.read_bytes())
            if body["model"] not in {"qwen3:8b", "qwen3:1.7b"}:
                raise ValueError("Unexpected model")
            payload = dict(model=body["model"], messages=body["messages"],
                           tools=body.get("tools", []), temperature=0,
                           reasoning_effort="none", max_tokens=2048, seed=42)
            req = urllib.request.Request("http://127.0.0.1:11546/v1/chat/completions",
                                         json.dumps(payload).encode(),
                                         {"Content-Type": "application/json"})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=900) as res:
                result = json.load(res)
        except Exception as exc:
            result = {"relay_error": str(exc)}
        tmp = path.with_suffix(".replying")
        tmp.write_text(json.dumps(result), encoding="utf-8")
        tmp.replace(path.with_suffix(".response"))
        path.unlink(missing_ok=True)

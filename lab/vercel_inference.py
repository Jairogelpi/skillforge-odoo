"""Token Pass relay. The gateway key stays in the host process."""
from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
import json
from pathlib import Path
import sys
import time
from urllib import request, error

MODELS = {"deepseek/deepseek-v4.1-flash-1214", "zai/glm-5.3-flash"}
URL = "https://ai-gateway.vercel.sh/v1/chat/completions"


def serve(path, key):
    body = json.loads(path.read_bytes())
    if body["model"] not in MODELS:
        raise ValueError("Unexpected model")
    payload = dict(model=body["model"], messages=body["messages"],
                   tools=body.get("tools", []), max_tokens=4096,
                   providerOptions={"gateway": {"only": ["token-pass"]}})
    req = request.Request(URL, json.dumps(payload).encode(),
                          {"Content-Type": "application/json", "Authorization": "Bearer " + key})
    paused = 0
    for attempt in range(310):
        try:
            with request.urlopen(req, timeout=360) as response:
                data = json.load(response)
            if "cost" not in data["usage"] or not data["choices"]:
                raise ValueError("Missing usage or choice")
            data["paused"] = paused
            return data
        except error.HTTPError as exc:
            code = exc.code
            if code == 429 or code == 402:
                delay = 60
                if paused == 0:
                    print("Waiting on gateway", code, flush=True)
                time.sleep(delay)
                paused += delay
                continue
            if code < 500 or attempt >= 5:
                raise
        except (OSError, ValueError):
            if attempt >= 5:
                raise
        time.sleep(3)
    raise TimeoutError("Token Pass unavailable")


def process(path, key):
    try:
        result = serve(path, key)
    except Exception as exc:
        result = {"relay_error": type(exc).__name__ + " " + str(getattr(exc, "code", ""))}
        print(result, flush=True)
    tmp = path.with_suffix(".replying")
    tmp.write_text(json.dumps(result), encoding="utf-8")
    tmp.replace(path.with_suffix(".response"))
    path.unlink(missing_ok=True)


def main(work):
    key = getpass("Vercel key: ")
    pending = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        while not (work / "finished").exists():
            for path, job in list(pending.items()):
                if job.done():
                    job.result()
                    del pending[path]
            for path in work.glob("*.request"):
                if path not in pending:
                    pending[path] = pool.submit(process, path, key)
            time.sleep(0.1)


if __name__ == "__main__":
    main(Path(sys.argv[1]))

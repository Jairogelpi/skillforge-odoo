# Copyright 2026 jairogelpi

"""Client of any AI provider: the ones with the API of OpenAI, in the cloud or your own, and
Claude with its own.

A conversation is a list of messages that JSON can keep:
- ``{"role": "user", "text"}``
- ``{"role": "assistant", "text", "calls": [{"id", "name", "input"}], "raw"}``
- ``{"role": "tool", "answers": [{"id", "content", "failed"}]}``

``raw`` is what the model said in its own words: some need to receive it back as it was.
"""

import json
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import requests

PROVIDERS = {
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"),
    "openai": ("OpenAI", "https://api.openai.com/v1"),
    "claude": ("Claude", "https://api.anthropic.com"),
    "gemini": ("Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
    "mistral": ("Mistral", "https://api.mistral.ai/v1"),
}
CLAUDE_HOST = "api.anthropic.com"
MAX_OUTPUT = 16000


class LlmError(Exception):
    """The provider did not give an answer.

    The problem is one of: key, model, credit, busy, unreachable, answer.
    """

    def __init__(self, message, problem="answer"):
        super().__init__(message)
        self.problem = problem


@dataclass(frozen=True)
class Provider:
    url: str
    model: str
    api_key: str = ""
    timeout: int = 120

    @property
    def is_claude(self):
        return urlsplit(self.url).hostname == CLAUDE_HOST

    def address(self, path):
        base = self.url.rstrip("/")
        if self.is_claude and not base.endswith("/v1"):
            base += "/v1"
        return f"{base}/{path}"

    def headers(self):
        if self.is_claude:
            return {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}


def _problem_of(status, text):
    if status in (401, 403):
        return "key"
    if status == 402 or re.search(r"credit|billing|quota|insufficient", text, re.IGNORECASE):
        return "credit"
    if status == 404 or (status == 400 and "model" in text.lower()):
        return "model"
    if status in (429, 503, 529):
        return "busy"
    return "answer"


def _send(provider, path, method="POST", **kwargs):
    try:
        response = requests.request(
            method,
            provider.address(path),
            headers=provider.headers(),
            timeout=provider.timeout,
            allow_redirects=False,
            **kwargs,
        )
    except requests.RequestException as err:
        # Not the message, which could include the address or the key.
        raise LlmError(type(err).__name__, "unreachable") from err
    if response.status_code != requests.codes.ok:
        raise LlmError(
            f"HTTP {response.status_code}", _problem_of(response.status_code, response.text[:4000])
        )
    try:
        data = response.json()
    except ValueError as err:
        raise LlmError("unexpected answer") from err
    if not isinstance(data, dict):
        raise LlmError("unexpected answer")
    return data


def _dicts(value):
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


# Claude


def _to_claude(messages, exact):
    out = []

    def add(role, content):
        if not content:
            return
        # Two in a row from the same side go together.
        if out and out[-1]["role"] == role:
            out[-1]["content"] = [*out[-1]["content"], *content]
        else:
            out.append({"role": role, "content": content})

    for message in messages:
        if message["role"] == "user":
            add("user", [{"type": "text", "text": message["text"]}])
        elif message["role"] == "tool":
            add(
                "user",
                [
                    {
                        "type": "tool_result",
                        "tool_use_id": answer["id"],
                        "content": answer["content"],
                        **({"is_error": True} if answer.get("failed") else {}),
                    }
                    for answer in message["answers"]
                ],
            )
        elif exact and isinstance(message.get("raw"), list):
            add("assistant", message["raw"])
        else:
            text = [{"type": "text", "text": message["text"]}] if message["text"] else []
            add(
                "assistant",
                text
                + [
                    {
                        "type": "tool_use",
                        "id": call["id"],
                        "name": call["name"],
                        "input": call["input"] if isinstance(call["input"], dict) else {},
                    }
                    for call in message["calls"]
                ],
            )
    return out


def _ask_claude(provider, system, messages, tools):
    def request(exact):
        return {
            "model": provider.model,
            "max_tokens": MAX_OUTPUT,
            "system": [
                {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
            ],
            **(
                {
                    "tools": [
                        {
                            "name": tool["name"],
                            "description": tool["description"],
                            "input_schema": tool["input"],
                        }
                        for tool in tools
                    ]
                }
                if tools
                else {}
            ),
            "messages": _to_claude(messages, exact),
        }

    try:
        data = _send(provider, "messages", json=request(True))
    except LlmError as err:
        # What it thought before only counts for the same model and the same conversation. If
        # something of that changed, go on with what was said.
        thought = any(isinstance(message.get("raw"), list) for message in messages)
        if not thought or err.problem not in ("answer", "model"):
            raise
        data = _send(provider, "messages", json=request(False))
    blocks = _dicts(data.get("content"))
    reason = data.get("stop_reason")
    calls = [
        {"id": str(block.get("id")), "name": str(block.get("name")), "input": block.get("input")}
        for block in blocks
        if block.get("type") == "tool_use"
    ]
    stop = {"refusal": "refused", "max_tokens": "length"}.get(reason, "done")
    if reason != "tool_use":
        calls = []
    text = "\n".join(str(b.get("text", "")) for b in blocks if b.get("type") == "text").strip()
    return {"text": text, "calls": calls, "raw": blocks, "stop": stop}


# The API of OpenAI


def _to_openai(system, messages):
    out = [{"role": "system", "content": system}]
    for message in messages:
        if message["role"] == "user":
            out.append({"role": "user", "content": message["text"]})
        elif message["role"] == "tool":
            out += [
                {"role": "tool", "tool_call_id": answer["id"], "content": answer["content"]}
                for answer in message["answers"]
            ]
        elif isinstance(message.get("raw"), dict):
            out.append({**message["raw"], "role": "assistant"})
        else:
            calls = [
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {"name": call["name"], "arguments": json.dumps(call["input"] or {})},
                }
                for call in message["calls"]
            ]
            out.append(
                {
                    "role": "assistant",
                    "content": message["text"] or None,
                    **({"tool_calls": calls} if calls else {}),
                }
            )
    return out


def _arguments(value):
    """Some small models leave an empty text, or something broken, where the arguments go."""
    if not isinstance(value, str):
        return value or {}
    try:
        return json.loads(value) if value.strip() else {}
    except ValueError:
        return value


def _ask_openai(provider, system, messages, tools):
    data = _send(
        provider,
        "chat/completions",
        json={
            "model": provider.model,
            "messages": _to_openai(system, messages),
            **(
                {
                    "tools": [
                        {
                            "type": "function",
                            "function": {
                                "name": tool["name"],
                                "description": tool["description"],
                                "parameters": tool["input"],
                            },
                        }
                        for tool in tools
                    ]
                }
                if tools
                else {}
            ),
        },
    )
    choices = _dicts(data.get("choices"))
    message = choices[0].get("message") if choices else None
    if not isinstance(message, dict):
        raise LlmError("unexpected answer")
    asked = _dicts(message.get("tool_calls"))
    calls = []
    for index, call in enumerate(asked):
        function = call.get("function") if isinstance(call.get("function"), dict) else {}
        calls.append(
            {
                "id": str(call.get("id") or f"call_{index}"),
                "name": str(function.get("name") or ""),
                "input": _arguments(function.get("arguments")),
            }
        )
    content = message.get("content")
    text = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip() if isinstance(content, str) else ""
    reason = choices[0].get("finish_reason")
    refused = reason == "content_filter" or (not text and not calls and bool(message.get("refusal")))
    stop = "refused" if refused else "length" if reason == "length" else "done"
    # Without a different number for each call there is no way to answer them: it is written again.
    exact = all(call.get("id") for call in asked) and len({c["id"] for c in calls}) == len(calls)
    return {
        "text": text,
        "calls": calls if stop == "done" else [],
        **({"raw": message} if exact else {}),
        "stop": stop,
    }


def converse(provider, system, messages, tools=()):
    """Go on with a conversation: what the model says and the tools that it wants to use."""
    ask = _ask_claude if provider.is_claude else _ask_openai
    return ask(provider, system, messages, tools)


def complete(url, messages, *, model, api_key, timeout):
    """Return the answer to one question."""
    provider = Provider(url, model, api_key, timeout)
    system = "\n".join(m["content"] for m in messages if m["role"] == "system")
    reply = converse(
        provider,
        system,
        [{"role": "user", "text": m["content"]} for m in messages if m["role"] == "user"],
    )
    if not reply["text"] or reply["stop"] == "refused":
        raise LlmError("empty answer")
    return reply["text"]


def list_models(provider):
    """The models that a key can use. Empty when the provider does not tell."""
    path = "models?limit=200" if provider.is_claude else "models"
    names = [str(item.get("id") or "") for item in _dicts(_send(provider, path, "GET").get("data"))]
    return [name.removeprefix("models/") for name in names if name][:500]


def transcribe(url, name, content, mimetype, *, model, api_key, timeout):
    """Return the text of a recording."""
    data = _send(
        Provider(url, model, api_key, timeout),
        "audio/transcriptions",
        files={"file": (name, content, mimetype)},
        data={"model": model},
    )
    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        raise LlmError("empty transcription")
    return text.strip()

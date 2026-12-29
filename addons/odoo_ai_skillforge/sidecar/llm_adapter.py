"""Pieza 7a: Zero-Dependency BYOK & Local LLM Adapter (Breaks Odoo 20 ai.api.odoo.com Lock-In).

Supports:
- Local on-premise OpenAI-compatible servers (Ollama, vLLM, LM Studio) — zero data egress.
- Cloud BYOK providers (OpenAI, OpenRouter, Azure, Anthropic Messages API).
- Deterministic Offline/Replay backend for reproducible tests at $0 cost.
"""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass
class LLMProviderConfig:
    provider: str = "offline_mock"  # "vercel_ai_gateway", "openai_compatible", "anthropic", "ollama", "offline_mock"
    model: str = "alibaba/qwen3.7-flash"
    base_url: str = "https://ai-gateway.vercel.sh/v1/chat/completions"
    api_key_env: str = "AI_GATEWAY_API_KEY"
    api_key_override: str = ""
    input_cost_per_1m_eur: float = 0.03
    output_cost_per_1m_eur: float = 0.13
    timeout_sec: int = 60


@dataclass
class LLMResponse:
    content: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_eur: float
    model: str
    provider: str


class BYOKLLMAdapter:
    """Stdlib-only multi-provider adapter for X2 (local/small) and X3 (frontier) tiers."""

    def __init__(self, config: LLMProviderConfig) -> None:
        self.config = config

    def build_request_payload(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> dict[str, Any]:
        if self.config.provider == "anthropic":
            return {
                "model": self.config.model,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            }
        # OpenAI / Ollama / vLLM / OpenRouter standard schema
        return {
            "model": self.config.model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

    def estimate_cost_eur(self, prompt_tokens: int, completion_tokens: int) -> float:
        cost = (
            (prompt_tokens / 1_000_000.0) * self.config.input_cost_per_1m_eur
            + (completion_tokens / 1_000_000.0) * self.config.output_cost_per_1m_eur
        )
        return round(cost, 6)

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        if self.config.provider == "offline_mock":
            ptok = max(50, len(system_prompt.split()) + len(user_prompt.split()))
            ctok = 90
            return LLMResponse(
                content=f"[offline_mock:{self.config.model}] Handled open-ended request safely.",
                prompt_tokens=ptok,
                completion_tokens=ctok,
                total_tokens=ptok + ctok,
                estimated_cost_eur=self.estimate_cost_eur(ptok, ctok),
                model=self.config.model,
                provider=self.config.provider,
            )

        payload = self.build_request_payload(system_prompt, user_prompt, temperature, max_tokens)
        headers = {"Content-Type": "application/json"}
        api_key = self.config.api_key_override or os.environ.get(self.config.api_key_env, "")

        if self.config.provider == "anthropic":
            headers["x-api-key"] = api_key
            headers["anthropic-version"] = "2023-06-01"
        elif api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        req = urllib.request.Request(
            self.config.base_url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.config.timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        if self.config.provider == "anthropic":
            text = "".join(block.get("text", "") for block in data.get("content", []))
            usage = data.get("usage", {})
            ptok = int(usage.get("input_tokens", 0))
            ctok = int(usage.get("output_tokens", 0))
        else:
            msg = data["choices"][0]["message"]
            text = (msg.get("content") or "").strip() or (msg.get("reasoning") or "").strip()
            usage = data.get("usage", {})
            ptok = int(usage.get("prompt_tokens", 0))
            ctok = int(usage.get("completion_tokens", 0))

        return LLMResponse(
            content=text,
            prompt_tokens=ptok,
            completion_tokens=ctok,
            total_tokens=ptok + ctok,
            estimated_cost_eur=self.estimate_cost_eur(ptok, ctok),
            model=self.config.model,
            provider=self.config.provider,
        )

"""Minimal Ollama chat client (stdlib only) that returns text, token counts and latency."""
from __future__ import annotations

import json
import re
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

CONFIG_PATH = Path(__file__).resolve().parents[1] / "models" / "config.yaml"
THINK_RE = re.compile(r"<think>.*?</think>", re.S)


def load_config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


@dataclass
class LLMResult:
    text: str
    thinking: str
    prompt_tokens: int
    completion_tokens: int
    latency_s: float
    raw: dict[str, Any]


class OllamaClient:
    def __init__(self, model: str, config: dict[str, Any] | None = None) -> None:
        cfg = config or load_config()
        if model not in cfg["models"]:
            raise KeyError(f"unknown model {model!r}; configured: {sorted(cfg['models'])}")
        self.name = model
        self.spec = cfg["models"][model]
        self.base_url = cfg["provider_defaults"]["base_url"].rstrip("/")
        self.timeout = cfg["provider_defaults"].get("request_timeout_s", 600)

    def chat(self, messages: list[dict[str, str]], params: dict[str, Any], variant: dict[str, Any],
             json_schema: dict[str, Any] | None = None) -> LLMResult:
        options = {
            "temperature": params.get("temperature", 0.0),
            "top_p": params.get("top_p", 1.0),
            "seed": params.get("seed", 42),
            "num_predict": params.get("max_tokens", 1024),
            "num_ctx": params.get("num_ctx", 8192),
        }
        body: dict[str, Any] = {"model": self.spec["ollama_tag"], "messages": messages, "stream": False,
                                "options": options, "keep_alive": "30m"}
        fmt = variant.get("response_format")
        if fmt == "json_schema" and json_schema is not None:
            body["format"] = json_schema  # grammar-constrained decoding
        elif fmt in ("json", "json_schema"):
            body["format"] = "json"
        if "think" in variant:
            body["think"] = variant["think"]
        req = urllib.request.Request(f"{self.base_url}/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            data = json.loads(r.read())
        latency = time.perf_counter() - t0
        msg = data.get("message", {})
        text = msg.get("content", "") or ""
        thinking = msg.get("thinking", "") or ""
        if variant.get("strip_think_tags"):
            thinking += "".join(THINK_RE.findall(text))
            text = THINK_RE.sub("", text)
        return LLMResult(text=text.strip(), thinking=thinking, prompt_tokens=data.get("prompt_eval_count", 0),
                         completion_tokens=data.get("eval_count", 0), latency_s=latency, raw=data)

"""Chat clients (stdlib only) that return text, token counts, latency and, where the provider reports
it, the billed cost.

Two back-ends, chosen by `provider_defaults.provider` (or a model's own `provider`) in models/config.yaml:
  * ollama      - local Ollama /api/chat
  * openai      - any OpenAI-compatible /chat/completions endpoint (OpenRouter, Groq, Together,
                  vLLM, LM Studio ...). The API key is read from the env var named in `api_key_env`,
                  or from a .env file in the repo root.
Use `make_client(model)`; both clients expose the same .chat() signature.
"""
from __future__ import annotations

import http.client
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
# MODELS_CONFIG selects another catalogue, e.g. models/config.local.yaml for the local Ollama stand-ins.
CONFIG_PATH = (REPO_ROOT / os.environ["MODELS_CONFIG"]) if os.environ.get("MODELS_CONFIG") \
    else REPO_ROOT / "models" / "config.yaml"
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
    cost_usd: float | None = None      # billed cost when the provider reports it (OpenRouter does)
    served_by: str = ""                # upstream host that actually served the call


def _provider_kind(cfg: dict[str, Any], model: str) -> str:
    spec = cfg["models"][model]
    kind = spec.get("provider_kind") or cfg["provider_defaults"].get("provider_kind", "ollama")
    return str(kind).lower()


def make_client(model: str, config: dict[str, Any] | None = None):
    cfg = config or load_config()
    if model not in cfg["models"]:
        raise KeyError(f"unknown model {model!r}; configured: {sorted(cfg['models'])}")
    kind = _provider_kind(cfg, model)
    if kind == "ollama":
        return OllamaClient(model, cfg)
    if kind == "openai":
        return OpenAICompatClient(model, cfg)
    raise ValueError(f"unknown provider_kind {kind!r} for {model}")


def _load_dotenv() -> None:
    env = REPO_ROOT / ".env"
    if not env.exists():
        return
    # utf-8-sig: Windows editors (and PowerShell's Out-File) often write a BOM before the first key
    for line in env.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if v and not os.environ.get(k.strip()):  # an empty shell variable must not mask the .env value
                os.environ[k.strip()] = v


class OpenAICompatClient:
    """OpenAI-compatible chat completions. Variant keys understood:
    think: false | low | medium | high   -> `reasoning` (OpenRouter's unified reasoning control)
    response_format: json | json_schema  -> response_format json_object / json_schema (the Pydantic schema)
    strip_think_tags: true               -> move <think>...</think> out of the answer text
    """

    RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}

    def __init__(self, model: str, config: dict[str, Any] | None = None) -> None:
        cfg = config or load_config()
        self.name = model
        self.spec = cfg["models"][model]
        pd = {**cfg["provider_defaults"], **{k: v for k, v in self.spec.items() if k in (
            "base_url", "api_key_env", "request_timeout_s", "routing", "extra_headers")}}
        self.base_url = (os.environ.get("LLM_BASE_URL") or pd["base_url"]).rstrip("/")  # env override: vLLM, LM Studio, tests
        self.timeout = pd.get("request_timeout_s", 300)
        self.routing = pd.get("routing") or {}
        self.extra_headers = pd.get("extra_headers") or {}
        self.max_retries = int(pd.get("max_retries", 4))
        _load_dotenv()
        key_env = pd.get("api_key_env", "OPENROUTER_API_KEY")
        self.api_key = os.environ.get(key_env, "")
        if not self.api_key and "localhost" not in self.base_url and "127.0.0.1" not in self.base_url:
            raise RuntimeError(f"set {key_env} (environment or .env in the repo root) to call {self.base_url}")
        self.model_id = self.spec.get("api_model") or self.spec.get("ollama_tag") or model

    def _body(self, messages, params, variant, json_schema):
        body: dict[str, Any] = {
            "model": self.model_id, "messages": messages,
            "temperature": params.get("temperature", 0.0), "top_p": params.get("top_p", 1.0),
            "seed": params.get("seed", 42), "max_tokens": params.get("max_tokens", 1024),
            "usage": {"include": True},  # OpenRouter: return billed cost in usage.cost
        }
        fmt = variant.get("response_format")
        if fmt == "json_schema" and json_schema is not None:
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "output", "strict": False, "schema": json_schema}}
        elif fmt in ("json", "json_schema"):
            body["response_format"] = {"type": "json_object"}
        think = variant.get("think")
        if self.spec.get("reasoning_control", True) and think is not None:
            body["reasoning"] = {"enabled": False} if think is False else {"effort": str(think)}
        if self.routing:
            body["provider"] = self.routing
        return body

    def chat(self, messages: list[dict[str, str]], params: dict[str, Any], variant: dict[str, Any],
             json_schema: dict[str, Any] | None = None) -> LLMResult:
        body = self._body(messages, params, variant, json_schema)
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        data_bytes = json.dumps(body).encode()
        t0 = time.perf_counter()
        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            req = urllib.request.Request(f"{self.base_url}/chat/completions", data=data_bytes, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    data = json.loads(r.read())
                if "error" in data and not data.get("choices"):
                    raise RuntimeError(f"provider error: {json.dumps(data['error'])[:500]}")
                break
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")[:500]
                if e.code in self.RETRY_STATUS and attempt < self.max_retries:
                    time.sleep(min(60, 2 ** attempt * 2) + random.random())
                    continue
                raise RuntimeError(f"HTTP {e.code} from {self.base_url}: {detail}") from None
            except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError):
                if attempt < self.max_retries:
                    time.sleep(min(60, 2 ** attempt * 2) + random.random())
                    continue
                raise
        latency = time.perf_counter() - t0  # latency of the successful attempt only
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        text = msg.get("content") or ""
        thinking = msg.get("reasoning") or msg.get("reasoning_content") or ""
        if variant.get("strip_think_tags"):
            thinking += "".join(THINK_RE.findall(text))
            text = THINK_RE.sub("", text)
            if "</think>" in text:  # opening tag consumed by the chat template
                head, text = text.split("</think>", 1)
                thinking += head
        usage = data.get("usage") or {}
        return LLMResult(text=text.strip(), thinking=thinking, prompt_tokens=int(usage.get("prompt_tokens") or 0),
                         completion_tokens=int(usage.get("completion_tokens") or 0), latency_s=latency, raw=data,
                         cost_usd=usage.get("cost"), served_by=str(data.get("provider") or ""))


class OllamaClient:
    def __init__(self, model: str, config: dict[str, Any] | None = None) -> None:
        cfg = config or load_config()
        if model not in cfg["models"]:
            raise KeyError(f"unknown model {model!r}; configured: {sorted(cfg['models'])}")
        self.name = model
        self.spec = cfg["models"][model]
        self.base_url = cfg["provider_defaults"]["base_url"].rstrip("/")
        self.timeout = cfg["provider_defaults"].get("request_timeout_s", 600)
        # a local server under memory pressure can drop or stall a request; retry before giving up
        self.max_retries = int(cfg["provider_defaults"].get("max_retries", 2))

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
        if "think" in variant and self.spec.get("supports_thinking", True):
            body["think"] = variant["think"]
        req = urllib.request.Request(f"{self.base_url}/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    data = json.loads(r.read())
                break
            except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError):
                if attempt < self.max_retries:
                    time.sleep(min(60, 2 ** attempt * 5))
                    continue
                raise
        latency = time.perf_counter() - t0  # latency of the successful attempt only
        msg = data.get("message", {})
        text = msg.get("content", "") or ""
        thinking = msg.get("thinking", "") or ""
        if variant.get("strip_think_tags"):
            thinking += "".join(THINK_RE.findall(text))
            text = THINK_RE.sub("", text)
        return LLMResult(text=text.strip(), thinking=thinking, prompt_tokens=data.get("prompt_eval_count", 0),
                         completion_tokens=data.get("eval_count", 0), latency_s=latency, raw=data)

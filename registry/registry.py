"""File-backed, versioned prompt registry.

Layout:  registry/prompts/<prompt_id>/<semver>.yaml   (+ registry/prompts/_shared/*.j2 partials)

Every version is its own immutable file, so a prompt change is a new file plus a changelog
entry - never an edit in place. A version file is composed of four separate parts
(system_prompt, task_instruction, few_shot_examples, output_contract) that the `template`
assembles with Jinja2; shared policy text lives in `_shared/` partials.

    from registry import PromptRegistry
    reg = PromptRegistry()
    p = reg.render("kyc_risk_classifier", variables, version="^1.0", model="qwen3-14b")
    p.messages  -> [{"role": "system", ...}, {"role": "user", ...}]
    p.params    -> default_params merged with the model variant
    p.output_model.model_validate_json(raw)
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
PROMPTS_DIR = ROOT / "prompts"
REQUIRED_KEYS = (
    "id", "version", "owner", "description", "task_type", "input_schema", "output_schema", "template",
    "model_variants", "default_params", "changelog", "created_at",
)
PROMPT_PARTS = ("system_prompt", "task_instruction", "output_contract")
GENERATION_PARAMS = {"temperature", "top_p", "seed", "max_tokens", "num_ctx"}
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def _semver(v: str) -> tuple[int, int, int]:
    m = SEMVER.match(v)
    if not m:
        raise ValueError(f"not a semantic version: {v!r}")
    return tuple(int(x) for x in m.groups())  # type: ignore[return-value]


def _import(dotted: str) -> type[BaseModel]:
    module, _, name = dotted.rpartition(".")
    return getattr(importlib.import_module(module), name)


@dataclass
class PromptVersion:
    id: str
    version: str
    status: str
    spec: dict[str, Any]
    path: Path

    @property
    def input_model(self) -> type[BaseModel]:
        return _import(self.spec["input_schema"])

    @property
    def output_model(self) -> type[BaseModel]:
        return _import(self.spec["output_schema"])


@dataclass
class RenderedPrompt:
    id: str
    version: str
    model: str | None
    messages: list[dict[str, str]]
    params: dict[str, Any]
    variant: dict[str, Any]
    output_model: type[BaseModel]
    prompt_hash: str
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return "\n\n".join(m["content"] for m in self.messages)


class PromptRegistry:
    def __init__(self, prompts_dir: str | Path = PROMPTS_DIR) -> None:
        self.dir = Path(prompts_dir)
        self.env = Environment(loader=FileSystemLoader(str(self.dir)), undefined=StrictUndefined,
                               trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=False)
        self.env.filters["tojson"] = lambda v: json.dumps(v, ensure_ascii=False)
        self._store: dict[str, dict[str, PromptVersion]] = {}
        self.reload()

    # ------------------------------------------------------------------ loading
    def reload(self) -> None:
        self._store.clear()
        for path in sorted(self.dir.glob("*/*.yaml")):
            if path.parent.name.startswith("_"):
                continue
            spec = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            missing = [k for k in REQUIRED_KEYS if k not in spec]
            if missing:
                raise ValueError(f"{path}: missing required keys {missing}")
            if path.stem != str(spec["version"]) or path.parent.name != spec["id"]:
                raise ValueError(f"{path}: file name must be <id>/<version>.yaml matching its content")
            _semver(str(spec["version"]))
            pv = PromptVersion(spec["id"], str(spec["version"]), spec.get("status", "active"), spec, path)
            self._store.setdefault(pv.id, {})[pv.version] = pv

    # ------------------------------------------------------------------ queries
    def list(self) -> list[dict[str, Any]]:
        rows = []
        for pid, versions in sorted(self._store.items()):
            for ver in sorted(versions, key=_semver):
                s = versions[ver].spec
                rows.append({"id": pid, "version": ver, "status": versions[ver].status, "task_type": s["task_type"],
                             "owner": s["owner"], "models": sorted(s["model_variants"])})
        return rows

    def versions(self, prompt_id: str) -> list[str]:
        if prompt_id not in self._store:
            raise KeyError(f"unknown prompt id {prompt_id!r}; known: {sorted(self._store)}")
        return sorted(self._store[prompt_id], key=_semver)

    def resolve_version(self, prompt_id: str, version: str = "latest") -> str:
        """Accepts 'latest' (highest non-deprecated), an exact '1.1.0', '^1.0' (same major) or '~1.1' (same minor)."""
        vers = self.versions(prompt_id)
        if version == "latest":
            live = [v for v in vers if self._store[prompt_id][v].status == "active"] or vers
            return live[-1]
        if version in self._store[prompt_id]:
            return version
        m = re.match(r"^([\^~])(\d+)\.(\d+)(?:\.(\d+))?$", version)
        if not m:
            raise KeyError(f"{prompt_id}@{version} not found; available: {vers}")
        op, major, minor, patch = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4) or 0)
        floor = (major, minor, patch)
        ok = [v for v in vers if _semver(v) >= floor and _semver(v)[0] == major
              and (op == "^" or _semver(v)[1] == minor)]
        if not ok:
            raise KeyError(f"no version of {prompt_id} satisfies {version}; available: {vers}")
        return ok[-1]

    def get(self, prompt_id: str, version: str = "latest", model: str | None = None) -> PromptVersion:
        return self._store[prompt_id][self.resolve_version(prompt_id, version)]

    def resolve_params(self, pv: PromptVersion, model: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
        """default_params overlaid with the model variant; non-generation keys stay in `variant`."""
        params = dict(pv.spec["default_params"])
        variant: dict[str, Any] = {}
        if model:
            if model not in pv.spec["model_variants"]:
                raise KeyError(f"{pv.id}@{pv.version} has no variant for model {model!r}; "
                               f"declared: {sorted(pv.spec['model_variants'])}")
            for k, v in (pv.spec["model_variants"][model] or {}).items():
                (params if k in GENERATION_PARAMS else variant)[k] = v
        return params, variant

    # ------------------------------------------------------------------ rendering
    def render(self, prompt_id: str, variables: dict[str, Any] | BaseModel, version: str = "latest",
               model: str | None = None, *, input_placeholder: str | None = None) -> RenderedPrompt:
        pv = self.get(prompt_id, version)
        params, variant = self.resolve_params(pv, model)
        if input_placeholder is None:
            data = pv.input_model.model_validate(variables)  # typed variables: reject bad input before templating
            input_json = data.model_dump_json(indent=1, exclude_none=False)
        else:
            input_json = input_placeholder  # used by token_count.py to measure the static prompt
        ctx: dict[str, Any] = {
            "output_json_schema": json.dumps(pv.output_model.model_json_schema(), separators=(",", ":")),
            "few_shots": pv.spec.get("few_shot_examples", []),
            "input_json": input_json,
            "model": model,
        }
        parts = {k: self.env.from_string(pv.spec.get(k, "")).render(**ctx).strip() for k in PROMPT_PARTS}
        user = self.env.from_string(pv.spec["template"]).render(**ctx, **parts).strip()
        system = parts["system_prompt"]
        if variant.get("system_suffix"):
            system = f"{system}\n{variant['system_suffix']}"
        static = system + "\n" + self.env.from_string(pv.spec["template"]).render(
            **{**ctx, "input_json": ""}, **parts)
        return RenderedPrompt(
            id=pv.id, version=pv.version, model=model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            params=params, variant=variant, output_model=pv.output_model,
            prompt_hash=hashlib.sha256(static.encode()).hexdigest()[:12],
            meta={"owner": pv.spec["owner"], "task_type": pv.spec["task_type"], "path": str(pv.path)},
        )

    # ------------------------------------------------------------------ lint
    def lint(self) -> list[str]:
        """Checks every few-shot example against the prompt's own input/output schema."""
        problems = []
        for pid in self._store:
            for ver, pv in self._store[pid].items():
                for i, ex in enumerate(pv.spec.get("few_shot_examples", []), 1):
                    for kind, model in (("input", pv.input_model), ("output", pv.output_model)):
                        try:
                            model.model_validate(ex[kind])
                        except Exception as e:  # noqa: BLE001
                            problems.append(f"{pid}@{ver} example {i} {kind}: {e}")
                for m in pv.spec["model_variants"]:
                    self.resolve_params(pv, m)
        return problems


def _cli() -> None:
    ap = argparse.ArgumentParser(description="Inspect the prompt registry")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    sub.add_parser("lint")
    s = sub.add_parser("show")
    s.add_argument("prompt_id")
    s.add_argument("--version", default="latest")
    s.add_argument("--model")
    a = ap.parse_args()
    reg = PromptRegistry()
    if a.cmd == "list":
        for r in reg.list():
            print(f"{r['id']:28} {r['version']:7} {r['status']:10} {r['task_type']:15} {', '.join(r['models'])}")
    elif a.cmd == "lint":
        probs = reg.lint()
        print("\n".join(probs) or "registry OK: all few-shot examples validate against their schemas")
        raise SystemExit(1 if probs else 0)
    else:
        p = reg.render(a.prompt_id, {}, a.version, a.model, input_placeholder="<CASE INPUT JSON>")
        print(json.dumps({"id": p.id, "version": p.version, "params": p.params, "variant": p.variant,
                          "hash": p.prompt_hash}, indent=1))
        print(p.text)


if __name__ == "__main__":
    _cli()

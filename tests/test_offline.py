"""Offline checks (no model calls): golden set, schemas, registry and the scoring path.

    pytest -q
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval import evaluate as E  # noqa: E402
from eval.llm_client import LLMResult  # noqa: E402
from registry import PromptRegistry  # noqa: E402

CASES = [json.loads(x) for x in (ROOT / "data" / "golden_set.jsonl").read_text().splitlines() if x.strip()]


def test_golden_set_shape():
    assert len(CASES) >= 20
    assert sum(c["is_edge_or_adversarial"] for c in CASES) >= 4
    rules = {v["rule_id"] for c in CASES for v in c["expected"]["validation"]["violations"]}
    assert rules == {f"KYC-R{i:02d}" for i in range(1, 13)}, rules


def test_registry_has_four_prompts_and_two_classifier_versions():
    reg = PromptRegistry()
    ids = {r["id"] for r in reg.list()}
    assert set(E.STAGES) <= ids
    assert {r["version"] for r in reg.list() if r["id"] == "kyc_risk_classifier"} >= {"1.0.0", "1.1.0"}


class _Gold:
    def __init__(self, stage, case, wrap=False):
        self.g, self.wrap = case["expected"][E.GOLD_KEY[stage]], wrap

    def chat(self, *a, **k):
        t = json.dumps(self.g)
        return LLMResult("```json\n" + t + "\n```" if self.wrap else t, "", 1, 1, 0.0, {})


def test_gold_outputs_score_perfectly_and_fences_are_repaired_not_first_pass():
    reg = PromptRegistry()
    for stage in E.STAGES:
        for c in CASES:
            r = E.run_case(stage, c, reg, _Gold(stage, c), reg.resolve_version(stage, "latest"), "gpt-oss-20b")
            assert r["correct"] and r["first_pass"]["valid"], (stage, c["case_id"], r["score"])
        c = CASES[0]
        r = E.run_case(stage, c, reg, _Gold(stage, c, wrap=True), reg.resolve_version(stage, "latest"), "qwen3-8b")
        assert not r["first_pass"]["valid"] and r["final_valid"] and r["repair"]["method"] == "salvage_json"


def test_local_stand_in_config_reuses_prompt_variant_and_skips_thinking():
    import yaml
    from eval.llm_client import OllamaClient

    cfg = yaml.safe_load((ROOT / "models" / "config.local.yaml").read_text(encoding="utf-8"))
    assert cfg["judge"]["model"] in cfg["models"]
    reg = PromptRegistry()
    for name, spec in cfg["models"].items():
        assert spec.get("provider_kind", cfg["provider_defaults"]["provider_kind"]) == "ollama"
        client = OllamaClient(name, cfg)

        class _Stub(_Gold):  # gold answers, but carrying the stand-in's spec like a real client
            spec = client.spec

        for stage in E.STAGES:  # a stand-in has no variant of its own; run_case must use `variants_from`
            c = CASES[0]
            r = E.run_case(stage, c, reg, _Stub(stage, c), reg.resolve_version(stage, "latest"), name)
            assert r["correct"] and r["model"] == name, (name, stage)
        assert spec.get("supports_thinking") is False


def test_resume_keeps_finished_cases_and_reruns_transport_errors(tmp_path, monkeypatch):
    import yaml

    cfg = yaml.safe_load((ROOT / "models" / "config.local.yaml").read_text(encoding="utf-8"))
    name, stage, reg = next(iter(cfg["models"])), "kyc_risk_classifier", PromptRegistry()
    cases = CASES[:3]
    calls: list[str] = []

    class _Client:
        spec = cfg["models"][name]

        def chat(self, messages, params, variant, schema):
            case = next(c for c in cases if c["input"]["case_ref"] in json.dumps(messages))
            calls.append(case["case_id"])
            if case is cases[1] and len(calls) == 2:  # the first attempt at case 2 hits a dropped connection
                raise ConnectionResetError(10054, "reset")
            return _Gold(stage, case).chat(messages, params, variant, schema)

    monkeypatch.setattr(E, "make_client", lambda m, c: _Client())
    s1 = E.evaluate(name, stage, "latest", cases, reg, cfg, tmp_path)
    assert s1["n"] == 3 and calls == [c["case_id"] for c in cases]
    calls.clear()
    s2 = E.evaluate(name, stage, "latest", cases, reg, cfg, tmp_path, resume=True)
    assert calls == [cases[1]["case_id"]]  # only the errored case is run again
    rows = [json.loads(x) for x in next(tmp_path.glob("*.jsonl")).read_text(encoding="utf-8").splitlines()]
    assert [r["case_id"] for r in rows] == [c["case_id"] for c in cases] and all(r["correct"] for r in rows)
    assert s2["n"] == 3

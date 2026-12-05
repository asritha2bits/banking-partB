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

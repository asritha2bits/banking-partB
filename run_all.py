"""One command to reproduce every reported number into a single run folder.

    python run_all.py                      # full suite (about 400 model calls)
    python run_all.py --limit 2            # smoke test: 2 cases per prompt x model
    python run_all.py --run-id final       # fixed folder name -> eval/results/final/

Steps:
 1. record the hosts / quantisation / prices OpenRouter offers   (models/check_endpoints.py)
 2. all 4 prompts (latest versions) x all 3 models x 24 cases       (evaluate.py)
 3. kyc_risk_classifier v1.0.0 x all 3 models                       (for the v1.0.0 vs v1.1.0 comparison)
 4. untethered end-to-end pipeline per model                        (pipeline.py; skip with --no-pipeline)
 5. LLM judge on the review notes, only if eval/results/judge_calibration_report.json passed its gate
 6. analysis tables                                                 (eval/report_tables.py)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable


def sh(*args: str, check: bool = True) -> int:
    print(f"\n$ {' '.join(args)}", flush=True)
    rc = subprocess.run([PY, *args], cwd=ROOT).returncode
    if check and rc != 0:
        raise SystemExit(f"step failed (exit {rc}): {' '.join(args)}")
    return rc


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-id", default="")
    ap.add_argument("--models", default="all", help="comma list or 'all'")
    ap.add_argument("--limit", type=int, default=0, help="cases per prompt x model (0 = all 24)")
    ap.add_argument("--no-pipeline", action="store_true")
    ap.add_argument("--skip-endpoints", action="store_true")
    ap.add_argument("--resume", action="store_true",
                    help="continue an interrupted --run-id: finished cases are kept, the rest are run")
    a = ap.parse_args()
    run_id = a.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = ROOT / "eval" / "results" / run_id
    lim = (["--limit", str(a.limit)] if a.limit else []) + (["--resume"] if a.resume else [])

    if not a.skip_endpoints:
        sh("models/check_endpoints.py", check=False)  # informational; a failure must not block the run
    sh("evaluate.py", "--model", a.models, "--prompt", "all", "--prompt-version", "latest", "--run-id", run_id, *lim)
    sh("evaluate.py", "--model", a.models, "--prompt", "kyc_risk_classifier", "--prompt-version", "1.0.0",
       "--run-id", run_id, *lim)
    if not a.no_pipeline:
        sys.path.insert(0, str(ROOT))
        from eval.llm_client import load_config
        models = list(load_config()["models"]) if a.models == "all" else a.models.split(",")
        cases = []
        if a.limit:
            gold = [json.loads(x) for x in (ROOT / "data" / "golden_set.jsonl").read_text().splitlines() if x]
            cases = ["--cases", ",".join(c["case_id"] for c in gold[: a.limit])]
        for m in models:
            sh("pipeline.py", "--model", m, "--run-id", run_id, *cases, check=False)
    calib = ROOT / "eval" / "results" / "judge_calibration_report.json"
    if calib.exists() and json.loads(calib.read_text()).get("gate_passed"):
        sh("eval/judge.py", "score", "--run", str(run_dir))
    else:
        print("\n[judge] skipped: no passed calibration yet. Score eval/judge_calibration.jsonl yourself, run "
              "`python eval/judge.py calibrate`, then `python eval/judge.py score --run " + str(run_dir) + "`.")
    sh("eval/report_tables.py", "--run", str(run_dir))
    print(f"\nall results in {run_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

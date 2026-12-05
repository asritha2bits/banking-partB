"""Records which upstream hosts OpenRouter can route each configured model to, with their quantisation,
price and support for structured output. Run it just before an evaluation so the report can state
the quantisation and price actually in effect (assignment constraint 15).

    python models/check_endpoints.py          # prints a table, writes eval/results/endpoints.json
"""
from __future__ import annotations

import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.llm_client import load_config  # noqa: E402


def main() -> None:
    cfg = load_config()
    base = cfg["provider_defaults"]["base_url"].rstrip("/")
    out = {"checked_utc": datetime.now(timezone.utc).isoformat(), "models": {}}
    for name, spec in cfg["models"].items():
        mid = spec.get("api_model")
        if not mid:
            continue
        with urllib.request.urlopen(f"{base}/models/{mid}/endpoints", timeout=30) as r:
            data = json.loads(r.read()).get("data", {})
        eps = []
        for e in data.get("endpoints", []):
            sp = set(e.get("supported_parameters") or [])
            eps.append({
                "host": e.get("provider_name"), "quantisation": e.get("quantization") or "unknown",
                "usd_per_1m_in": round(float(e.get("pricing", {}).get("prompt", 0)) * 1e6, 4),
                "usd_per_1m_out": round(float(e.get("pricing", {}).get("completion", 0)) * 1e6, 4),
                "context": e.get("context_length"), "structured_outputs": "structured_outputs" in sp
                or "response_format" in sp, "reasoning": "reasoning" in sp, "seed": "seed" in sp,
            })
        out["models"][name] = {"api_model": mid, "endpoints": eps}
        print(f"\n{name}  ({mid})")
        print(f"  {'host':22} {'quant':10} {'$/1M in':>8} {'$/1M out':>9}  json  reason seed")
        for e in eps:
            print(f"  {e['host'] or '?':22} {e['quantisation']:10} {e['usd_per_1m_in']:>8} {e['usd_per_1m_out']:>9}"
                  f"  {'y' if e['structured_outputs'] else '-':4}  {'y' if e['reasoning'] else '-':6} "
                  f"{'y' if e['seed'] else '-'}")
    dest = ROOT / "eval" / "results" / "endpoints.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=1))
    print(f"\nwrote {dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

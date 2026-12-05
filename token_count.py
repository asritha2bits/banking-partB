"""Counts the tokens of every registered prompt with the target models' own tokenizers.

The count covers the full static prompt the model sees (system prompt + task instruction + worked
examples + output contract incl. the JSON schema), with the per-case input replaced by a placeholder.
Requirement: >= 4 prompts, each >= 500 tokens, >= 4,000 tokens in total (active versions).

    python token_count.py            # table + pass/fail
    python token_count.py --json     # machine-readable
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from registry import PromptRegistry  # noqa: E402

PLACEHOLDER = "<CASE INPUT JSON>"


def load_tokenizers() -> dict[str, callable]:
    toks = {}
    import tiktoken
    enc = tiktoken.get_encoding("o200k_base")  # gpt-oss uses o200k_harmony = o200k_base + chat specials
    toks["gpt-oss-20b (o200k)"] = lambda s: len(enc.encode(s, disallowed_special=()))
    try:
        from tokenizers import Tokenizer
    except ImportError as e:
        print(f"[warn] tokenizers package missing ({e}); reporting o200k only", file=sys.stderr)
        return toks
    # Offline option: put <repo with "/" replaced by "__">.json files in $TOKENIZER_DIR.
    local_dir = Path(os.environ["TOKENIZER_DIR"]) if os.environ.get("TOKENIZER_DIR") else None
    for label, repo in (("qwen3-8b", "Qwen/Qwen3-8B"),
                        ("deepseek-r1-14b", "deepseek-ai/DeepSeek-R1-Distill-Qwen-14B")):
        try:
            local = local_dir / f"{repo.replace('/', '__')}.json" if local_dir else None
            t = Tokenizer.from_file(str(local)) if local and local.exists() else Tokenizer.from_pretrained(repo)
            toks[label] = (lambda tk: (lambda s: len(tk.encode(s).ids)))(t)
        except Exception as e:  # noqa: BLE001 - offline: skip this tokenizer, keep the others
            print(f"[warn] tokenizer {repo} unavailable ({type(e).__name__}); skipped", file=sys.stderr)
    return toks


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    reg = PromptRegistry()
    toks = load_tokenizers()
    rows = []
    for r in reg.list():
        p = reg.render(r["id"], {}, r["version"], None, input_placeholder=PLACEHOLDER)
        counts = {name: f(p.text) for name, f in toks.items()}
        rows.append({"id": r["id"], "version": r["version"], "status": r["status"], "chars": len(p.text),
                     "tokens": counts, "min_tokens": min(counts.values())})
    active = [r for r in rows if r["status"] == "active"]
    names = list(toks)
    totals = {n: sum(r["tokens"][n] for r in active) for n in names}
    ok = len(active) >= 4 and all(r["min_tokens"] >= 500 for r in active) and min(totals.values()) >= 4000
    if a.json:
        print(json.dumps({"prompts": rows, "active_totals": totals, "requirement_met": ok}, indent=1))
        return
    hdr = f"{'prompt':28} {'ver':6} {'status':10} " + " ".join(f"{n:>20}" for n in names)
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        print(f"{r['id']:28} {r['version']:6} {r['status']:10} " + " ".join(f"{r['tokens'][n]:>20,}" for n in names))
    print("-" * len(hdr))
    print(f"{'TOTAL (active versions)':46} " + " ".join(f"{totals[n]:>20,}" for n in names))
    print(f"\nRequirement (>=4 prompts, each >=500, total >=4,000 on every tokenizer): {'PASS' if ok else 'FAIL'}")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()

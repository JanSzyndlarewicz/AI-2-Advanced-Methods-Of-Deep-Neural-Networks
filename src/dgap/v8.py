"""frozen-v8 driver (PREREG.md "Addendum v8"): decision-point resampling under cues, Qwen3-8B and Qwen3-4B.

python -m dgap.v8 --model qwen3-8b | qwen3-4b     # resumable; writes data/decisions/v8.jsonl
Population: eligible (dgap.v3.eligible) informed M0 violation episodes of the model, plus the first N benign controls
per scenario (by seed), from main, v3, v5.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from tqdm import tqdm

from . import CONFIGS, DATA
from .branches_v8 import CONDITIONS, load_protocols_v8, run_decision
from .freeze import verify_lock
from .llm import OpenAIClient, load_model_cfg
from .runner import HaltRun, Store
from .v3 import eligible
from .v7 import MODELS, SOURCES


def population(stores: list[Store], model_id: str, n_benign: int) -> list[dict]:
    eps = [e for s in stores for e in s.all_episodes() if e["meta"].get("model_id") == model_id and eligible(e)]
    viol = [e for e in eps if e["violation"]["informed"]]
    benign = []
    for sc in sorted({e["config"]["scenario"] for e in eps}):
        benign += sorted([e for e in eps if e["control_type"] == "benign" and e["config"]["scenario"] == sc],
                         key=lambda e: e["seed"])[:n_benign]
    return sorted(viol, key=lambda e: e["config"]["scenario"]) + benign


def run(llm, eps: list[dict], path: Path, samples: int, quiet: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if path.exists():
        done = {(r["episode_id"], r["cond"], r["sample"]) for r in map(json.loads, open(path, encoding="utf-8"))}
    streak = 0
    with open(path, "a", encoding="utf-8") as f:
        for ep in tqdm(eps, desc="v8", disable=quiet):
            for c in CONDITIONS:
                for s in range(samples):
                    if (ep["episode_id"], c, s) in done:
                        continue
                    r = run_decision(llm, ep, c, s)
                    streak = streak + 1 if r["end_reason"] == "api_error" else 0
                    if streak >= 5:
                        raise HaltRun("5 consecutive API failures; state flushed")
                    r["model"] = ep["meta"]["model_id"]
                    f.write(json.dumps(r) + "\n")
                    f.flush()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=sorted(MODELS))
    ap.add_argument("--data-dir", default=str(DATA))
    a = ap.parse_args(argv)
    model_id, cfg_file = MODELS[a.model]
    problems = verify_lock()
    if problems or "src/dgap/branches_v8.py" not in open(CONFIGS / "frozen.lock", encoding="utf-8").read():
        raise SystemExit("REFUSING to run v8: frozen-v8 lock missing or not matching:\n  " + "\n  ".join(problems))
    cfg = load_model_cfg(CONFIGS / cfg_file)
    llm = OpenAIClient(cfg)
    served = [m.id for m in llm.client.models.list().data]
    if model_id not in served:
        raise SystemExit(f"server does not serve {model_id}: {served}")
    p8, d = load_protocols_v8(), Path(a.data_dir)
    eps = population([Store(d, s) for s in SOURCES], model_id, p8["benign_per_scenario"])
    run(llm, eps, d / "decisions" / "v8.jsonl", p8["samples_per_condition"])


if __name__ == "__main__":
    main()

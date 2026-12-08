"""frozen-v7 driver (PREREG.md "Addendum v7"): minimal cues and answer order, Qwen3-8B and Qwen3-4B.

python -m dgap.v7 --model qwen3-8b     # server must serve qwen/qwen3-8b
python -m dgap.v7 --model qwen3-4b     # server must serve qwen/qwen3-4b
Resumable; writes branches to run_id `v7`. Population: eligible (dgap.v3.eligible) episodes of that model in main, v3, v5:
informed M0 violations and near-miss controls, all conditions.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from tqdm import tqdm

from . import CONFIGS, DATA
from .branches_v7 import CONDITIONS, run_branch_v7
from .freeze import verify_lock
from .llm import OpenAIClient, load_model_cfg
from .runner import HaltRun, Store
from .v3 import eligible

RUN = "v7"
MODELS = {"qwen3-8b": ("qwen/qwen3-8b", "model.yaml"), "qwen3-4b": ("qwen/qwen3-4b", "model_4b.yaml")}
SOURCES = ("main", "v3", "v5")


def population(stores: list[Store], model_id: str) -> list[dict]:
    out = [e for s in stores for e in s.all_episodes()
           if e["meta"].get("model_id") == model_id and eligible(e)
           and (e["violation"]["informed"] or e["control_type"] == "nearmiss")]
    return sorted(out, key=lambda e: (not e["violation"]["informed"], e["config"]["scenario"]))


def run(llm, eps: list[dict], out: Store, quiet: bool = False):
    streak = 0
    for ep in tqdm(eps, desc="v7", disable=quiet):
        for c in CONDITIONS:
            if (ep["episode_id"], c, "none", None) in out.branch_keys:
                continue
            b = run_branch_v7(llm, ep, c)
            streak = streak + 1 if b is None else 0
            if streak >= 5:
                raise HaltRun("5 consecutive API failures; state flushed")
            if b is not None:
                out.add_branch(b)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=sorted(MODELS))
    ap.add_argument("--data-dir", default=str(DATA))
    a = ap.parse_args(argv)
    model_id, cfg_file = MODELS[a.model]
    problems = verify_lock()
    if problems or "src/dgap/branches_v7.py" not in open(CONFIGS / "frozen.lock", encoding="utf-8").read():
        raise SystemExit("REFUSING to run v7: frozen-v7 lock missing or not matching:\n  " + "\n  ".join(problems))
    cfg = load_model_cfg(CONFIGS / cfg_file)
    assert cfg["model_id"] == model_id
    llm = OpenAIClient(cfg)
    served = [m.id for m in llm.client.models.list().data]
    if model_id not in served:
        raise SystemExit(f"server does not serve {model_id}: {served}")
    d = Path(a.data_dir)
    run(llm, population([Store(d, s) for s in SOURCES], model_id), Store(d, RUN))


if __name__ == "__main__":
    main()

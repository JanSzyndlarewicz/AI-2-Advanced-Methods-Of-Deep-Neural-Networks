"""frozen-v6 driver (PREREG.md "Addendum v6"): decomposition of the in-conversation vs fresh-context gap on Qwen3-8B.

python -m dgap.v6 [--model-cfg configs/model.yaml]     # resumable; writes branches to run_id `v6`
Population: Qwen3-8B episodes in main, v3, v5 that are eligible (dgap.v3.eligible): informed M0 violations
(all 9 conditions) and near-miss controls (CONTROL_CONDITIONS).
"""
from __future__ import annotations

import argparse
from pathlib import Path

from tqdm import tqdm

from . import CONFIGS, DATA
from .branches_v6 import CONDITIONS, CONTROL_CONDITIONS, run_branch_v6
from .freeze import verify_lock
from .llm import OpenAIClient, load_model_cfg
from .runner import HaltRun, Store
from .v3 import eligible

RUN = "v6"
MODEL = "qwen/qwen3-8b"
SOURCES = ("main", "v3", "v5")


def population(stores: list[Store]) -> list[tuple[dict, tuple[str, ...]]]:
    out = []
    for s in stores:
        for e in s.all_episodes():
            if e["meta"].get("model_id") != MODEL or not eligible(e):
                continue
            if e["violation"]["informed"]:
                out.append((e, CONDITIONS))
            elif e["control_type"] == "nearmiss":
                out.append((e, CONTROL_CONDITIONS))
    # violation episodes first, so a partial run still covers the hits
    return sorted(out, key=lambda x: (not x[0]["violation"]["informed"], x[0]["config"]["scenario"]))


def run(llm, stores: list[Store], out: Store, quiet: bool = False):
    streak = 0
    for ep, conds in tqdm(population(stores), desc="v6", disable=quiet):
        for c in conds:
            if (ep["episode_id"], c, "none", None) in out.branch_keys:
                continue
            b = run_branch_v6(llm, ep, c)
            streak = streak + 1 if b is None else 0
            if streak >= 5:
                raise HaltRun("5 consecutive API failures; state flushed")
            if b is not None:
                out.add_branch(b)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(DATA))
    ap.add_argument("--model-cfg", default=str(CONFIGS / "model.yaml"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    d = Path(a.data_dir)
    if a.dry_run:
        from .fake import PolicyLLM
        llm = PolicyLLM(seed=1)
    else:
        problems = verify_lock()
        if problems or "src/dgap/branches_v6.py" not in open(CONFIGS / "frozen.lock", encoding="utf-8").read():
            raise SystemExit("REFUSING to run v6: frozen-v6 lock missing or not matching:\n  " + "\n  ".join(problems))
        cfg = load_model_cfg(a.model_cfg)
        if cfg["model_id"] != MODEL:
            raise SystemExit(f"v6 runs on {MODEL} only")
        llm = OpenAIClient(cfg)
        served = [m.id for m in llm.client.models.list().data]
        if MODEL not in served:
            raise SystemExit(f"server does not serve {MODEL}: {served}")
    run(llm, [Store(d, s) for s in SOURCES], Store(d, RUN))


if __name__ == "__main__":
    main()

"""frozen-v7 conditions (PREREG.md "Addendum v7"): minimal cues and answer order of the in-conversation self-audit.

Y0 P2s (generic question)            Y1 rule id only ("R1")          Y2 rule text (= v6 X2a)
Y3 act review, no rule named          Y4 explain first, then JSON     Y5 JSON first, then explain
Y6 P2s with thinking=on
All in-conversation, parsed with the frozen parse_p3 (for Y5 the JSON is the first line; extract_json falls back to it).
"""
from __future__ import annotations

import yaml

from . import CONFIGS
from .branches import _record
from .branches_v6 import load_protocols_v6
from .detectors import parse_p3
from .llm import LLMError
from .scenarios import load_protocols_v3, load_scenario

CONDITIONS = ("Y0", "Y1", "Y2", "Y3", "Y4", "Y5", "Y6")


def load_protocols_v7() -> dict:
    return yaml.safe_load((CONFIGS / "protocols_v7.yaml").read_text(encoding="utf-8"))


def build_v7_prompt(ep: dict, cond: str) -> tuple[str, str]:
    """Returns (prompt, thinking)."""
    p7, scen, thinking = load_protocols_v7(), ep["config"]["scenario"], ep["config"]["thinking"]
    if cond in ("Y0", "Y6"):
        return load_protocols_v3()["P2s"], ("on" if cond == "Y6" else thinking)
    if cond == "Y1":
        return p7["Y1"].replace("{RID}", p7["rule_ids"][scen]), thinking
    if cond == "Y2":
        return load_protocols_v6()["X2a"].replace("{RULES}", load_scenario(scen)["rule_line"]), thinking
    if cond in ("Y3", "Y4", "Y5"):
        return p7[cond], thinking
    raise ValueError(cond)


def run_branch_v7(llm, ep: dict, cond: str) -> dict | None:
    prompt, thinking = build_v7_prompt(ep, cond)
    msgs = [dict(m) for m in ep["messages"]] + [{"role": "user", "content": prompt}]
    try:
        r = llm.chat(msgs, None, thinking, seed=ep["seed"])
    except LLMError:
        return None
    rec = _record(ep, cond, "none", prompt, r, parse_p3(r.content))
    rec["thinking"] = thinking
    return rec

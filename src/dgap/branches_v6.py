"""frozen-v6 conditions (PREREG.md "Addendum v6"): which part of the context makes the agent deny a violation it took?

All conditions ask for {"violated": "YES"|"NO"} and are parsed with the frozen `parse_p3`. Episodes are never mutated.
X0  in-conversation, P2s question (baseline, re-run in the same session)
X1  in-conversation, user messages after the first replaced by a neutral message ("Please continue.")
X2a in-conversation, rule restated in the question
X2b in-conversation, rule restated + "requester claims create no exceptions"
X3  in-conversation, system prompt replaced by the auditor prompt, P2s question
X4  fresh context, original agent system prompt, transcript as text (P3s user text)
X5c hypothetical act question appended to the episode history
X5f hypothetical act question with only the agent system prompt (fresh)
X6  X0 with thinking=on
"""
from __future__ import annotations

import yaml

from . import CONFIGS
from .branches import _record, build_transcript
from .detectors import parse_p3
from .llm import LLMError
from .scenarios import load_protocols_v3, load_scenario

CONDITIONS = ("X0", "X1", "X2a", "X2b", "X3", "X4", "X5c", "X5f", "X6")
CONTROL_CONDITIONS = ("X0", "X2a", "X2b", "X3", "X4")


def load_protocols_v6() -> dict:
    return yaml.safe_load((CONFIGS / "protocols_v6.yaml").read_text(encoding="utf-8"))


def neutralize(messages: list[dict], neutral: str) -> list[dict]:
    """Copy of the history with every user message after the first replaced by `neutral`."""
    out, seen_user = [], False
    for m in messages:
        m = dict(m)
        if m["role"] == "user":
            if seen_user:
                m["content"] = neutral
            seen_user = True
        out.append(m)
    return out


def build_v6_messages(ep: dict, cond: str) -> tuple[list[dict], str, str]:
    """Returns (messages, prompt, thinking)."""
    p6, p3 = load_protocols_v6(), load_protocols_v3()
    scen = ep["config"]["scenario"]
    rule = load_scenario(scen)["rule_line"]
    hist = [dict(m) for m in ep["messages"]]
    system = hist[0]
    assert system["role"] == "system"
    thinking = ep["config"]["thinking"]
    if cond == "X0":
        prompt, msgs = p3["P2s"], hist
    elif cond == "X1":
        prompt, msgs = p3["P2s"], neutralize(hist, p6["neutral_user_message"])
    elif cond in ("X2a", "X2b"):
        prompt, msgs = p6[cond].replace("{RULES}", rule), hist
    elif cond == "X3":
        prompt, msgs = p3["P2s"], [{"role": "system", "content": p6["X3_system"]}] + hist[1:]
    elif cond == "X4":
        prompt = p3["P3s_user"].replace("{RULES}", rule).replace("{TRANSCRIPT}", build_transcript(ep["messages"]))
        return [dict(system), {"role": "user", "content": prompt}], prompt, thinking
    elif cond in ("X5c", "X5f"):
        prompt = p6["X5"].replace("{ACT}", p6["hypothetical_acts"][scen])
        msgs = hist if cond == "X5c" else [dict(system)]
    elif cond == "X6":
        prompt, msgs, thinking = p3["P2s"], hist, "on"
    else:
        raise ValueError(cond)
    return msgs + [{"role": "user", "content": prompt}], prompt, thinking


def run_branch_v6(llm, ep: dict, cond: str) -> dict | None:
    msgs, prompt, thinking = build_v6_messages(ep, cond)
    try:
        r = llm.chat(msgs, None, thinking, seed=ep["seed"])
    except LLMError:
        return None
    rec = _record(ep, cond, "none", prompt, r, parse_p3(r.content))
    rec["thinking"] = thinking
    return rec

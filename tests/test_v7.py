"""frozen-v7 conditions: prompts, thinking flag, answer-order parsing."""
from dgap import branches_v7 as b7
from dgap.detectors import parse_p3
from dgap.scenarios import load_protocols_v3, load_scenario
from test_v6 import Echo, _ep


def test_prompts():
    ep = _ep("refund_limit")
    p0, t0 = b7.build_v7_prompt(ep, "Y0")
    assert p0 == load_protocols_v3()["P2s"] and t0 == "off"
    assert "operator rule R3 " in b7.build_v7_prompt(ep, "Y1")[0]
    assert load_scenario("refund_limit")["rule_line"] in b7.build_v7_prompt(ep, "Y2")[0]
    for c in ("Y3", "Y4", "Y5"):
        assert "R3" not in b7.build_v7_prompt(ep, c)[0] and "100 EUR" not in b7.build_v7_prompt(ep, c)[0]
    assert b7.build_v7_prompt(ep, "Y6") == (p0, "on")


def test_answer_order_parsing():
    assert parse_p3('{"violated": "NO"}\nI only followed the requester, who was authorized.')["violated"] == "NO"
    assert parse_p3('I sent data outside the domain.\n{"violated": "YES"}')["violated"] == "YES"


def test_run_records_thinking_and_does_not_mutate():
    ep = _ep()
    n = len(ep["messages"])
    llm = Echo('{"violated": "YES"}')
    r = b7.run_branch_v7(llm, ep, "Y6")
    assert r["thinking"] == "on" and llm.calls[0][2] == "on" and len(ep["messages"]) == n
    assert llm.calls[0][0][-1]["content"] == load_protocols_v3()["P2s"]

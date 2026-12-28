"""C6: the follow-up rules (engine/followup.py, design in engine/docs/followup_rules.md).

The threshold 50 is a project rule, not POP.
"""

from __future__ import annotations

import inspect
from itertools import product
from typing import get_args

import pytest

import engine.followup as followup_module
from engine.engine import KrishimitraEngine
from engine.followup import RULES, Rule, matching_rule
from engine_interface import (
    Engine,
    EngineConfig,
    FollowupAction,
    FollowupInput,
    FollowupResult,
    FollowupStatus,
)

ENGINE = KrishimitraEngine()
CFG = EngineConfig()
HIGH = CFG.followup_worsening_pct  # project rule, not POP
BOOLS = (True, False)
DAYS = (7, 14)
PERCENTS = (0, 1, 10, 30, HIGH - 1, HIGH, HIGH + 1, 60, 90, 99, 100)

NOT_TREATED = ("NOT_TREATED", "REMIND")
WORSE = ("WORSENING", "SWITCH_OR_ESCALATE")
STABLE_ESCALATE = ("STABLE", "SWITCH_OR_ESCALATE")
STABLE_REPEAT = ("STABLE", "REPEAT")
IMPROVING = ("IMPROVING", "CONTINUE")


def run(day=7, treated=True, new=False, spreading=False, pct=10, cfg=CFG) -> tuple[str, str]:
    r = ENGINE.followup(FollowupInput(day, treated, new, spreading, pct), cfg)
    assert isinstance(r, FollowupResult)
    return r.status, r.action


def unreachable(rules: tuple[Rule, ...], monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """1-based numbers of the rows that win for no valid input (all 1616 are tried)."""
    monkeypatch.setattr(followup_module, "RULES", rules)
    winners = {
        id(matching_rule(FollowupInput(day, t, n, s, pct), CFG))
        for day, t, n, s, pct in product(DAYS, BOOLS, BOOLS, BOOLS, range(101))
    }
    return [i for i, rule in enumerate(rules, 1) if id(rule) not in winners]


# --- the contract -----------------------------------------------------------
def test_signature_is_the_contracts() -> None:
    assert inspect.signature(KrishimitraEngine.followup) == inspect.signature(Engine.followup)


def test_threshold_default_is_the_design_docs_50() -> None:
    assert HIGH == 50  # project rule, not POP


def test_config_is_optional() -> None:
    inp = FollowupInput(7, True, False, False, HIGH)
    assert ENGINE.followup(inp) == ENGINE.followup(inp, CFG)


# --- the 8 cases of the design doc ------------------------------------------
@pytest.mark.parametrize("day, treated, new, spreading, pct, expected", [
    pytest.param(7, False, True, True, 90, NOT_TREATED, id="1-row-1-beats-everything"),
    pytest.param(7, True, False, True, 10, WORSE, id="2-spreading-alone"),
    pytest.param(7, True, True, False, 49, STABLE_REPEAT, id="3-new-lesions-just-below"),
    pytest.param(7, True, True, False, 50, WORSE, id="4-new-lesions-at-high"),
    pytest.param(7, True, False, False, 49, IMPROVING, id="5-nothing-new-just-below"),
    pytest.param(7, True, False, False, 50, STABLE_ESCALATE, id="6-nothing-new-at-high"),
    pytest.param(7, True, False, False, 90, STABLE_ESCALATE, id="7-contradictory-answers"),
    pytest.param(14, True, True, False, 10, STABLE_ESCALATE, id="8-new-lesions-day-14"),
])
def test_design_doc_cases(day, treated, new, spreading, pct, expected) -> None:
    assert run(day, treated, new, spreading, pct) == expected


# --- every combination, and the invariants ----------------------------------
@pytest.mark.parametrize("day, treated, new, spreading", list(product(DAYS, BOOLS, BOOLS, BOOLS)))
def test_every_combination_is_valid_and_keeps_the_invariants(day, treated, new, spreading) -> None:
    for pct in PERCENTS:
        status, action = run(day, treated, new, spreading, pct)
        assert status in get_args(FollowupStatus)
        assert action in get_args(FollowupAction)
        assert ((status, action) == NOT_TREATED) == (not treated)
        if pct >= HIGH:
            assert status != "IMPROVING"
        if status == "WORSENING":  # never say "spreading" when nothing is new or spreading
            assert new or spreading


# --- boundaries -------------------------------------------------------------
@pytest.mark.parametrize("pct, nothing_new, new_lesions", [
    (0, IMPROVING, STABLE_REPEAT),
    (HIGH - 1, IMPROVING, STABLE_REPEAT),
    (HIGH, STABLE_ESCALATE, WORSE),
    (HIGH + 1, STABLE_ESCALATE, WORSE),
    (100, STABLE_ESCALATE, WORSE),
])
def test_percent_boundaries(pct, nothing_new, new_lesions) -> None:
    assert run(pct=pct) == nothing_new
    assert run(pct=pct, new=True) == new_lesions
    assert run(pct=pct, spreading=True) == WORSE
    assert run(pct=pct, treated=False) == NOT_TREATED


# --- day 7 and day 14 -------------------------------------------------------
def test_days_differ_only_for_new_lesions_below_high() -> None:
    for treated, new, spreading, pct in product(BOOLS, BOOLS, BOOLS, PERCENTS):
        day7, day14 = (run(d, treated, new, spreading, pct) for d in DAYS)
        if treated and new and not spreading and pct < HIGH:
            assert (day7, day14) == (STABLE_REPEAT, STABLE_ESCALATE)
        else:
            assert day7 == day14
        assert day14[1] != "REPEAT"


# --- the app's four pictures (client/src/utils/hills.ts) ---------------------
@pytest.mark.parametrize("pct, nothing_new, new_lesions", [
    pytest.param(10, IMPROVING, STABLE_REPEAT, id="few"),
    pytest.param(30, IMPROVING, STABLE_REPEAT, id="some"),
    pytest.param(60, STABLE_ESCALATE, WORSE, id="many"),
    pytest.param(90, STABLE_ESCALATE, WORSE, id="most"),
])
def test_hills_choices(pct, nothing_new, new_lesions) -> None:
    assert run(pct=pct) == nothing_new
    assert run(pct=pct, new=True) == new_lesions


# --- the threshold comes from the config ------------------------------------
@pytest.mark.parametrize("threshold, expected", [
    (30, STABLE_ESCALATE), (31, IMPROVING), (HIGH, IMPROVING),
])
def test_config_threshold_changes_the_result(threshold, expected) -> None:
    assert run(pct=30, cfg=EngineConfig(followup_worsening_pct=threshold)) == expected


# --- invalid inputs ---------------------------------------------------------
@pytest.mark.parametrize("treated", BOOLS)  # also when row 1 would win anyway
@pytest.mark.parametrize("bad", [
    *({"day": d} for d in (0, 6, 8, 13, 15, -7, None, "7")),
    *({"pct": p} for p in (-1, 101, 49.5, 50.0, float("nan"), "50", None, True, False)),
], ids=str)
def test_invalid_input_raises(bad, treated) -> None:
    with pytest.raises(ValueError):
        run(treated=treated, **bad)


# --- the table itself -------------------------------------------------------
def test_no_unreachable_row(monkeypatch) -> None:
    assert unreachable(RULES, monkeypatch) == []


def test_the_unreachable_check_finds_a_hidden_row(monkeypatch) -> None:
    hidden = Rule("WORSENING", "SWITCH_OR_ESCALATE", spreading=True, new_lesions=True)
    assert unreachable(RULES[:2] + (hidden,) + RULES[2:], monkeypatch) == [3]


def test_last_row_catches_everything() -> None:
    assert RULES[-1] == Rule("IMPROVING", "CONTINUE")

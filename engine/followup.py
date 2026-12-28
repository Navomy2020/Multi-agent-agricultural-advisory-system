"""C6: the follow-up rules.  Check-in answers -> status and action.

The rules are the table ``RULES`` below, checked top to bottom: the first row that
matches wins.  To change a rule, change its row.  Design and reasons:
engine/docs/followup_rules.md.

HIGH, the only threshold, is ``EngineConfig.followup_worsening_pct`` (default 50 in
docs/contracts/engine_interface.py): project rule, not POP.  The caller passes the config;
no number is stored here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import get_args

from engine_interface import (
    EngineConfig,
    FollowupAction,
    FollowupDay,
    FollowupInput,
    FollowupResult,
    FollowupStatus,
)

DAYS: tuple[int, ...] = get_args(FollowupDay)  # the contract's check-in days: 7 and 14


@dataclass(frozen=True)
class Rule:
    """One row.  A condition left at None is not looked at."""

    status: FollowupStatus
    action: FollowupAction
    treated: bool | None = None  # treatment_applied
    spreading: bool | None = None  # patch_spreading
    new_lesions: bool | None = None  # new_lesions_on_new_leaves
    high_pct: bool | None = None  # pct_hills_affected at or above HIGH (project rule, not POP)
    day: int | None = None

    def matches(self, facts: dict[str, bool | int]) -> bool:
        return all(getattr(self, name) in (None, value) for name, value in facts.items())


RULES: tuple[Rule, ...] = (
    Rule("NOT_TREATED", "REMIND", treated=False),
    Rule("WORSENING", "SWITCH_OR_ESCALATE", spreading=True),
    Rule("WORSENING", "SWITCH_OR_ESCALATE", new_lesions=True, high_pct=True),
    # Nothing new and no spreading, so not WORSENING; but too many hills for IMPROVING.
    Rule("STABLE", "SWITCH_OR_ESCALATE", new_lesions=False, high_pct=True),
    Rule("STABLE", "SWITCH_OR_ESCALATE", new_lesions=True, high_pct=False, day=14),
    Rule("STABLE", "REPEAT", new_lesions=True, high_pct=False, day=7),
    Rule("IMPROVING", "CONTINUE"),  # everything else
)


def check_input(inp: FollowupInput) -> None:
    """ValueError for a day other than 7 or 14, or a percent that is not a whole number 0-100."""
    pct = inp.pct_hills_affected
    if isinstance(pct, bool) or not isinstance(pct, int):
        raise ValueError(f"pct_hills_affected must be a whole number, got {pct!r}")
    if not 0 <= pct <= 100:
        raise ValueError(f"pct_hills_affected must be 0-100, got {pct}")
    if inp.day not in DAYS:
        raise ValueError(f"day must be 7 or 14, got {inp.day!r}")


def matching_rule(inp: FollowupInput, cfg: EngineConfig) -> Rule:
    """The first row of ``RULES`` that fits.  The last row fits everything."""
    check_input(inp)
    facts = {
        "treated": bool(inp.treatment_applied),
        "spreading": bool(inp.patch_spreading),
        "new_lesions": bool(inp.new_lesions_on_new_leaves),
        "high_pct": inp.pct_hills_affected >= cfg.followup_worsening_pct,  # project rule, not POP
        "day": inp.day,
    }
    return next(rule for rule in RULES if rule.matches(facts))


def evaluate_followup(inp: FollowupInput, cfg: EngineConfig) -> FollowupResult:
    rule = matching_rule(inp, cfg)
    return FollowupResult(rule.status, rule.action)

"""engine_adapter is the only door to the engine, and it always passes the field's context (G45)."""

import ast
from datetime import date, timedelta
from pathlib import Path

import pytest
from conftest import new_field

from app import engine_adapter
from app.cases.state_machine import create_case
from app.config import REPO_ROOT
from app.db.models import Field
from app.engine_contract import engine_interface as ei
from app.knowledge.repo import PostgresKnowledgeRepo

APP_DIR = REPO_ROOT / "backend" / "app"
ADAPTER = APP_DIR / "engine_adapter.py"
# Modules that give access to the engine's start()/answer().
FORBIDDEN_MODULES = {"engine.engine", "stub_engine"}
FORBIDDEN_NAMES = {"KrishimitraEngine", "StubEngine"}


def imports_engine_entry_points(path: Path) -> list[str]:
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if a.name in FORBIDDEN_MODULES]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module in FORBIDDEN_MODULES:
                found.append(module)
            if module == "engine":  # from engine import engine
                found += [f"engine.{a.name}" for a in node.names if f"engine.{a.name}" in FORBIDDEN_MODULES]
            found += [a.name for a in node.names if a.name in FORBIDDEN_NAMES]
    return found


def test_only_engine_adapter_imports_the_engine_entry_points() -> None:
    offenders = {
        str(p.relative_to(REPO_ROOT)): hits
        for p in APP_DIR.rglob("*.py")
        if p != ADAPTER and (hits := imports_engine_entry_points(p))
    }
    assert not offenders, f"Call the engine through app/engine_adapter.py only: {offenders}"


def test_the_check_itself_would_catch_an_offender(tmp_path: Path) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text("from engine.engine import KrishimitraEngine\n", encoding="utf-8")
    assert imports_engine_entry_points(bad)
    assert imports_engine_entry_points(ADAPTER)  # and the adapter itself does import it



def cnn_for(repo: PostgresKnowledgeRepo, favourite: str, share: float = 0.5) -> ei.CnnOutput:
    others = [d for d in repo.diseases() if d != favourite]
    probs = {d: (1 - share) / len(others) for d in others} | {favourite: share}
    return ei.CnnOutput(probs=probs, ood=False)


def test_seedling_field_is_never_asked_a_panicle_or_grain_question(scope) -> None:
    field_id = new_field(scope, days_after_sowing=10)  # day 10 = seedling
    with scope() as s:
        repo = PostgresKnowledgeRepo(s)
        late_only = [q for q in repo.questions() if "seedling" not in repo.question_stages(q)]
        assert late_only, "the seed has no question that is blocked at seedling: this test would prove nothing"
        case = create_case(s, field_id)
        # A CNN that points at panicle blight makes a panicle/grain question tempting.
        for favourite in ("bacterial_panicle_blight", "normal", "blast"):
            step = engine_adapter.engine_start(s, case, cnn_for(repo, favourite, share=0.6))
            if isinstance(step, ei.Ask):
                assert "seedling" in repo.question_stages(step.question_id), step.question_id
                assert step.question_id not in late_only
        # Without any photo evidence (uninformative CNN) the first question obeys the filter too.
        flat = ei.CnnOutput({d: 1 / len(repo.diseases()) for d in repo.diseases()}, ood=True)
        step = engine_adapter.engine_start(s, case, flat)
        assert isinstance(step, ei.Ask) and step.question_id not in late_only


def test_answer_passes_the_context_and_keeps_the_stage_filter(scope, monkeypatch) -> None:
    field_id = new_field(scope, days_after_sowing=10)
    seen: list = []
    real_answer = engine_adapter._engine.answer

    def spy(*args, **kwargs):
        seen.append(kwargs.get("ctx"))
        return real_answer(*args, **kwargs)

    monkeypatch.setattr(engine_adapter._engine, "answer", spy)
    with scope() as s:
        repo = PostgresKnowledgeRepo(s)
        case = create_case(s, field_id)
        flat = ei.CnnOutput({d: 1 / len(repo.diseases()) for d in repo.diseases()}, ood=True)
        step = engine_adapter.engine_start(s, case, flat)
        assert isinstance(step, ei.Ask)
        case.engine_state = step.state.to_dict()  # stored as JSON, as the endpoint does
        option = next(o for o in repo.options(step.question_id) if o != "not_sure")

        nxt = engine_adapter.engine_answer(s, case, step.question_id, option)

    assert len(seen) == 1 and isinstance(seen[0], ei.Context), "engine_answer must always pass ctx="
    assert seen[0].sowing_date == date.today() - timedelta(days=10) and seen[0].season == "mundakan"
    if isinstance(nxt, ei.Ask):
        assert "seedling" in repo.question_stages(nxt.question_id)


@pytest.mark.parametrize(
    ("days", "season", "field", "kind"),
    [(None, "mundakan", "sowing_date", "missing"), (10, None, "season", "missing"),
     (-5, "mundakan", "sowing_date", "future"), (900, "mundakan", "sowing_date", "too_old")],
)
def test_a_field_without_a_usable_context_is_refused(scope, days, season, field, kind) -> None:
    field_id = new_field(scope, days_after_sowing=days, season=season)
    with scope() as s:
        row = s.get(Field, field_id)
        with pytest.raises(engine_adapter.FieldContextError) as info:
            engine_adapter.build_context(row)
    assert (info.value.field, info.value.kind) == (field, kind)

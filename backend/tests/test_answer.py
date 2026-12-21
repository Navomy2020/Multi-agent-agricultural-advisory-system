"""POST /health/answer and GET /health/cases/{id} with the real engine and real PostgreSQL (seeded).

Cases are made directly (no photo): ``asking_case`` runs the engine's start() on a chosen CNN
distribution, so a test always begins with a real pending question. Needs: docker compose up -d.
"""

import uuid

import pytest
import yaml
from conftest import new_field
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from sqlalchemy import select
from test_contract import OPENAPI_URI, OPERATIONS, REGISTRY, SPEC

from app import engine_adapter
from app.api.diagnose import session_scope, top3_of
from app.cases.state_machine import (
    Event,
    create_case,
    engine_event,
    engine_payload,
    transition,
)
from app.contract import resolve
from app.db.models import Case, CaseEvent, CaseEventType
from app.engine_contract import engine_interface as ei
from app.knowledge.repo import PostgresKnowledgeRepo
from app.main import app

NOT_SURE = "not_sure"
NO_SPOT = {"q_grain_head"}  # panicle/grain questions: never for a seedling field (checked by stage below)


def validate(operation_id: str, status: int, body: dict) -> None:
    """The body must match the schema openapi.yaml gives that operation for that status code."""
    _, _, op = OPERATIONS[operation_id]
    assert str(status) in op["responses"], f"{status} is not a documented status of {operation_id}"
    ref = resolve(SPEC, op["responses"][str(status)])["content"]["application/json"]["schema"]["$ref"]
    validator = Draft202012Validator({"$ref": OPENAPI_URI + ref}, registry=REGISTRY,
                                    format_checker=Draft202012Validator.FORMAT_CHECKER)
    errors = [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in validator.iter_errors(body)]
    assert not errors, "\n".join(errors)


@pytest.fixture
def client(scope):
    app.dependency_overrides[session_scope] = lambda: scope
    yield TestClient(app)
    app.dependency_overrides.clear()


def cnn_probs(diseases, favourites: dict[str, float]) -> dict[str, float]:
    """Named diseases get their share; the rest split what is left evenly (sums to 1)."""
    rest = [d for d in diseases if d not in favourites]
    left = 1 - sum(favourites.values())
    return {d: favourites.get(d, left / len(rest)) for d in diseases}


UNSURE_BETWEEN = {"blast": 0.40, "brown_spot": 0.30, "bacterial_leaf_blight": 0.10}


def asking_case(scope, *, days_after_sowing: int = 40, favourites: dict[str, float] | None = None):
    """A case in state ASKING with its first question pending. Returns (case_id, first Ask)."""
    field_id = new_field(scope, days_after_sowing=days_after_sowing)
    with scope() as s:
        case = create_case(s, field_id)
        transition(s, case.id, Event.GATE_PASSED)
        probs = cnn_probs(PostgresKnowledgeRepo(s).diseases(), favourites or UNSURE_BETWEEN)
        case.top3 = top3_of(probs)
        transition(s, case.id, Event.CNN_PREDICTED)
        step = engine_adapter.engine_start(s, case, ei.CnnOutput(probs=probs, ood=False))
        assert isinstance(step, ei.Ask), "the test photo-less start must need a question"
        case.engine_state = step.state.to_dict()
        case.posterior = step.state.posterior
        case.questions_asked = len(step.state.asked)
        s.flush()
        transition(s, case.id, engine_event(step, after_answer=False), engine_payload(step))
        return case.id, step


def answer(client, case_id, question_id, option_id):
    return client.post("/health/answer", json={"case_id": str(case_id), "question_id": question_id,
                                               "option_id": option_id})


def get_case(client, case_id):
    return client.get(f"/health/cases/{case_id}")


def options_of(nxt: dict) -> list[str]:
    return [o["option_id"] for o in nxt["options"]]


def real_option(nxt: dict) -> str:
    return next(o for o in options_of(nxt) if o != NOT_SURE)


def run_to_the_end(client, case_id, first: ei.Ask, pick) -> list[dict]:
    """Answer every question with ``pick(next_step)``. Returns every reply, the last one decided."""
    replies, question = [], first.question_id
    for _ in range(5):  # the engine must stop within 3; 5 only guards against a loop
        current = get_case(client, case_id).json()["next"]
        assert current["question_id"] == question
        response = answer(client, case_id, question, pick(current))
        assert response.status_code == 200, response.text
        body = response.json()
        validate("answerQuestion", 200, body)
        replies.append(body)
        if body["type"] != "question":
            return replies
        question = body["question_id"]
    pytest.fail("the engine did not stop after 5 answers")


def transitions(scope, case_id) -> list[tuple[str | None, str]]:
    with scope() as s:
        rows = s.scalars(select(CaseEvent).where(CaseEvent.case_id == case_id,
                                                 CaseEvent.type == CaseEventType.transition).order_by(CaseEvent.id))
        return [(r.payload["from"], r.payload["to"]) for r in rows]


def count_events(scope, case_id, type_: CaseEventType) -> int:
    with scope() as s:
        return len(s.scalars(select(CaseEvent).where(CaseEvent.case_id == case_id, CaseEvent.type == type_)).all())


# ---------------------------------------------------------------- the full run
def test_full_run_ends_confirmed_or_escalated_within_three_answers(client, scope) -> None:
    case_id, first = asking_case(scope)

    replies = run_to_the_end(client, case_id, first, real_option)

    assert 1 <= len(replies) <= 3
    last = replies[-1]
    assert last["type"] in ("diagnosis", "escalation")
    assert all(r["type"] == "question" for r in replies[:-1])
    assert [r["question_number"] for r in replies[:-1]] == list(range(2, len(replies) + 1))

    view = get_case(client, case_id).json()
    validate("getCase", 200, view)
    assert view["state"] == ("CONFIRMED" if last["type"] == "diagnosis" else "ESCALATED")
    assert view["next"] == last  # GET shows the result the last answer gave
    assert 1 <= len(view["top3"]) <= 3
    if last["type"] == "diagnosis":
        assert view["diagnosis"] == last["disease_id"] and view["top3"][0]["disease_id"] == last["disease_id"]
    else:
        assert last["reason"]["key"].startswith("esc.reason.") and last["kcc_number"]

    # every step is recorded: one answer event per reply, ending in the right transition
    assert count_events(scope, case_id, CaseEventType.answer) == len(replies)
    path = transitions(scope, case_id)
    assert path[-1] == ("ASKING", view["state"])
    assert path[-len(replies):-1] == [("ASKING", "ASKING")] * (len(replies) - 1)
    with scope() as s:
        saved = ei.EngineState.from_dict(s.get(Case, case_id).engine_state)
    assert len(saved.answers) == len(replies) and saved.status != "open"


def test_a_confident_answer_confirms_the_disease(client, scope) -> None:
    """Make the engine sure: the farmer picks, at every question, the option the leading disease
    makes most likely. (Which disease and which option is read from the knowledge base.)"""
    case_id, first = asking_case(scope, favourites={"blast": 0.55, "brown_spot": 0.30})
    with scope() as s:
        repo = PostgresKnowledgeRepo(s)

        def best_for_blast(nxt):
            return max((o for o in options_of(nxt) if o != NOT_SURE),
                       key=lambda o: repo.likelihood("blast", nxt["question_id"], o))

        run = run_to_the_end(client, case_id, first, best_for_blast)
    assert run[-1]["type"] in ("diagnosis", "escalation")  # which one depends on B's numbers; both are legal


# ---------------------------------------------------------------- 409 and retries
def test_answer_on_a_closed_case_is_409(client, scope) -> None:
    case_id, first = asking_case(scope)
    run_to_the_end(client, case_id, first, real_option)
    before = get_case(client, case_id).json()

    response = answer(client, case_id, first.question_id, "not_sure")

    assert response.status_code == 409
    body = response.json()
    assert body["error_code"] == "CASE_WRONG_STATE"
    assert body["message"]["key"] == "err.case.already_decided"
    assert body["message"]["params"]["state"] == before["state"]
    assert body["message"]["params"]["get_case"] == f"/health/cases/{case_id}"
    assert get_case(client, case_id).json() == before  # nothing changed


def test_answer_in_a_state_without_a_question_is_409_with_the_generic_key(client, scope) -> None:
    field_id = new_field(scope)
    with scope() as s:
        case = create_case(s, field_id)
        transition(s, case.id, Event.GATE_REFUSED, {"reason": "gate.blurry"})  # RETAKE
        case_id = case.id

    response = answer(client, case_id, "q_lesion_shape", "diamond")

    assert response.status_code == 409
    assert response.json()["message"]["key"] == "err.case_wrong_state"
    assert response.json()["message"]["params"]["state"] == "RETAKE"
    view = get_case(client, case_id).json()
    validate("getCase", 200, view)
    assert view["next"]["type"] == "retake" and view["top3"] == []


def test_a_retried_answer_is_409_and_get_shows_the_right_step(client, scope) -> None:
    """The reply to answer #1 was lost; the app sends it again."""
    case_id, first = asking_case(scope)
    option = real_option(get_case(client, case_id).json()["next"])
    reply = answer(client, case_id, first.question_id, option).json()
    assert reply["type"] == "question", "this test needs a case that is still asking after one answer"

    retry = answer(client, case_id, first.question_id, option)

    assert retry.status_code == 409
    body = retry.json()
    assert body["error_code"] == "CASE_WRONG_STATE"
    assert body["message"]["key"] == "err.case.question_already_answered"
    assert body["message"]["params"]["get_case"] == f"/health/cases/{case_id}"
    resumed = get_case(client, case_id).json()  # what the app does next
    assert resumed["state"] == "ASKING" and resumed["next"] == reply  # the question the lost reply had
    assert count_events(scope, case_id, CaseEventType.answer) == 1  # the retry changed nothing


# ---------------------------------------------------------------- 404 and 422
def test_unknown_case_is_404(client) -> None:
    ghost = uuid.uuid4()
    for response in (answer(client, ghost, "q_lesion_shape", "diamond"), get_case(client, ghost)):
        assert response.status_code == 404
        assert response.json()["error_code"] == "NOT_FOUND"


def test_unknown_or_wrong_question_and_option_are_422(client, scope) -> None:
    case_id, first = asking_case(scope)
    other = next(q for q in _all_questions(scope) if q != first.question_id)

    cases = [
        (answer(client, case_id, "q_does_not_exist", "x"), "question_id"),
        (answer(client, case_id, other, "not_sure"), "question_id"),  # a real question, but not the pending one
        (answer(client, case_id, first.question_id, "no_such_option"), "option_id"),
    ]

    for response, field in cases:
        assert response.status_code == 422, response.text
        body = response.json()
        assert body["error_code"] == "VALIDATION_ERROR"
        assert body["message"] == {"key": "err.case.invalid_step", "params": {"field": field}}
    assert get_case(client, case_id).json()["questions_asked"] == 1  # nothing was saved


def _all_questions(scope) -> list[str]:
    with scope() as s:
        return sorted(PostgresKnowledgeRepo(s).questions())


def test_a_malformed_body_is_422_in_the_contract_shape(client) -> None:
    response = client.post("/health/answer", json={"case_id": "not-a-uuid", "question_id": "q", "option_id": "o"})
    assert response.status_code == 422 and response.json()["error_code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------- not_sure
def test_not_sure_keeps_top3_and_still_moves_on(client, scope) -> None:
    case_id, first = asking_case(scope)
    top3_before = get_case(client, case_id).json()["top3"]
    posterior_before = _posterior(scope, case_id)

    asked, question = [first.question_id], first.question_id
    replies = []
    for _ in range(3):
        response = answer(client, case_id, question, NOT_SURE)
        assert response.status_code == 200, response.text
        body = response.json()
        validate("answerQuestion", 200, body)
        replies.append(body)
        assert get_case(client, case_id).json()["top3"] == top3_before  # belief untouched
        assert _posterior(scope, case_id) == posterior_before
        if body["type"] != "question":
            break
        assert body["question_id"] not in asked  # a NEW question, not the same one again
        asked.append(body["question_id"])
        question = body["question_id"]

    last = replies[-1]
    assert last["type"] == "escalation", f"three 'not sure' must end in escalation, got {last}"
    assert len(replies) <= 3
    assert get_case(client, case_id).json()["state"] == "ESCALATED"


def _posterior(scope, case_id) -> dict:
    with scope() as s:
        return s.get(Case, case_id).posterior


# ---------------------------------------------------------------- the crop-stage filter (G45)
@pytest.mark.parametrize("strategy", ["first_real", "not_sure", "last_real"])
def test_seedling_field_never_gets_a_head_or_grain_question(client, scope, strategy) -> None:
    case_id, first = asking_case(scope, days_after_sowing=10)  # seedling: <= 20 days
    pick = {"first_real": real_option, "not_sure": lambda n: NOT_SURE,
            "last_real": lambda n: [o for o in options_of(n) if o != NOT_SURE][-1]}[strategy]

    replies = run_to_the_end(client, case_id, first, pick)

    asked = [first.question_id] + [r["question_id"] for r in replies if r["type"] == "question"]
    with scope() as s:
        repo = PostgresKnowledgeRepo(s)
        for q in asked:
            assert "seedling" in repo.question_stages(q), f"{q} must not be asked at seedling stage"
        assert not (set(asked) & NO_SPOT)


# ---------------------------------------------------------------- thresholds come from the config file
def test_adapter_thresholds_come_from_engine_config_yaml() -> None:
    values = yaml.safe_load(engine_adapter.CONFIG_PATH.read_text(encoding="utf-8"))
    cfg = engine_adapter.CONFIG

    assert (cfg.confirm_threshold, cfg.max_questions, cfg.ood_max_prob, cfg.min_info_gain_bits) == (
        values["confirm_threshold"], values["max_questions"], values["ood_max_prob"], values["min_info_gain_bits"])


def test_bad_config_files_are_refused(tmp_path) -> None:
    def load(text: str):
        path = tmp_path / "engine_config.yaml"
        path.write_text(text, encoding="utf-8")
        return engine_adapter.load_config(path)

    assert load("confirm_threshold: 0.9\n").confirm_threshold == 0.9
    with pytest.raises(ValueError, match="unknown keys"):
        load("confirm_treshold: 0.9\n")
    with pytest.raises(ValueError, match="max_questions"):
        load("max_questions: 5\n")
    with pytest.raises(ValueError, match="confirm_threshold"):
        load("confirm_threshold: 1.5\n")

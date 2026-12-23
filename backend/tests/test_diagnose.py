"""POST /health/diagnose with the real model, the real engine and real PostgreSQL (seeded).

Uses the "seeded_engine" database from conftest.py (needs: docker compose up -d). Each test
makes its own field, so the one-open-case rule of one test never touches another.
Photos are written to a temporary folder.
"""

import hashlib
import io
import uuid
from contextlib import contextmanager

import pytest
from conftest import new_field
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from photos import blurry_photo, good_photo
from PIL import Image
from sqlalchemy import func, select
from test_contract import OPENAPI_URI, OPERATIONS, REGISTRY, SPEC

from app import engine_adapter, storage
from app.api.diagnose import session_scope
from app.config import get_settings
from app.contract import resolve
from app.db.models import Case, CaseEvent, CaseEventType, CaseImage, CaseState
from app.engine_contract import engine_interface as ei
from app.main import app


def validate_against_contract(status: int, body: dict) -> None:
    """The response must match the schema openapi.yaml gives `diagnose` for that status code."""
    _, _, op = OPERATIONS["diagnose"]
    assert str(status) in op["responses"], f"{status} is not a documented status of diagnose"
    ref = resolve(SPEC, op["responses"][str(status)])["content"]["application/json"]["schema"]["$ref"]
    validator = Draft202012Validator({"$ref": OPENAPI_URI + ref}, registry=REGISTRY,
                                    format_checker=Draft202012Validator.FORMAT_CHECKER)
    errors = [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in validator.iter_errors(body)]
    assert not errors, "\n".join(errors)


@pytest.fixture
def client(scope, tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTO_DIR", str(tmp_path))
    get_settings.cache_clear()
    app.dependency_overrides[session_scope] = lambda: scope
    yield TestClient(app)
    app.dependency_overrides.clear()
    get_settings.cache_clear()


def post(client, field_id, photo: bytes | None = None, *, n_photos: int = 1, **form):
    photo = good_photo() if photo is None else photo
    files = [("photos", (f"leaf{i}.jpg", photo, "image/jpeg")) for i in range(n_photos)]
    data = {"field_id": str(field_id)} | {k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in form.items()}
    return client.post("/health/diagnose", data=data, files=files)


def load_case(scope, case_id: str) -> Case:
    with scope() as s:
        return s.get(Case, uuid.UUID(case_id))


def transitions(scope, case_id: str) -> list[tuple[str | None, str]]:
    with scope() as s:
        rows = s.scalars(
            select(CaseEvent).where(CaseEvent.case_id == uuid.UUID(case_id), CaseEvent.type == CaseEventType.transition)
            .order_by(CaseEvent.id)
        )
        return [(r.payload["from"], r.payload["to"]) for r in rows]


# ---------------------------------------------------------------- the happy path
def test_good_photo_gives_a_real_question_or_a_diagnosis(client, scope, tmp_path) -> None:
    field_id = new_field(scope)

    response = post(client, field_id)

    assert response.status_code == 200, response.text
    body = response.json()
    validate_against_contract(200, body)
    assert body["next"]["type"] in ("question", "diagnosis")
    assert 1 <= len(body["top3"]) <= 3 and body["top3"][0]["prob"] >= body["top3"][-1]["prob"]
    if body["next"]["type"] == "question":
        assert body["state"] == "ASKING" and body["next"]["question_number"] == 1
        assert len(body["next"]["options"]) >= 2
    else:
        assert body["state"] == "CONFIRMED" and body["next"]["confirmed"] is True

    # NEW -> GATED -> PREDICTED -> ASKING/CONFIRMED, each one recorded
    path = transitions(scope, body["case_id"])
    assert path[:3] == [(None, "NEW"), ("NEW", "GATED"), ("GATED", "PREDICTED")]
    assert path[3] == ("PREDICTED", body["state"])

    # the photo: file saved, only the key in the database
    with scope() as s:
        image = s.scalars(select(CaseImage).where(CaseImage.case_id == uuid.UUID(body["case_id"]))).one()
    assert storage.load(image.storage_key) == good_photo()
    assert image.storage_key.startswith(f"{body['case_id']}/diagnosis/") and image.kind.value == "diagnosis"
    assert image.sha256 == hashlib.sha256(good_photo()).hexdigest()
    assert (image.width, image.height) == Image.open(io.BytesIO(good_photo())).size


def test_engine_state_is_saved_and_can_be_loaded_again(client, scope) -> None:
    field_id = new_field(scope)
    body = post(client, field_id).json()

    case = load_case(scope, body["case_id"])

    state = ei.EngineState.from_dict(case.engine_state)  # raises if the saved blob is not valid
    assert state.to_dict() == case.engine_state
    assert case.posterior == state.posterior and abs(sum(state.posterior.values()) - 1) < 1e-9
    assert case.top3 == body["top3"]
    if body["next"]["type"] == "question":
        assert state.asked == (body["next"]["question_id"],) and state.status == "open"
        assert case.questions_asked == 1
    else:
        assert state.status == "confirmed" and case.diagnosis == body["next"]["disease_id"]


def test_the_first_question_for_a_seedling_field_fits_the_stage(client, scope) -> None:
    """G45 through the real endpoint: at seedling stage no panicle/grain question."""
    field_id = new_field(scope, days_after_sowing=10)
    body = post(client, field_id).json()
    if body["next"]["type"] != "question":
        pytest.skip("the engine confirmed from the photo alone")
    with scope() as s:
        from app.knowledge.repo import PostgresKnowledgeRepo

        assert "seedling" in PostgresKnowledgeRepo(s).question_stages(body["next"]["question_id"])


# ---------------------------------------------------------------- retake
def test_blurry_photo_asks_for_a_retake(client, scope) -> None:
    field_id = new_field(scope)

    response = post(client, field_id, blurry_photo())

    assert response.status_code == 200, response.text
    body = response.json()
    validate_against_contract(200, body)
    assert body["state"] == "RETAKE" and body["top3"] == []
    assert body["next"] == {"type": "retake", "reason": {"key": "gate.blurry", "params": {}}, "requested_part": None}
    case = load_case(scope, body["case_id"])
    assert case.state == CaseState.RETAKE and case.engine_state is None
    assert transitions(scope, body["case_id"]) == [(None, "NEW"), ("NEW", "RETAKE")]


def test_a_retake_updates_the_same_case(client, scope) -> None:
    field_id = new_field(scope)
    first = post(client, field_id, blurry_photo()).json()

    again = post(client, field_id, blurry_photo(), case_id=first["case_id"]).json()
    assert again["case_id"] == first["case_id"] and again["state"] == "RETAKE"

    good = post(client, field_id, case_id=first["case_id"])
    assert good.status_code == 200, good.text
    body = good.json()
    validate_against_contract(200, body)
    assert body["case_id"] == first["case_id"] and body["state"] in ("ASKING", "CONFIRMED")
    with scope() as s:
        assert s.scalar(select(func.count()).select_from(Case).where(Case.field_id == field_id)) == 1


def test_a_retake_for_a_case_that_is_not_in_retake_is_refused(client, scope) -> None:
    field_id = new_field(scope)
    first = post(client, field_id).json()
    response = post(client, field_id, case_id=first["case_id"])
    assert response.status_code == 409 and response.json()["error_code"] == "CASE_WRONG_STATE"
    validate_against_contract(409, response.json())


# ---------------------------------------------------------------- one open case
def test_field_with_an_open_case_gets_409_and_nothing_is_stored(client, scope) -> None:
    field_id = new_field(scope)
    first = post(client, field_id).json()
    with scope() as s:
        images = s.scalar(select(func.count()).select_from(CaseImage))

    response = post(client, field_id)

    assert response.status_code == 409
    body = response.json()
    validate_against_contract(409, body)
    assert body["error_code"] == "OPEN_CASE_EXISTS"
    assert body["message"]["params"] == {"case_id": first["case_id"], "state": first["state"]}
    with scope() as s:
        assert s.scalar(select(func.count()).select_from(Case).where(Case.field_id == field_id)) == 1
        assert s.scalar(select(func.count()).select_from(CaseImage)) == images


def test_same_problem_yes_resumes_the_open_case(client, scope) -> None:
    field_id = new_field(scope)
    first = post(client, field_id).json()

    response = post(client, field_id, existing_case_id=first["case_id"], same_problem=True)

    assert response.status_code == 200, response.text
    body = response.json()
    validate_against_contract(200, body)
    assert body["case_id"] == first["case_id"] and body["state"] == first["state"]
    assert body["next"] == first["next"]  # the same pending question / diagnosis
    with scope() as s:
        assert s.scalar(select(func.count()).select_from(Case).where(Case.field_id == field_id)) == 1


def test_same_problem_no_supersedes_the_old_case_and_starts_a_new_one(client, scope) -> None:
    field_id = new_field(scope)
    first = post(client, field_id).json()

    response = post(client, field_id, existing_case_id=first["case_id"], same_problem=False)

    assert response.status_code == 200, response.text
    body = response.json()
    validate_against_contract(200, body)
    assert body["case_id"] != first["case_id"] and body["state"] in ("ASKING", "CONFIRMED")
    old = load_case(scope, first["case_id"])
    assert old.state == CaseState.SUPERSEDED and str(old.superseded_by) == body["case_id"]
    assert load_case(scope, body["case_id"]).engine_state is not None


def test_same_problem_answer_for_a_case_that_is_no_longer_open(client, scope) -> None:
    field_id = new_field(scope)
    first = post(client, field_id).json()
    post(client, field_id, existing_case_id=first["case_id"], same_problem=False)  # first is SUPERSEDED now

    response = post(client, field_id, existing_case_id=first["case_id"], same_problem=True)

    assert response.status_code == 409 and response.json()["error_code"] == "CASE_WRONG_STATE"
    assert response.json()["message"]["params"] == {"state": "SUPERSEDED"}
    validate_against_contract(409, response.json())


# ---------------------------------------------------------------- errors
def test_unknown_field_is_404(client, scope) -> None:
    response = post(client, uuid.uuid4())
    assert response.status_code == 404 and response.json()["error_code"] == "NOT_FOUND"
    validate_against_contract(404, response.json())


def test_unknown_case_ids_are_404(client, scope) -> None:
    field_id = new_field(scope)
    assert post(client, field_id, case_id=uuid.uuid4()).status_code == 404
    assert post(client, field_id, existing_case_id=uuid.uuid4(), same_problem=True).status_code == 404


@pytest.mark.parametrize(
    "form",
    [{"existing_case_id": "x"}, {"same_problem": True}, {"case_id": "c", "existing_case_id": "e", "same_problem": True}],
)
def test_bad_combinations_of_fields_are_400(client, scope, form) -> None:
    field_id = new_field(scope)
    form = {k: (str(uuid.uuid4()) if v in ("x", "c", "e") else v) for k, v in form.items()}
    response = post(client, field_id, **form)
    assert response.status_code == 400 and response.json()["error_code"] == "BAD_REQUEST"
    validate_against_contract(400, response.json())


def test_a_file_that_is_not_a_photo_is_422(client, scope) -> None:
    response = post(client, new_field(scope), b"this is not an image")
    assert response.status_code == 422 and response.json()["message"]["key"] == "err.upload.invalid_image"
    validate_against_contract(422, response.json())


def test_four_photos_are_413(client, scope) -> None:
    response = post(client, new_field(scope), n_photos=4)
    assert response.status_code == 413 and response.json()["error_code"] == "IMAGE_TOO_LARGE"
    validate_against_contract(413, response.json())


def test_missing_photos_are_422_in_the_contract_shape(client, scope) -> None:
    response = client.post("/health/diagnose", data={"field_id": str(new_field(scope))})
    assert response.status_code == 422 and response.json()["error_code"] == "VALIDATION_ERROR"
    validate_against_contract(422, response.json())


def test_field_without_sowing_date_is_422_and_stores_nothing(client, scope) -> None:
    field_id = new_field(scope, days_after_sowing=None)
    response = post(client, field_id)
    assert response.status_code == 422
    assert response.json()["message"] == {"key": "err.validation.required", "params": {"field": "sowing_date"}}
    validate_against_contract(422, response.json())
    with scope() as s:
        assert s.scalar(select(func.count()).select_from(Case).where(Case.field_id == field_id)) == 0


def test_when_the_engine_fails_everything_is_rolled_back(client, scope, monkeypatch, tmp_path) -> None:
    field_id = new_field(scope)

    def boom(*args, **kwargs):
        raise RuntimeError("engine broke")

    monkeypatch.setattr(engine_adapter, "engine_start", boom)
    with pytest.raises(RuntimeError):
        post(client, field_id)  # TestClient re-raises server errors

    with scope() as s:
        assert s.scalar(select(func.count()).select_from(Case).where(Case.field_id == field_id)) == 0
    assert not list(tmp_path.rglob("*.jpg")), "photo files of a rolled-back request must be removed"
    monkeypatch.undo()
    assert post(client, field_id).status_code == 200  # the field is free: the farmer can try again


def test_diagnose_writes_photos_only_through_storage(client, scope, monkeypatch) -> None:
    saved = []
    real_save = storage.save

    def spy(case_id, kind, data):
        saved.append((str(case_id), kind))
        return real_save(case_id, kind, data)

    monkeypatch.setattr(storage, "save", spy)
    body = post(client, new_field(scope), n_photos=2).json()
    assert saved == [(body["case_id"], "diagnosis")] * 2


def test_a_failed_commit_leaves_no_photo_files(client, scope, tmp_path) -> None:
    @contextmanager
    def commit_fails():
        with scope() as s:
            yield s
            raise RuntimeError("commit failed")

    app.dependency_overrides[session_scope] = lambda: commit_fails
    with pytest.raises(RuntimeError):
        post(client, new_field(scope))
    assert not list(tmp_path.rglob("*.jpg"))


def test_an_oversized_file_is_413(client, scope) -> None:
    response = post(client, new_field(scope), b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024))
    assert response.status_code == 413 and response.json()["error_code"] == "IMAGE_TOO_LARGE"
    validate_against_contract(413, response.json())

"""POST /health/diagnose: the real endpoint (A6), replacing the stub's example answer.

One request does everything, in ONE database transaction (design doc section 3.1):

    photos -> [open-case check] -> save photos -> input gate -> CNN (T applied once)
           -> engine start (context from the ``fields`` table, via engine_adapter)
           -> save engine_state -> state moves through ``transition()`` -> answer

If anything fails half way, the transaction is rolled back: no case, no events. The
only things that can stay behind are photo files (orphans; harmless for v1).

Three ways in, chosen by the form fields (openapi.yaml, ``diagnose``):

* only ``field_id`` + ``photos``: a new case, or 409 OPEN_CASE_EXISTS if the field has one;
* ``existing_case_id`` + ``same_problem``: the farmer's answer to "Is this the same
  problem?" after that 409 (true: resume the open case, false: replace it by a new case);
* ``case_id``: new photos for a case in state RETAKE.
"""

import hashlib
import io
import logging
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import engine_adapter
from app.api.errors import ApiError, bad_request, not_found, validation, wrong_state
from app.cases.service import CaseNotOpen, Outcome, confirm_case, start_case
from app.cases.state_machine import (
    CaseNotFound,
    Event,
    engine_event,
    engine_payload,
    transition,
)
from app.config import REPO_ROOT, get_settings
from app.db.models import (
    Case,
    CaseEvent,
    CaseEventType,
    CaseImage,
    CaseState,
    Field,
    ImageKind,
)
from app.db.session import get_session
from app.engine_contract import engine_interface as ei
from app.knowledge.repo import PostgresKnowledgeRepo
from app.ml.classifier import (
    MAX_IMAGE_BYTES,
    Classified,
    ImageTooLargeError,
    InvalidImageError,
    get_classifier,
)

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_PHOTOS = 3
KCC_NUMBER = "1800-180-1551"  # DECISIONS.md #13: "KCC number is 1800-180-1551 as given"
MAGIC = {b"\xff\xd8\xff": "jpg", b"\x89PNG\r\n\x1a\n": "png"}  # JPEG and PNG only


# -----------------------------------------------------------------------------
# Dependency: how the endpoint gets its database session (tests swap it)
# -----------------------------------------------------------------------------
SessionScope = Callable[[], AbstractContextManager[Session]]


def session_scope() -> SessionScope:
    """The endpoint opens ``with scope() as session:`` itself: commit on a normal end,
    rollback if anything is raised. (A ``yield`` dependency would commit AFTER the response
    is sent, so a failed commit could not be reported.)"""
    return get_session


# -----------------------------------------------------------------------------
# Small helpers
# -----------------------------------------------------------------------------
def msg(key: str, **params: Any) -> dict[str, Any]:
    return {"key": key, "params": params}


@dataclass(frozen=True)
class Photo:
    data: bytes
    ext: str  # "jpg" or "png"
    sha256: str


def read_photos(files: list[UploadFile]) -> list[Photo]:
    """Check the upload before touching the database: 1-3 files, <= 5 MB each, JPEG or PNG."""
    if not files:
        raise validation("photos")
    if len(files) > MAX_PHOTOS:
        raise ApiError(413, "IMAGE_TOO_LARGE", "err.image_too_large", max_mb=MAX_IMAGE_BYTES // 1024**2)
    photos = []
    for f in files:
        data = f.file.read(MAX_IMAGE_BYTES + 1)  # never read more than one byte over the limit
        if len(data) > MAX_IMAGE_BYTES:
            raise ApiError(413, "IMAGE_TOO_LARGE", "err.image_too_large", max_mb=MAX_IMAGE_BYTES // 1024**2)
        ext = next((e for magic, e in MAGIC.items() if data.startswith(magic)), None)
        if ext is None:
            raise validation("photos", "err.upload.invalid_image")
        photos.append(Photo(data, ext, hashlib.sha256(data).hexdigest()))
    return photos


def store_photos(session: Session, case: Case, photos: list[Photo], kind: ImageKind) -> list[Path]:
    """Write the files to the photo folder; only the KEY goes into case_images."""
    root = get_settings().photo_dir
    root = root if root.is_absolute() else REPO_ROOT / root
    written: list[Path] = []
    for p in photos:
        key = f"{case.id}/{p.sha256}.{p.ext}"
        path = root / key
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(p.data)
            written.append(path)
        with Image.open(io.BytesIO(p.data)) as img:  # header only: cheap
            width, height = img.size
        session.add(
            CaseImage(case_id=case.id, kind=kind, storage_key=key, sha256=p.sha256, width=width, height=height)
        )
    session.flush()
    return written


def event(session: Session, case: Case, type_: CaseEventType, payload: dict[str, Any]) -> None:
    session.add(CaseEvent(case_id=case.id, type=type_, payload=payload))
    session.flush()


def top3_of(probs: dict[str, float]) -> list[dict[str, Any]]:
    best = sorted(probs.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
    return [{"disease_id": d, "prob": p} for d, p in best]


# -----------------------------------------------------------------------------
# Building the "next" part of the answer
# -----------------------------------------------------------------------------
def question_step(repo: PostgresKnowledgeRepo, question_id: str, number: int) -> dict[str, Any]:
    view = repo.question_view(question_id)
    return {
        "type": "question",
        "question_id": view.question_id,
        "text": msg(view.text_key),
        "options": [
            {"option_id": o.option_id, "label": msg(o.label_key), "image_hint_url": o.image_hint_url}
            for o in view.options
        ],
        "question_number": number,
    }


def diagnosis_step(disease_id: str, posterior: float) -> dict[str, Any]:
    # "disease.<id>" is the key the contract's examples use (the catalogue has none yet).
    return {
        "type": "diagnosis",
        "disease_id": disease_id,
        "posterior": posterior,
        "confirmed": True,
        "name": msg(f"disease.{disease_id}"),
    }


def retake_step(reason_key: str) -> dict[str, Any]:
    return {"type": "retake", "reason": msg(reason_key), "requested_part": None}


def engine_step_json(repo: PostgresKnowledgeRepo, step: ei.NextStep) -> dict[str, Any]:
    if isinstance(step, ei.Ask):
        return question_step(repo, step.question_id, step.question_number)
    if isinstance(step, ei.Confirm):
        return diagnosis_step(step.disease_id, step.posterior)
    return {"type": "escalation", "reason": msg(f"esc.reason.{step.reason}"), "kcc_number": KCC_NUMBER}


def response_json(case: Case, next_step: dict[str, Any]) -> JSONResponse:
    return JSONResponse(
        {
            "case_id": str(case.id),
            "state": case.state.value,
            "top3": case.top3 or [],
            "next": next_step,
        }
    )


def resume_json(session: Session, case: Case) -> JSONResponse:
    """"Yes, same problem": answer with where the open case stands (the photos are not used yet)."""
    repo = PostgresKnowledgeRepo(session)
    if case.state == CaseState.RETAKE:
        last = session.scalars(
            select(CaseEvent)
            .where(CaseEvent.case_id == case.id, CaseEvent.type == CaseEventType.gate_result)
            .order_by(CaseEvent.id.desc())
        ).first()
        step = retake_step(last.payload["reason"] if last else "gate.generic_retake")
    elif case.state == CaseState.ASKING:
        state = ei.EngineState.from_dict(case.engine_state)
        step = question_step(repo, state.asked[-1], len(state.asked))  # the unanswered one
    else:  # CONFIRMED, PLAN_ISSUED, FOLLOW_UP: the diagnosis is known
        step = diagnosis_step(case.diagnosis, float((case.posterior or {}).get(case.diagnosis, 0.0)))
    return response_json(case, step)


# -----------------------------------------------------------------------------
# The pipeline: gate -> CNN -> engine
# -----------------------------------------------------------------------------
def classify_all(photos: list[Photo]) -> list[Classified]:
    classifier = get_classifier()
    try:
        return [classifier.classify(p.data) for p in photos]
    except ImageTooLargeError as exc:
        raise ApiError(413, "IMAGE_TOO_LARGE", "err.image_too_large", max_mb=MAX_IMAGE_BYTES // 1024**2) from exc
    except InvalidImageError as exc:  # also too small and damaged files
        raise validation("photos", "err.upload.invalid_image") from exc


def run_pipeline(session: Session, case: Case, field: Field, photos: list[Photo]) -> JSONResponse:
    """Case is NEW (first photos) or RETAKE (new photos). Returns the contract's response."""
    retaking = case.state == CaseState.RETAKE
    try:
        engine_adapter.build_context(field)  # 422 now, before the model runs, if the field is incomplete
    except engine_adapter.FieldContextError as exc:
        raise context_error(exc) from exc

    results = classify_all(photos)
    written = store_photos(session, case, photos, ImageKind.retake if retaking else ImageKind.diagnosis)
    try:
        refused = next((r.gate.reason for r in results if not r.gate.passed), None)
        for photo, r in zip(photos, results, strict=True):
            x = r.gate.measurements
            event(
                session, case, CaseEventType.gate_result,
                {"sha256": photo.sha256, "reason": r.gate.reason, "passed": r.gate.passed,
                 "blur": x.blur, "mean": x.mean, "dark_share": x.dark_share, "bright_share": x.bright_share},
            )

        if refused is not None:  # one bad photo is enough: ask for new ones
            transition(session, case.id, Event.RETAKE_REFUSED if retaking else Event.GATE_REFUSED,
                       {"reason": refused})
            session.refresh(case)
            return response_json(case, retake_step(refused))

        transition(session, case.id, Event.RETAKE_PASSED if retaking else Event.GATE_PASSED)
        probs = average([r.prediction.probs for r in results if r.prediction])
        case.top3 = top3_of(probs)  # temperature already applied once, inside classify()
        session.flush()
        event(session, case, CaseEventType.prediction, {"top3": case.top3, "photos": len(photos)})
        transition(session, case.id, Event.CNN_PREDICTED)

        # No OOD threshold yet (classifier.py only collects energy values): ood=False. The
        # engine still treats a low top probability as "no usable photo" (EngineConfig.ood_max_prob).
        step = engine_adapter.engine_start(session, case, ei.CnnOutput(probs=probs, ood=False))
        case.engine_state = step.state.to_dict()
        case.posterior = step.state.posterior
        case.questions_asked = len(step.state.asked)
        if isinstance(step, ei.Confirm):
            case.diagnosis = step.disease_id
        session.flush()
        transition(session, case.id, engine_event(step, after_answer=False), engine_payload(step))
        session.refresh(case)
        return response_json(case, engine_step_json(PostgresKnowledgeRepo(session), step))
    except BaseException:
        for path in written:  # the transaction rolls back, so the files would be orphans
            path.unlink(missing_ok=True)
        raise


def average(distributions: list[dict[str, float]]) -> dict[str, float]:
    """One photo: its probabilities. Several: their mean (still sums to 1).
    ASSUMPTION: not decided by the team yet; see the summary of this change."""
    n = len(distributions)
    return {d: sum(x[d] for x in distributions) / n for d in distributions[0]}


def context_error(exc: engine_adapter.FieldContextError) -> ApiError:
    key = {
        "missing": "err.validation.required",
        "future": "err.validation.future_sowing_date",
    }.get(exc.kind, "err.validation")
    return validation(exc.field, key)


# -----------------------------------------------------------------------------
# The endpoint
# -----------------------------------------------------------------------------
@router.post("/health/diagnose", tags=["Health"])
def diagnose(
    field_id: uuid.UUID = Form(),
    photos: list[UploadFile] = File(),
    case_id: uuid.UUID | None = Form(None),
    existing_case_id: uuid.UUID | None = Form(None),
    same_problem: bool | None = Form(None),
    scope: SessionScope = Depends(session_scope),
) -> JSONResponse:
    # Contract: case_id (retake) excludes the same-problem answer; the answer needs both fields.
    if case_id is not None and (existing_case_id is not None or same_problem is not None):
        raise bad_request()
    if (existing_case_id is None) != (same_problem is None):
        raise bad_request()
    uploads = read_photos(photos)

    with scope() as session:
        field = session.get(Field, field_id)
        if field is None:
            raise not_found("field")

        if case_id is not None:  # retake
            case = session.scalars(
                select(Case).where(Case.id == case_id).with_for_update().execution_options(populate_existing=True)
            ).one_or_none()
            if case is None:
                raise not_found("case")
            if case.field_id != field_id or case.state != CaseState.RETAKE:
                raise wrong_state(case.state.value)
            return run_pipeline(session, case, field, uploads)

        try:
            if existing_case_id is not None:  # the farmer's answer to "same problem?"
                result = confirm_case(session, field_id, existing_case_id, bool(same_problem))
            else:
                result = start_case(session, field_id)
        except CaseNotFound as exc:
            raise not_found("case") from exc
        except CaseNotOpen as exc:
            raise wrong_state(exc.state.value) from exc

        if result.outcome == Outcome.NEEDS_CONFIRMATION:
            # Nothing is stored (raising rolls the transaction back). The app asks the farmer
            # "Is this the same problem?" and sends the photos again with the answer.
            raise ApiError(409, "OPEN_CASE_EXISTS", "err.open_case_exists",
                           case_id=str(result.case.id), state=result.case.state.value)
        if result.outcome == Outcome.RESUMED:
            return resume_json(session, result.case)
        return run_pipeline(session, result.case, field, uploads)

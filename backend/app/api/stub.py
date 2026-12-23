"""Every endpoint of docs/contracts/openapi.yaml, answering with its example response.

STUB (Day 5): nothing here reads the request, touches the database or runs the model.
Each function returns the first example of its 200/201 response from openapi.yaml, so
the app (D) can talk to the real server today. A6 replaces the bodies one by one with
real logic (real now: /health/diagnose in app/api/diagnose.py, /health/answer and /health/cases in app/api/answer.py, /health/plan in app/api/plan.py); the paths, methods and status codes already match the contract.
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.contract import example_response

router = APIRouter()


def contract_example(operation_id: str) -> JSONResponse:
    status, body = example_response(operation_id)
    return JSONResponse(content=body, status_code=status)


# Registration


@router.post("/farmers", tags=["Registration"], status_code=201)
def create_farmer() -> JSONResponse:
    return contract_example("createFarmer")


@router.post("/fields", tags=["Registration"], status_code=201)
def create_field() -> JSONResponse:
    return contract_example("createField")


# Health


@router.post("/health/symptoms", tags=["Health"])
def diagnose_from_symptoms() -> JSONResponse:
    return contract_example("diagnoseFromSymptoms")


@router.post("/health/followup", tags=["Health"])
def submit_followup() -> JSONResponse:
    return contract_example("submitFollowup")


@router.post("/health/escalate", tags=["Health"])
def escalate() -> JSONResponse:
    return contract_example("escalate")

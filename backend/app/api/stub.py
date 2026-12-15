"""Every endpoint of docs/contracts/openapi.yaml, answering with its example response.

STUB (Day 5): nothing here reads the request, touches the database or runs the model.
Each function returns the first example of its 200/201 response from openapi.yaml, so
the app (D) can talk to the real server today. A6 replaces the bodies one by one with
real logic; the paths, methods and status codes already match the contract.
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


@router.post("/health/diagnose", tags=["Health"])
def diagnose() -> JSONResponse:
    return contract_example("diagnose")


@router.post("/health/answer", tags=["Health"])
def answer_question() -> JSONResponse:
    return contract_example("answerQuestion")


@router.post("/health/symptoms", tags=["Health"])
def diagnose_from_symptoms() -> JSONResponse:
    return contract_example("diagnoseFromSymptoms")


@router.post("/health/plan/{case_id}", tags=["Health"])
def create_plan(case_id: str) -> JSONResponse:
    return contract_example("createPlan")


@router.get("/health/plan/{case_id}", tags=["Health"])
def get_plan(case_id: str) -> JSONResponse:
    return contract_example("getPlan")


@router.post("/health/followup", tags=["Health"])
def submit_followup() -> JSONResponse:
    return contract_example("submitFollowup")


@router.post("/health/escalate", tags=["Health"])
def escalate() -> JSONResponse:
    return contract_example("escalate")


@router.get("/health/cases/{case_id}", tags=["Health"])
def get_case(case_id: str) -> JSONResponse:
    return contract_example("getCase")

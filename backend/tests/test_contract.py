"""Every endpoint in docs/contracts/openapi.yaml exists and answers in the contract's shape.

The list of endpoints comes from openapi.yaml itself, so when the contract gains an
endpoint this test fails until the server has it too. Each response is validated
against the schema the contract gives for its status code (including plan.schema.json).

No database or model needed: TestClient(app) without "with" skips the startup code.
"""

import json
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from app.contract import CONTRACTS_DIR, load_openapi, operations, resolve
from app.main import app

# A made-up address for openapi.yaml, so "./plan.schema.json" resolves to the $id that
# plan.schema.json declares for itself (https://krishimitra.local/contracts/plan.schema.json).
OPENAPI_URI = "https://krishimitra.local/contracts/openapi.yaml"

SPEC = load_openapi()
OPERATIONS = operations(SPEC)
PLAN_SCHEMA = json.loads((CONTRACTS_DIR / "plan.schema.json").read_text(encoding="utf-8"))
REGISTRY = Registry().with_resources(
    [
        (OPENAPI_URI, Resource(contents=SPEC, specification=DRAFT202012)),
        (PLAN_SCHEMA["$id"], Resource.from_contents(PLAN_SCHEMA)),
    ]
)
client = TestClient(app)


def pointer(*parts: str) -> str:
    """JSON pointer: "/" inside a part is written "~1" (so /farmers -> ~1farmers)."""
    return "".join("/" + p.replace("~", "~0").replace("/", "~1") for p in parts)


def fill_path(path: str, op: dict[str, Any]) -> str:
    """/health/cases/{case_id} -> /health/cases/<the parameter's example>."""
    params = {p["name"]: p for p in (resolve(SPEC, p) for p in op.get("parameters", []))}
    return re.sub(r"\{(\w+)\}", lambda m: str(params[m.group(1)]["example"]), path)


def send(method: str, url: str, op: dict[str, Any]):
    """Send the request body example from the contract (JSON or multipart form)."""
    content = op.get("requestBody", {}).get("content", {})
    if "application/json" in content:
        body = next(iter(content["application/json"]["examples"].values()))["value"]
        return client.request(method, url, json=body)
    if "multipart/form-data" in content:
        example = next(iter(content["multipart/form-data"]["examples"].values()))["value"]
        data = {k: json.dumps(v) if isinstance(v, dict) else str(v) for k, v in example.items()
                if k not in ("photos", "photo")}
        photo_field = "photos" if "photos" in example else "photo"
        files = [(photo_field, ("leaf.jpg", b"\xff\xd8\xff\xd9", "image/jpeg"))]
        return client.request(method, url, data=data, files=files)
    return client.request(method, url)


# Endpoints that are real now: they need the database, the model and a real photo, so their
# contract tests live next to their other tests (test_diagnose.py validates every response
# against the same schemas; test_answer.py does the same for answerQuestion and getCase,
# test_plan.py for createPlan and getPlan, test_followup.py for submitFollowup).
# test_server_has_every_contract_endpoint still covers them.
REAL_ENDPOINTS = {"diagnose", "answerQuestion", "getCase", "createPlan", "getPlan", "submitFollowup"}


@pytest.mark.parametrize("operation_id", sorted(set(OPERATIONS) - REAL_ENDPOINTS))
def test_endpoint_matches_contract(operation_id: str) -> None:
    method, path, op = OPERATIONS[operation_id]

    response = send(method, fill_path(path, op), op)

    if response.status_code in (404, 405) and "error_code" not in response.text:
        pytest.fail(f"{method} {path} ({operation_id}) is missing from the server")
    code = str(response.status_code)
    assert code in op["responses"], f"{method} {path} returned {code}, not a status in the contract"
    assert code.startswith("2"), f"{method} {path} returned {code}: {response.text}"

    schema_pointer = pointer("paths", path, method.lower(), "responses", code,
                             "content", "application/json", "schema")
    validator = Draft202012Validator(
        {"$ref": OPENAPI_URI + "#" + schema_pointer},
        registry=REGISTRY,
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )
    errors = [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"
              for e in validator.iter_errors(response.json())]
    assert not errors, f"{method} {path} response breaks the contract:\n" + "\n".join(errors)


def test_server_has_every_contract_endpoint() -> None:
    """One list of everything missing, easier to read than ten failures."""
    # app.openapi() is the server's own list of endpoints (what /docs shows).
    served = {(m.upper(), path) for path, item in app.openapi()["paths"].items() for m in item}
    wanted = {(method, path) for method, path, _ in OPERATIONS.values()}

    assert not wanted - served, f"Missing endpoints: {sorted(wanted - served)}"


def test_contract_lists_the_expected_endpoints() -> None:
    """Guards the test itself: if openapi.yaml failed to load, the tests above would find nothing."""
    assert len(OPERATIONS) >= 10  # 10 in openapi 0.1.0-draft

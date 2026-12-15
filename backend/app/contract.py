"""Read docs/contracts/openapi.yaml, the API contract shared with C and D.

The stub endpoints (app/api/stub.py) return the example responses written in that
file, so the real server answers exactly like the Prism mock until A6 adds the logic.
The contract is read-only: we load it, never copy numbers out of it by hand.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.config import REPO_ROOT

CONTRACTS_DIR = REPO_ROOT / "docs" / "contracts"
OPENAPI_PATH = CONTRACTS_DIR / "openapi.yaml"
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


class _JsonLikeLoader(yaml.SafeLoader):
    """SafeLoader that keeps dates as text. Plain YAML turns 2026-12-04 into a Python date,
    which is not JSON; in the contract every date is a JSON string."""


_JsonLikeLoader.yaml_implicit_resolvers = {
    first: [(tag, regexp) for tag, regexp in resolvers if tag != "tag:yaml.org,2002:timestamp"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


@lru_cache
def load_openapi(path: Path = OPENAPI_PATH) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        return yaml.load(f, Loader=_JsonLikeLoader)  # a SafeLoader subclass, so safe


def resolve(spec: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    """Follow a local '$ref: #/components/...' to the object it points to."""
    while "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/"):
            raise ValueError(f"Only local $ref can be followed here, got {ref}")
        node = spec
        for part in ref[2:].split("/"):
            node = node[part]
    return node


def operations(spec: dict[str, Any] | None = None) -> dict[str, tuple[str, str, dict[str, Any]]]:
    """operationId -> (HTTP method, path, operation) for every operation in the contract."""
    spec = spec or load_openapi()
    return {
        op["operationId"]: (method.upper(), path, op)
        for path, item in spec["paths"].items()
        for method, op in item.items()
        if method in HTTP_METHODS
    }


def success_response(operation_id: str) -> tuple[int, dict[str, Any]]:
    """The operation's first 2xx response: (status code, its application/json part)."""
    spec = load_openapi()
    _, _, op = operations(spec)[operation_id]
    for code, response in op["responses"].items():
        if str(code).startswith("2"):
            return int(code), resolve(spec, response)["content"]["application/json"]
    raise KeyError(f"{operation_id} has no 2xx response in openapi.yaml")


def example_response(operation_id: str) -> tuple[int, Any]:
    """(status code, body) of the first example of the operation's success response."""
    status, media = success_response(operation_id)
    first = next(iter(media["examples"].values()))
    return status, resolve(load_openapi(), first)["value"]

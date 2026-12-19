"""Make C's engine importable: ``import engine`` and ``import engine_interface``.

The engine lives in ``<repo>/engine`` (not inside ``backend/``) and imports the contract
modules by their plain names, so the repo root and ``docs/contracts`` must be on
``sys.path``. Import this module before importing anything from ``engine``.
"""

import sys

from app.config import REPO_ROOT
from app.contract import CONTRACTS_DIR
from app.engine_contract import engine_interface  # noqa: F401  (registers "engine_interface" first)

for _p in (REPO_ROOT, CONTRACTS_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

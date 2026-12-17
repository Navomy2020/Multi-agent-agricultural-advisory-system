"""Load docs/contracts/engine_interface.py (C's engine contract) as a module.

The contract file is read-only and lives outside the backend package, so it is
loaded from its path instead of being copied. It is registered in sys.modules as
"engine_interface", the same name C's own tests use, so the classes (Ask,
Confirm, Escalate, ...) are the same objects everywhere.
"""

import importlib.util
import sys
from types import ModuleType

from app.contract import CONTRACTS_DIR

MODULE_NAME = "engine_interface"


def _load() -> ModuleType:
    if MODULE_NAME in sys.modules:
        return sys.modules[MODULE_NAME]
    spec = importlib.util.spec_from_file_location(MODULE_NAME, CONTRACTS_DIR / "engine_interface.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE_NAME] = module  # before exec: dataclasses look the module up by name
    spec.loader.exec_module(module)
    return module


engine_interface = _load()

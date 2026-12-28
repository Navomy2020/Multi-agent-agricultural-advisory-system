"""Engine v1.1: version label, old saved states, recommended thresholds."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from engine.engine import ENGINE_VERSION, KrishimitraEngine
from engine.knowledge import InMemoryKnowledgeRepo
from engine.sim.v1_1 import load_recommended
from engine_interface import CnnOutput, Context, EngineConfig, EngineState

ROOT = Path(__file__).resolve().parents[2]
SAVED = json.loads((Path(__file__).parent / "fixtures" / "state_engine_0_2.json").read_text("utf-8"))
CTX = Context(date.fromisoformat(SAVED["sowing_date"]), SAVED["season"], None, date.fromisoformat(SAVED["today"]))
CFG = EngineConfig(confirm_threshold=SAVED["confirm_threshold"])


@pytest.fixture(scope="module")
def table():
    return InMemoryKnowledgeRepo(ROOT / "knowledge" / "likelihoods.csv")


def test_new_states_say_1_1(table) -> None:
    assert ENGINE_VERSION == "krishimitra-engine-1.1"
    eng = KrishimitraEngine()
    ids = sorted(table.diseases())
    photo = eng.start(CnnOutput({d: 1 / len(ids) for d in ids}, False), CTX, table, EngineConfig())
    for step in (photo, eng.start_symptom_only(CTX, table, EngineConfig())):
        assert step.state.engine_version == "krishimitra-engine-1.1"
        assert json.loads(step.state.to_json())["engine_version"] == "krishimitra-engine-1.1"


def test_the_fixture_is_a_real_0_2_state() -> None:
    assert SAVED["saved_state"]["engine_version"] == "krishimitra-engine-0.2"


# "0.2" is the label the engine really wrote before 1.1; "1.0" was never written.
@pytest.mark.parametrize("version", ["krishimitra-engine-0.2", "krishimitra-engine-1.0"])
def test_old_saved_state_loads_and_goes_on_as_before(version: str, table) -> None:
    text = json.dumps({**SAVED["saved_state"], "engine_version": version})
    state = EngineState.from_json(text)
    assert (state.engine_version, state.status) == (version, "open")
    step = KrishimitraEngine().answer(state, SAVED["question_id"], SAVED["option_id"], table, CFG, ctx=CTX)
    want = SAVED["next_state"]
    assert type(step).__name__ == SAVED["next_step"]
    assert step.state.posterior == pytest.approx(want["posterior"], abs=1e-9)
    assert (list(step.state.asked), step.state.status) == (want["asked"], want["status"])
    # The case keeps the label of the version that started it.
    assert step.state.engine_version == version


def test_recommended_thresholds() -> None:
    """confirm_threshold is provisional, so only its range is checked: a change to 0.95
    needs one edit in recommended_thresholds.yaml and none here."""
    t = load_recommended()
    assert EngineConfig().confirm_threshold <= t.confirm_threshold <= 1
    assert (t.max_questions, t.min_info_gain_bits, t.ood_max_prob) == (3, 0.02, 0.40)
    assert t.cfg() == EngineConfig(t.confirm_threshold, 3, 0.40, 0.02)
    # Options (a) and (b) off: covered by test_c5.test_options_are_off_in_the_config_file.


def test_a_misspelt_threshold_is_rejected(tmp_path: Path) -> None:
    f = tmp_path / "t.yaml"
    f.write_text("confirm_treshold: 0.97\n", "utf-8")
    with pytest.raises(TypeError):
        load_recommended(f)

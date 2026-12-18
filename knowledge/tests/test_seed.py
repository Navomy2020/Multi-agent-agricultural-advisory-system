"""Tests for knowledge/seed.py.

* One small broken sheet set per validation rule: each must be refused.
* The real sheets load into a real PostgreSQL, and a second run changes nothing.

The database tests use their own database "krishimitra_test_seed" on the
DATABASE_URL server (dropped, recreated and migrated with "alembic upgrade
head"). The dev database is never touched. Start the server first:
docker compose up -d
"""

import csv
import json
import sys
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

KNOWLEDGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KNOWLEDGE))
sys.path.insert(0, str(KNOWLEDGE.parent / "backend"))
import seed
from alembic import command
from alembic.config import Config
from app.config import get_settings
from app.db import session as db_session
from app.db.models import Case, CaseState, Disease, Farmer, Field
from app.db.session import sqlalchemy_url
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

TEST_DB = "krishimitra_test_seed"

# -----------------------------------------------------------------------------
# A small, valid sheet set: 2 classes, 1 question (2 options + not_sure)
# -----------------------------------------------------------------------------
GOOD = {
    "diseases": [
        {
            "id": "blast",
            "name_en": "Rice Blast",
            "name_ml": "",
            "pathogen": "Pyricularia grisea",
            "plant_part": "leaf",
            "pop_ref": "KAU-POP p.32",
        },
        {
            "id": "normal",
            "name_en": "Healthy Leaf",
            "name_ml": "",
            "pathogen": "",
            "plant_part": "",
            "pop_ref": "",
        },
    ],
    "questions": [
        {
            "id": "q_a",
            "text_key": "q.a",
            "image_hint_url": "",
            "separates": "blast;normal",
            "evidence_ref": "KAU-POP p.32",
            "stages": "seedling;vegetative",
        },
    ],
    "question_options": [
        {
            "question_id": "q_a",
            "option_id": "x",
            "label_key": "opt.a.x",
            "image_hint_url": "",
        },
        {
            "question_id": "q_a",
            "option_id": "y",
            "label_key": "opt.a.y",
            "image_hint_url": "",
        },
        {
            "question_id": "q_a",
            "option_id": "not_sure",
            "label_key": "common.not_sure",
            "image_hint_url": "",
        },
    ],
    "likelihoods": [
        {
            "disease_id": d,
            "question_id": "q_a",
            "option_id": o,
            "level": lvl,
            "pop_ref": "KAU-POP p.32",
            "evidence_note": "test",
            "reviewed_by": "",
        }
        for d, o, lvl in [
            ("blast", "x", "often"),
            ("blast", "y", "rarely"),
            ("blast", "not_sure", "sometimes"),
            ("normal", "x", "rarely"),
            ("normal", "y", "always"),
            ("normal", "not_sure", "sometimes"),
        ]
    ],
    "treatments": [
        {
            "id": "tr_1",
            "disease_id": "blast",
            "type": "chemical",
            "application": "spray",
            "product": "Isoprothiolane 40 EC",
            "rate_per_l": "",
            "rate_per_ha": "750",
            "rate_per_ha_max": "",
            "rate_unit": "ml",
            "water_l_per_ha": "",
            "repeat_days": "",
            "phi_days": "",
            "stage_min": "",
            "stage_max": "",
            "organic": "",
            "pop_ref": "KAU-POP p.35",
            "reviewed_by": "",
            "notes": "",
        },
    ],
    "preventive_measures": [
        {
            "id": "pv_1",
            "disease_id": "blast",
            "text_key": "plan.prev.blast.x",
            "pop_ref": "KAU-POP p.15",
        },
    ],
}
KEYS_B = {
    "q.a": "Question A?",
    "opt.a.x": "X",
    "opt.a.y": "Y",
    "plan.prev.blast.x": "Do X.",
}
KEYS_D = {"common.not_sure": "Not sure", "other.key": "D key"}


def write_set(
    folder: Path, sheets: dict, keys_b: dict, keys_d: dict, classes: list[str]
) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in sheets.items():
        with (folder / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    for fname, keys in (("keys_b.yaml", keys_b), ("keys_d.yaml", keys_d)):
        text = "".join(f'{k}:\n  owner: B\n  en: "{v}"\n' for k, v in keys.items())
        (folder / fname).write_text(text, encoding="utf-8")
    (folder / "class_names.json").write_text(json.dumps(classes), encoding="utf-8")
    return {
        "data_dir": folder,
        "class_names": folder / "class_names.json",
        "keys_b": folder / "keys_b.yaml",
        "keys_d": folder / "keys_d.yaml",
    }


def check(
    tmp_path: Path, change=None, keys_b=None, classes=("blast", "normal")
) -> seed.Result:
    sheets = json.loads(json.dumps(GOOD))  # deep copy
    if change:
        change(sheets)
    paths = write_set(
        tmp_path,
        sheets,
        keys_b if keys_b is not None else KEYS_B,
        KEYS_D,
        list(classes),
    )
    return seed.load_and_check(**paths)


def row(sheets, name, **match):
    return next(r for r in sheets[name] if all(r[k] == v for k, v in match.items()))


# -----------------------------------------------------------------------------
# The small set is valid, and p follows DECISIONS.md #7 over the real options
# -----------------------------------------------------------------------------
def test_small_valid_set_passes(tmp_path):
    res = check(tmp_path)
    assert res.errors == []
    p = {(r["disease_id"], r["option_id"]): r["p"] for r in res.tables["likelihoods"]}
    # blast: often 0.6, rarely 0.05 -> 0.6/0.65, 0.05/0.65 (not_sure excluded)
    assert p[("blast", "x")] == Decimal("0.92308") and p[("blast", "y")] == Decimal(
        "0.07692"
    )
    assert p[("blast", "x")] + p[("blast", "y")] == 1
    assert p[("blast", "not_sure")] == p[("normal", "not_sure")] == seed.NOT_SURE_P
    assert res.tables["questions"][0]["stages"] == ["seedling", "vegetative"]


# -----------------------------------------------------------------------------
# One broken set per rule: each must be refused
# -----------------------------------------------------------------------------
def drop_likelihood(s):
    s["likelihoods"] = [
        r
        for r in s["likelihoods"]
        if not (r["disease_id"] == "normal" and r["option_id"] == "y")
    ]


def one_real_option(s):  # p would be 1
    s["question_options"] = [o for o in s["question_options"] if o["option_id"] != "y"]
    s["likelihoods"] = [r for r in s["likelihoods"] if r["option_id"] != "y"]


BROKEN = {
    "disease missing from the sheet": (
        lambda s: s["diseases"].pop(),
        {},
        "classes missing",
    ),
    "disease not in class_names.json": (
        lambda s: s["diseases"].append({**GOOD["diseases"][0], "id": "sheath_blight"}),
        {},
        "not in class_names.json",
    ),
    "likelihood row missing": (drop_likelihood, {}, "row missing for (normal, q_a, y)"),
    "p would be 1 (one real option)": (one_real_option, {}, "strictly between 0 and 1"),
    "not_sure level differs": (
        lambda s: row(
            s, "likelihoods", disease_id="normal", option_id="not_sure"
        ).update(level="often"),
        {},
        "'not_sure' has different levels",
    ),
    "unknown level word": (
        lambda s: row(s, "likelihoods", disease_id="blast", option_id="x").update(
            level="usually"
        ),
        {},
        "level 'usually'",
    ),
    "treatment without pop_ref": (
        lambda s: s["treatments"][0].update(pop_ref=""),
        {},
        "pop_ref is empty",
    ),
    "dose without unit": (
        lambda s: s["treatments"][0].update(rate_unit=""),
        {},
        "rate_unit is empty",
    ),
    "question key missing": (
        lambda s: s["questions"][0].update(text_key="q.missing"),
        {},
        "'q.missing' not in message_keys_b.yaml",
    ),
    "option key missing": (
        lambda s: row(s, "question_options", option_id="x").update(
            label_key="opt.a.missing"
        ),
        {},
        "'opt.a.missing' not in message_keys_b.yaml",
    ),
    "option key without English": (
        None,
        {"opt.a.x": ""},
        "'opt.a.x' has no English text",
    ),
    "question without stages": (
        lambda s: s["questions"][0].update(stages=""),
        {},
        "stages is empty",
    ),
    "unknown stage name": (
        lambda s: s["questions"][0].update(stages="seedling;flowering"),
        {},
        "unknown stage names ['flowering']",
    ),
}


@pytest.mark.parametrize("case", list(BROKEN), ids=list(BROKEN))
def test_broken_sheet_is_refused(tmp_path, case):
    change, key_override, expected = BROKEN[case]
    keys = {**KEYS_B, **key_override}
    res = check(tmp_path, change, keys_b=keys)
    assert res.errors, f"{case}: not refused"
    assert any(expected in e for e in res.errors), res.errors


def test_sum_check_catches_a_bad_total():
    # add_probabilities always makes the total 1; check_p is the guard behind it.
    res = seed.Result()
    seed.check_p(
        res,
        "blast",
        "q_a",
        [
            {"option_id": "x", "p": Decimal("0.5")},
            {"option_id": "y", "p": Decimal("0.4")},
        ],
    )
    assert any("sums to 0.9" in e for e in res.errors)


def test_all_errors_are_listed_together(tmp_path):
    def two_faults(s):
        s["treatments"][0].update(pop_ref="", rate_unit="")

    res = check(tmp_path, two_faults)
    assert any("pop_ref is empty" in e for e in res.errors)
    assert any("rate_unit is empty" in e for e in res.errors)


def test_main_refuses_and_writes_nothing(tmp_path, capsys):
    # A broken copy of the real sheets: main() stops before it ever opens the database.
    data = tmp_path / "data"
    data.mkdir()
    for f in KNOWLEDGE.glob("*.csv"):
        (data / f.name).write_text(
            f.read_text(encoding="utf-8").replace(",KAU-POP p.35,", ",,", 1),
            encoding="utf-8",
        )
    assert seed.main(["--data", str(data)]) == 1
    assert "nothing was written" in capsys.readouterr().err


def test_real_sheets_pass_the_checks():
    res = seed.load_and_check()
    assert res.errors == []


# -----------------------------------------------------------------------------
# Real database
# -----------------------------------------------------------------------------
@pytest.fixture(scope="module")
def test_db_url() -> Iterator[str]:
    admin_url = get_settings().database_url
    server, _, dbname = admin_url.rpartition("/")
    assert dbname != TEST_DB, "DATABASE_URL must not point at the test database"
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {TEST_DB}")
    cfg = Config(str(seed.ROOT / "backend" / "alembic.ini"))
    cfg.attributes["database_url"] = sqlalchemy_url(f"{server}/{TEST_DB}")
    command.upgrade(cfg, "head")
    yield f"{server}/{TEST_DB}"
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")


@pytest.fixture
def seed_db(test_db_url, monkeypatch) -> Iterator[str]:
    """Point get_session() (via DATABASE_URL) at the test database."""

    def clear():
        get_settings.cache_clear()
        db_session._session_factory.cache_clear()
        db_session.get_engine.cache_clear()

    monkeypatch.setenv("DATABASE_URL", test_db_url)
    clear()
    yield sqlalchemy_url(test_db_url)
    db_session.get_engine().dispose()
    monkeypatch.undo()
    clear()


def snapshot(url: str) -> dict[str, list[tuple]]:
    """Every knowledge row, without timestamps, in key order."""
    engine = create_engine(url)
    out = {}
    with Session(engine) as s:
        for name, model in seed.MODELS.items():
            cols = [
                c
                for c in model.__table__.columns
                if c.name not in ("created_at", "updated_at")
            ]
            pk = list(model.__table__.primary_key.columns)
            out[name] = [tuple(r) for r in s.execute(select(*cols).order_by(*pk))]
    engine.dispose()
    return out


def test_real_sheets_load(seed_db, capsys):
    assert seed.main([]) == 0
    out = capsys.readouterr().out
    assert "Loaded into the database" in out

    res = seed.load_and_check()
    db = snapshot(seed_db)
    assert {k: len(v) for k, v in db.items()} == seed.sheet_counts(res)

    # p is stored, strictly inside (0, 1), and the real options of each group sum to 1.
    totals: dict[tuple, Decimal] = {}
    for disease, question, option, level, p, _pop, _rev in db["likelihoods"]:
        assert Decimal(0) < p < Decimal(1)
        if option != seed.NOT_SURE:
            totals[(disease, question)] = (
                totals.get((disease, question), Decimal(0)) + p
            )
        else:
            assert p == seed.NOT_SURE_P
    assert all(abs(t - 1) <= seed.SUM_TOLERANCE for t in totals.values())
    stages = {r[0]: r[-1] for r in db["symptom_questions"]}
    assert stages["q_shoot_pull"] == ["seedling", "vegetative"]
    assert stages["q_lesion_location"] == [
        "seedling",
        "vegetative",
        "reproductive",
        "ripening",
    ]


def test_rerun_changes_nothing(seed_db):
    assert seed.main([]) == 0
    first = snapshot(seed_db)
    assert seed.main([]) == 0
    assert snapshot(seed_db) == first


def test_database_error_rolls_back_everything(seed_db, capsys, monkeypatch):
    """A disease still used by a case cannot be removed: the whole run is undone."""
    assert seed.main([]) == 0
    before = snapshot(seed_db)

    engine = create_engine(seed_db)
    with Session(engine) as s, s.begin():
        farmer = Farmer(phone="+910000000001", district="Palakkad")
        s.add(farmer)
        s.flush()
        fld = Field(
            farmer_id=farmer.id,
            lat=Decimal("10.786"),
            lon=Decimal("76.654"),
            area_ha=Decimal("0.5"),
        )
        s.add(fld)
        s.flush()
        s.add(Case(field_id=fld.id, state=CaseState.CONFIRMED, diagnosis="hispa"))

    # Checked sheets with hispa dropped after the checks: the DB refuses (RESTRICT) mid-run,
    # after the knowledge tables were already cleared in the same transaction.
    real = seed.load_and_check
    monkeypatch.setattr(seed, "load_and_check", lambda d: _without_hispa(real(d)))
    assert seed.main([]) == 1
    assert "rolled back" in capsys.readouterr().err
    assert snapshot(seed_db) == before

    with Session(engine) as s, s.begin():  # leave the test database as we found it
        s.query(Case).delete()
        s.query(Field).delete()
        s.query(Farmer).delete()
        assert s.get(Disease, "hispa") is not None
    engine.dispose()


def _without_hispa(res: seed.Result) -> seed.Result:
    t = res.tables
    t["diseases"] = [r for r in t["diseases"] if r["id"] != "hispa"]
    for name in ("likelihoods", "treatments", "preventive_measures"):
        t[name] = [r for r in t[name] if r["disease_id"] != "hispa"]
    return res

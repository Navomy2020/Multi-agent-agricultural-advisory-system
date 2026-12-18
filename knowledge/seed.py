"""Load Member B's knowledge sheets (knowledge/*.csv) into PostgreSQL, or refuse.

    .venv\\Scripts\\python knowledge\\seed.py --dry-run     # check only, writes nothing
    .venv\\Scripts\\python knowledge\\seed.py               # check, then load

* Everything is checked first. All errors are printed as one list, and if
  there is even one, nothing is written.
* One transaction (app.db.session.get_session): any database error rolls
  back everything.
* Safe to re-run: the knowledge tables are cleared and reloaded inside the
  transaction, so two runs give the same rows. Diseases are upserted, not
  wiped, because cases.confirmed_disease_id points at them (ON DELETE
  RESTRICT). Farmer and case tables are never touched.
* Levels become p by DECISIONS.md #7 (weights 0.9 / 0.6 / 0.3 / 0.05,
  divided by their sum, 5 dp, remainder on the largest option), normalised
  over the REAL options only. not_sure rows are stored with their level and
  p = 0.5 for every class; the engine skips the update for option_id
  'not_sure' (GAPS.md G55).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))  # Member A's package: app.db.*

import yaml
from app.db.models import (
    ApplicationMethod,
    CropStage,
    Disease,
    Likelihood,
    PlantPart,
    PreventiveMeasure,
    QuestionOption,
    SymptomQuestion,
    Treatment,
    TreatmentType,
)
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

DATA_DIR = ROOT / "knowledge"
CLASS_NAMES = ROOT / "disease_classifier_v1" / "class_names.json"
KEYS_B = ROOT / "docs" / "contracts" / "message_keys_b.yaml"
KEYS_D = (
    ROOT / "docs" / "contracts" / "message_keys.yaml"
)  # only for common.* keys (common.not_sure)

WEIGHTS = {
    "always": Decimal("0.9"),
    "often": Decimal("0.6"),
    "sometimes": Decimal("0.3"),
    "rarely": Decimal("0.05"),
}
FIVE_DP = Decimal("0.00001")
SUM_TOLERANCE = Decimal("0.0001")  # DECISIONS.md #7
NOT_SURE = "not_sure"
NOT_SURE_P = Decimal("0.5")  # same for every class, so it cannot move the posterior

# CSV file -> (primary key, required columns). Extra columns (evidence_note, notes) stay in the CSV.
SHEETS = {
    "diseases": (
        ["id"],
        ["id", "name_en", "name_ml", "pathogen", "plant_part", "pop_ref"],
    ),
    "questions": (
        ["id"],
        ["id", "text_key", "image_hint_url", "separates", "evidence_ref", "stages"],
    ),
    "question_options": (
        ["question_id", "option_id"],
        ["question_id", "option_id", "label_key", "image_hint_url"],
    ),
    "likelihoods": (
        ["disease_id", "question_id", "option_id"],
        ["disease_id", "question_id", "option_id", "level", "pop_ref", "reviewed_by"],
    ),
    "treatments": (
        ["id"],
        [
            "id",
            "disease_id",
            "type",
            "application",
            "product",
            "rate_per_l",
            "rate_per_ha",
            "rate_per_ha_max",
            "rate_unit",
            "water_l_per_ha",
            "repeat_days",
            "phi_days",
            "stage_min",
            "stage_max",
            "organic",
            "pop_ref",
            "reviewed_by",
        ],
    ),
    "preventive_measures": (["id"], ["id", "disease_id", "text_key", "pop_ref"]),
}
DECIMAL_COLS = ("rate_per_l", "rate_per_ha", "rate_per_ha_max", "water_l_per_ha")
INT_COLS = ("repeat_days", "phi_days", "stage_min", "stage_max")
DOSE_COLS = ("rate_per_l", "rate_per_ha", "rate_per_ha_max")


@dataclass
class Result:
    tables: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# -----------------------------------------------------------------------------
# Reading
# -----------------------------------------------------------------------------
def read_sheet(
    path: Path, key: list[str], required: list[str], res: Result
) -> list[dict]:
    """Rows as dicts with empty cells as None; '_line' is the CSV line number."""
    name = path.name
    if not path.is_file():
        res.errors.append(f"{name}: file not found")
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in required if c not in (reader.fieldnames or [])]
        if missing:
            res.errors.append(f"{name}: missing columns {missing}")
            return []
        rows, seen = [], set()
        for line, raw in enumerate(reader, start=2):
            if None in raw or any(v is None for v in raw.values()):
                res.errors.append(f"{name} line {line}: wrong number of cells")
                continue
            row = {k: (v.strip() or None) for k, v in raw.items()}
            row["_line"] = line
            pk = tuple(row[c] for c in key)
            if None in pk:
                res.errors.append(f"{name} line {line}: empty key {pk}")
                continue
            if pk in seen:
                res.errors.append(f"{name} line {line}: repeated key {pk}")
                continue
            seen.add(pk)
            rows.append(row)
    return rows


def read_keys(path_b: Path, path_d: Path, res: Result) -> dict[str, str]:
    """key -> English text. B keys from message_keys_b.yaml; only common.* from D's file."""
    keys: dict[str, str] = {}
    for path, only_common in ((path_b, False), (path_d, True)):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as e:
            res.errors.append(f"{path.name}: cannot read ({e})")
            continue
        for k, v in data.items():
            if only_common and not str(k).startswith("common."):
                continue
            en = v.get("en") if isinstance(v, dict) else None
            keys[str(k)] = en.strip() if isinstance(en, str) else ""
    return keys


# -----------------------------------------------------------------------------
# Checks
# -----------------------------------------------------------------------------
def check_key(res: Result, where: str, key: str | None, keys: dict[str, str]) -> None:
    if key is None:
        res.errors.append(f"{where}: empty message key")
    elif key not in keys:
        res.errors.append(f"{where}: message key '{key}' not in message_keys_b.yaml")
    elif not keys[key]:
        res.errors.append(f"{where}: message key '{key}' has no English text (en)")


def to_decimal(res: Result, where: str, value: str | None) -> Decimal | None:
    if value is None:
        return None
    try:
        d = Decimal(value)
    except InvalidOperation:
        res.errors.append(f"{where}: '{value}' is not a number")
        return None
    if not d.is_finite():
        res.errors.append(f"{where}: '{value}' is not a number")
        return None
    return d


def to_int(res: Result, where: str, value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        res.errors.append(f"{where}: '{value}' is not a whole number")
        return None


def check_diseases(res: Result, rows: list[dict], classes: list[str]) -> None:
    ids = [r["id"] for r in rows]
    missing = sorted(set(classes) - set(ids))
    extra = sorted(set(ids) - set(classes))
    if missing:
        res.errors.append(
            f"diseases.csv: classes missing (in class_names.json, not in the sheet): {missing}"
        )
    if extra:
        res.errors.append(f"diseases.csv: ids not in class_names.json: {extra}")
    parts = {p.value for p in PlantPart}
    for r in rows:
        w = f"diseases.csv line {r['_line']}"
        if not r["name_en"]:
            res.errors.append(f"{w}: name_en is empty")
        if r["plant_part"] is None and r["id"] != "normal":
            res.errors.append(
                f"{w}: plant_part is empty (only 'normal' may leave it empty)"
            )
        elif r["plant_part"] is not None and r["plant_part"] not in parts:
            res.errors.append(
                f"{w}: plant_part '{r['plant_part']}' not one of {sorted(parts)}"
            )


def check_questions(
    res: Result, rows: list[dict], disease_ids: set[str], keys: dict[str, str]
) -> None:
    stage_names = [s.value for s in CropStage]
    for r in rows:
        w = f"questions.csv line {r['_line']} ({r['id']})"
        check_key(res, w + " text_key", r["text_key"], keys)
        r["separates"] = r["separates"].split(";") if r["separates"] else []
        bad = [d for d in r["separates"] if d not in disease_ids]
        if bad:
            res.errors.append(f"{w}: separates unknown diseases {bad}")
        stages = [s.strip() for s in (r["stages"] or "").split(";") if s.strip()]
        if not stages:
            res.errors.append(
                f"{w}: stages is empty (give at least one of {stage_names})"
            )
        bad = [s for s in stages if s not in stage_names]
        if bad:
            res.errors.append(
                f"{w}: unknown stage names {bad} (allowed: {stage_names})"
            )
        if len(set(stages)) != len(stages):
            res.errors.append(f"{w}: a stage is repeated in '{r['stages']}'")
        r["stages"] = [CropStage(s) for s in stages if s in stage_names]


def check_options(
    res: Result, rows: list[dict], question_ids: set[str], keys: dict[str, str]
) -> None:
    per_question: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        w = f"question_options.csv line {r['_line']} ({r['question_id']}.{r['option_id']})"
        if r["question_id"] not in question_ids:
            res.errors.append(
                f"{w}: question '{r['question_id']}' not in questions.csv"
            )
        check_key(res, w + " label_key", r["label_key"], keys)
        per_question[r["question_id"]].append(r["option_id"])
    for q in sorted(question_ids):
        opts = per_question.get(q, [])
        if NOT_SURE not in opts:
            res.errors.append(f"question_options.csv: {q} has no '{NOT_SURE}' option")
        if len([o for o in opts if o != NOT_SURE]) < 2:
            res.errors.append(
                f"question_options.csv: {q} needs at least 2 options besides {NOT_SURE}"
            )


def check_likelihoods(
    res: Result, rows: list[dict], disease_ids: set[str], options: list[dict]
) -> None:
    valid_options = {(o["question_id"], o["option_id"]) for o in options}
    have = set()
    for r in rows:
        w = f"likelihoods.csv line {r['_line']} ({r['disease_id']}, {r['question_id']}, {r['option_id']})"
        if r["disease_id"] not in disease_ids:
            res.errors.append(f"{w}: disease not in diseases.csv")
        if (r["question_id"], r["option_id"]) not in valid_options:
            res.errors.append(f"{w}: option not in question_options.csv")
        if r["level"] not in WEIGHTS:
            res.errors.append(f"{w}: level '{r['level']}' not one of {list(WEIGHTS)}")
        have.add((r["disease_id"], r["question_id"], r["option_id"]))

    # Every disease x question x option row must exist.
    missing = [
        (d, q, o)
        for d in sorted(disease_ids)
        for (q, o) in sorted(valid_options)
        if (d, q, o) not in have
    ]
    for d, q, o in missing[:50]:
        res.errors.append(f"likelihoods.csv: row missing for ({d}, {q}, {o})")
    if len(missing) > 50:
        res.errors.append(
            f"likelihoods.csv: ... and {len(missing) - 50} more missing rows"
        )

    # not_sure must have the same level for every disease.
    levels: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        if r["option_id"] == NOT_SURE:
            levels[r["question_id"]].add(r["level"])
    for q, lv in sorted(levels.items()):
        if len(lv) > 1:
            res.errors.append(
                f"likelihoods.csv: {q} '{NOT_SURE}' has different levels across diseases: {sorted(lv)}"
            )


def add_probabilities(res: Result, rows: list[dict]) -> None:
    """p per DECISIONS.md #7, over the real options only; not_sure gets NOT_SURE_P."""
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        if r["option_id"] == NOT_SURE:
            r["p"] = NOT_SURE_P
        elif r["level"] in WEIGHTS:
            groups[(r["disease_id"], r["question_id"])].append(r)
    for (d, q), group in sorted(groups.items()):
        total = sum(WEIGHTS[r["level"]] for r in group)
        for r in group:
            r["p"] = (WEIGHTS[r["level"]] / total).quantize(FIVE_DP)
        biggest = max(group, key=lambda r: (r["p"], r["option_id"]))
        biggest["p"] += Decimal(1) - sum(r["p"] for r in group)
        check_p(res, d, q, group)


def check_p(res: Result, disease: str, question: str, group: list[dict]) -> None:
    for r in group:
        if not (Decimal(0) < r["p"] < Decimal(1)):
            res.errors.append(
                f"likelihoods: p = {r['p']} for ({disease}, {question}, {r['option_id']}); "
                "p must be strictly between 0 and 1 (a question needs 2+ real options)"
            )
    total = sum(r["p"] for r in group)
    if abs(total - 1) > SUM_TOLERANCE:
        res.errors.append(
            f"likelihoods: p sums to {total} for ({disease}, {question}), not 1"
        )


def check_treatments(res: Result, rows: list[dict], disease_ids: set[str]) -> None:
    types = {t.value for t in TreatmentType}
    methods = {m.value for m in ApplicationMethod}
    for r in rows:
        w = f"treatments.csv line {r['_line']} ({r['id']})"
        if r["disease_id"] not in disease_ids:
            res.errors.append(f"{w}: disease '{r['disease_id']}' not in diseases.csv")
        if not r["pop_ref"]:
            res.errors.append(
                f"{w}: pop_ref is empty (every treatment needs a KAU-POP reference)"
            )
        elif not r["pop_ref"].startswith("KAU-POP"):
            res.errors.append(f"{w}: pop_ref '{r['pop_ref']}' must cite KAU-POP")
        if r["type"] not in types:
            res.errors.append(f"{w}: type '{r['type']}' not one of {sorted(types)}")
        if r["application"] is not None and r["application"] not in methods:
            res.errors.append(
                f"{w}: application '{r['application']}' not one of {sorted(methods)}"
            )
        if r["type"] != "cultural" and (
            r["application"] is None or r["product"] is None
        ):
            res.errors.append(
                f"{w}: application and product are required unless type is cultural"
            )
        for c in DECIMAL_COLS:
            r[c] = to_decimal(res, f"{w} {c}", r[c])
            if r[c] is not None and r[c] < 0:
                res.errors.append(f"{w}: {c} is negative")
        for c in INT_COLS:
            r[c] = to_int(res, f"{w} {c}", r[c])
        doses = [c for c in DOSE_COLS if r[c] is not None]
        if doses and not r["rate_unit"]:
            res.errors.append(f"{w}: dose given in {doses} but rate_unit is empty")
        if r["rate_per_ha_max"] is not None and (
            r["rate_per_ha"] is None or r["rate_per_ha_max"] < r["rate_per_ha"]
        ):
            res.errors.append(
                f"{w}: rate_per_ha_max needs rate_per_ha and must be >= it"
            )
        if r["water_l_per_ha"] is not None and r["water_l_per_ha"] <= 0:
            res.errors.append(f"{w}: water_l_per_ha must be > 0")
        if r["repeat_days"] is not None and r["repeat_days"] <= 0:
            res.errors.append(f"{w}: repeat_days must be > 0")
        for c in ("phi_days", "stage_min", "stage_max"):
            if r[c] is not None and r[c] < 0:
                res.errors.append(f"{w}: {c} is negative")
        if (
            r["stage_min"] is not None
            and r["stage_max"] is not None
            and r["stage_min"] > r["stage_max"]
        ):
            res.errors.append(f"{w}: stage_min is after stage_max")
        organic = (r["organic"] or "").lower()
        if organic not in ("", "true", "false"):
            res.errors.append(
                f"{w}: organic '{r['organic']}' must be true, false or empty"
            )
        r["organic"] = {"true": True, "false": False}.get(organic)


def check_preventive(
    res: Result, rows: list[dict], disease_ids: set[str], keys: dict[str, str]
) -> None:
    for r in rows:
        w = f"preventive_measures.csv line {r['_line']} ({r['id']})"
        if r["disease_id"] not in disease_ids:
            res.errors.append(f"{w}: disease '{r['disease_id']}' not in diseases.csv")
        if not r["text_key"]:
            res.errors.append(f"{w}: text_key is empty")
        elif r["text_key"] not in keys:
            res.warnings.append(
                f"{w}: text_key '{r['text_key']}' not in message_keys_b.yaml"
            )


def load_and_check(
    data_dir: Path = DATA_DIR,
    class_names: Path = CLASS_NAMES,
    keys_b: Path = KEYS_B,
    keys_d: Path = KEYS_D,
) -> Result:
    """Read every sheet and run every check. Writes nothing."""
    res = Result()
    for name, (key, required) in SHEETS.items():
        res.tables[name] = read_sheet(data_dir / f"{name}.csv", key, required, res)
    try:
        classes = json.loads(class_names.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        res.errors.append(f"{class_names.name}: cannot read ({e})")
        classes = []
    keys = read_keys(keys_b, keys_d, res)

    t = res.tables
    disease_ids = {r["id"] for r in t["diseases"]}
    question_ids = {r["id"] for r in t["questions"]}
    check_diseases(res, t["diseases"], classes)
    check_questions(res, t["questions"], disease_ids, keys)
    check_options(res, t["question_options"], question_ids, keys)
    check_likelihoods(res, t["likelihoods"], disease_ids, t["question_options"])
    add_probabilities(res, t["likelihoods"])
    check_treatments(res, t["treatments"], disease_ids)
    check_preventive(res, t["preventive_measures"], disease_ids, keys)
    return res


# -----------------------------------------------------------------------------
# Writing
# -----------------------------------------------------------------------------
def _columns(model) -> list[str]:
    return [
        c.name
        for c in model.__table__.columns
        if c.name not in ("created_at", "updated_at")
    ]


def _rows(model, rows: list[dict]) -> list[dict]:
    cols = _columns(model)
    return [{c: r.get(c) for c in cols} for r in rows]


def write(session: Session, tables: dict[str, list[dict]]) -> dict[str, int]:
    """Replace the knowledge tables with the checked sheets. The caller owns the transaction."""
    # Children first (likelihoods also go with question_options / diseases by cascade).
    for model in (
        Likelihood,
        QuestionOption,
        SymptomQuestion,
        Treatment,
        PreventiveMeasure,
    ):
        session.execute(delete(model))

    # Diseases: upsert, then remove the ones no longer in the sheet. A disease still used by a
    # case (RESTRICT) makes this fail, and the whole run rolls back.
    disease_rows = _rows(Disease, tables["diseases"])
    stmt = insert(Disease).values(disease_rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Disease.id],
        set_={c: stmt.excluded[c] for c in _columns(Disease) if c != "id"},
    )
    session.execute(stmt)
    session.execute(
        delete(Disease).where(Disease.id.not_in([r["id"] for r in disease_rows]))
    )

    for model, name in (
        (SymptomQuestion, "questions"),
        (QuestionOption, "question_options"),
        (Likelihood, "likelihoods"),
        (Treatment, "treatments"),
        (PreventiveMeasure, "preventive_measures"),
    ):
        if tables[name]:
            session.execute(insert(model), _rows(model, tables[name]))
    session.flush()
    return db_counts(session)


MODELS = {
    "diseases": Disease,
    "symptom_questions": SymptomQuestion,
    "question_options": QuestionOption,
    "likelihoods": Likelihood,
    "treatments": Treatment,
    "preventive_measures": PreventiveMeasure,
}


def db_counts(session: Session) -> dict[str, int]:
    return {
        name: session.scalar(select(func.count()).select_from(m))
        for name, m in MODELS.items()
    }


# -----------------------------------------------------------------------------
# Report and command line
# -----------------------------------------------------------------------------
def report(res: Result, counts: dict[str, int], written: bool) -> str:
    t = res.tables
    lines = [
        "",
        "Loaded into the database (row counts read back):"
        if written
        else "Checked, nothing written (row counts in the sheets):",
    ]
    for name, n in counts.items():
        lines.append(f"  {name:22} {n:5}")
    lines.append("Draft rows (reviewed_by empty):")
    for name in ("likelihoods", "treatments"):
        draft = sum(r["reviewed_by"] is None for r in t[name])
        lines.append(f"  {name:22} {draft:5} of {len(t[name])}")
    not_sure = sum(r["option_id"] == NOT_SURE for r in t["likelihoods"])
    lines.append(
        f"not_sure rows stored with p = {NOT_SURE_P} (engine skips the update): {not_sure}"
    )
    return "\n".join(lines)


def sheet_counts(res: Result) -> dict[str, int]:
    names = {
        "diseases": "diseases",
        "symptom_questions": "questions",
        "question_options": "question_options",
        "likelihoods": "likelihoods",
        "treatments": "treatments",
        "preventive_measures": "preventive_measures",
    }
    return {table: len(res.tables[sheet]) for table, sheet in names.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Check knowledge/*.csv and load them into PostgreSQL."
    )
    ap.add_argument(
        "--dry-run", action="store_true", help="check and report, write nothing"
    )
    ap.add_argument(
        "--data", type=Path, default=DATA_DIR, help="folder with the six CSV files"
    )
    args = ap.parse_args(argv)

    res = load_and_check(args.data)
    for w in res.warnings:
        print("WARN ", w)
    if res.errors:
        print(
            f"REFUSED: {len(res.errors)} error(s), nothing was written:",
            file=sys.stderr,
        )
        for i, e in enumerate(res.errors, 1):
            print(f"  {i:3}. {e}", file=sys.stderr)
        return 1
    if args.dry_run:
        print(report(res, sheet_counts(res), written=False))
        return 0

    from app.db.session import (
        get_session,  # needs DATABASE_URL (.env); not needed for --dry-run
    )

    try:
        with (
            get_session() as session
        ):  # one transaction: commit at the end, rollback on any error
            counts = write(session, res.tables)
    except SQLAlchemyError as e:
        print(
            f"REFUSED: database error, everything rolled back:\n  {e.__class__.__name__}: {e}",
            file=sys.stderr,
        )
        return 1
    print(report(res, counts, written=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

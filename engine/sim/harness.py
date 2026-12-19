"""C4 harness: run every test image through the real engine with a simulated farmer.

For each image: ``start()`` with the CNN probabilities, then ``answer()`` with the
farmer's option until Confirm or Escalate.  Each image is run ``repeats`` times.

Probabilities come from training/preds_test.csv, converted as in
engine/scripts/eval_c2.py: one ``p_<class>`` column per class, renormalised if the
row sum drifts by at most ROW_SUM_TOL.  They already include the temperature T;
T is never applied here.

Assumptions (engine/NOTES.md, "C4 - Day 8"):
* ``ood=False`` for every image: A's input gate verdict is not in the CSV.  The
  engine's own max-probability rule still applies.
* Crop stage: preds_test.csv has no sowing date.  bacterial_panicle_blight images
  get reproductive or ripening (the panicle must exist); every other image gets a
  random stage.  Both are drawn per image from a generator seeded with ``seed``.
  The context is then built so the engine derives that same stage.
* Season is always virippu (the context prior is flat today, so it has no effect).
"""

from __future__ import annotations

import csv
import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from engine_interface import (
    Ask,
    CnnOutput,
    Confirm,
    Context,
    DiseaseId,
    EngineConfig,
    KnowledgeRepo,
    Stage,
)

from engine.context import STAGES, load_stages_config
from engine.engine import KrishimitraEngine, field_stage
from engine.question_select import expected_information_gain
from engine.scripts.eval_c2 import ROW_SUM_TOL
from engine.sim.farmer import Farmer

PANICLE_CLASS = "bacterial_panicle_blight"
PANICLE_STAGES: tuple[Stage, ...] = ("reproductive", "ripening")
SIM_TODAY = date(2026, 7, 1)
SIM_SEASON = "virippu"
MAX_STEPS = 50  # safety net: the engine must decide long before this


@dataclass(frozen=True)
class SimRow:
    image_id: str
    label: DiseaseId
    probs: dict[DiseaseId, float]
    stage: Stage = "vegetative"


@dataclass(frozen=True)
class CaseResult:
    image_id: str
    repeat: int
    true_class: DiseaseId
    stage: Stage
    cnn_top1: DiseaseId  # "" on the symptom-only path
    mode: str  # image / symptom_only
    decision: str  # confirm / escalate
    reason: str  # escalation reason, "" for a confirm
    final_disease: DiseaseId  # confirmed disease, or argmax of the final posterior
    final_top_prob: float
    questions_asked: int
    question_ids: str  # ";"-joined, in order
    answers: str  # ";"-joined option ids, in order
    info_gains: str  # ";"-joined EIG in bits of each question when it was chosen
    top1_path: str  # ";"-joined top-1 of the belief at the start and after each answer


def argmax(p: dict[DiseaseId, float]) -> DiseaseId:
    """Highest probability; ties go to the smaller disease_id."""
    return min(p, key=lambda d: (-p[d], d))


# --------------------------------------------------------------------------
# Input rows
# --------------------------------------------------------------------------
def load_rows(path: Path, diseases: Sequence[DiseaseId]) -> list[SimRow]:
    """preds_test.csv -> rows (stage not yet assigned)."""
    with Path(path).open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [f"p_{d}" for d in diseases if f"p_{d}" not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path} has no probability columns {missing[:3]}")
        rows = []
        for r in reader:
            p = {d: float(r[f"p_{d}"]) for d in diseases}
            s = math.fsum(p.values())
            if abs(s - 1) > ROW_SUM_TOL:
                raise ValueError(f"{r['image_id']}: probabilities sum to {s}")
            rows.append(SimRow(r["image_id"], r["label"], {d: v / s for d, v in p.items()}))
    return rows


def sample_rows(rows: Sequence[SimRow], n: int | None, seed: int) -> list[SimRow]:
    """``n`` rows drawn at random (seeded), kept in file order.  None/0 = all rows."""
    if not n or n >= len(rows):
        return list(rows)
    keep = set(random.Random(f"{seed}:sample").sample(range(len(rows)), n))
    return [r for i, r in enumerate(rows) if i in keep]


def assign_stages(rows: Sequence[SimRow], seed: int) -> list[SimRow]:
    """One crop stage per image, repeatable for a given seed and image_id."""
    out = []
    for r in rows:
        rng = random.Random(f"{seed}:stage:{r.image_id}")
        choices = PANICLE_STAGES if r.label == PANICLE_CLASS else STAGES
        out.append(SimRow(r.image_id, r.label, r.probs, rng.choice(choices)))
    return out


def context_for(stage: Stage) -> Context:
    """A context whose derived stage is ``stage``: sown at the middle of that stage."""
    cfg = load_stages_config()
    bounds = cfg["stage_upper_bounds_das"][cfg["default_duration_group"]]
    lows = [0] + [bounds[s] + 1 for s in STAGES[:-1]]
    highs = [bounds[s] for s in STAGES[:-1]] + [bounds["reproductive"] + 40]
    i = STAGES.index(stage)
    das = (lows[i] + highs[i]) // 2
    ctx = Context(SIM_TODAY - timedelta(days=das), SIM_SEASON, None, SIM_TODAY)  # type: ignore[arg-type]
    assert field_stage(ctx) == stage, (stage, das)
    return ctx


# --------------------------------------------------------------------------
# Running
# --------------------------------------------------------------------------
def run_case(
    row: SimRow, repo: KnowledgeRepo, cfg: EngineConfig, farmer: Farmer, rng: random.Random,
    repeat: int = 0, engine: KrishimitraEngine | None = None, symptom_only: bool = False,
) -> CaseResult:
    """One case.  ``symptom_only``: no CNN, the belief starts from the context prior."""
    eng = engine or KrishimitraEngine()
    ctx = context_for(row.stage)
    if symptom_only:
        step = eng.start_symptom_only(ctx, repo, cfg)
    else:
        step = eng.start(CnnOutput(dict(row.probs), ood=False), ctx, repo, cfg)
    gains, path = [], [argmax(step.state.posterior)]
    for _ in range(MAX_STEPS):
        if not isinstance(step, Ask):
            break
        gains.append(expected_information_gain(
            step.state.posterior, step.question_id, repo, cfg.eig_top_k))
        option = farmer.answer(row.label, step.question_id, repo, rng)
        step = eng.answer(step.state, step.question_id, option, repo, cfg, ctx=ctx)
        path.append(argmax(step.state.posterior))
    else:
        raise RuntimeError(f"{row.image_id}: no decision after {MAX_STEPS} steps")

    state = step.state
    confirmed = isinstance(step, Confirm)
    final = step.disease_id if confirmed else argmax(state.posterior)
    return CaseResult(
        image_id=row.image_id,
        repeat=repeat,
        true_class=row.label,
        stage=row.stage,
        cnn_top1="" if symptom_only else argmax(row.probs),
        mode=state.mode,
        decision="confirm" if confirmed else "escalate",
        reason="" if confirmed else step.reason,
        final_disease=final,
        final_top_prob=max(state.posterior.values()),
        questions_asked=len(state.answers),
        question_ids=";".join(q for q, _ in state.answers),
        answers=";".join(o for _, o in state.answers),
        info_gains=";".join(f"{g:.6f}" for g in gains),
        top1_path=";".join(path),
    )


def run(
    rows: Sequence[SimRow],
    repo: KnowledgeRepo,
    cfg: EngineConfig,
    farmer: Farmer,
    repeats: int,
    seed: int,
    symptom_only: bool = False,
) -> list[CaseResult]:
    """Every row ``repeats`` times.  Each (image, repeat) has its own generator,
    seeded from ``seed``, the image id and the repeat number, so results do not
    depend on the order or number of the other rows."""
    eng = KrishimitraEngine()
    out = []
    for row in rows:
        for k in range(repeats):
            rng = random.Random(f"{seed}:{farmer.name}:{row.image_id}:{k}")
            out.append(run_case(row, repo, cfg, farmer, rng, k, eng, symptom_only))
    return out

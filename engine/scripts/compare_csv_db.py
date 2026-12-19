"""Day 9 STEP 2: does the engine give the same results from B's CSV and from B's seeded data?

Default: compares the engine's CSV repo with the rows knowledge/seed.py WOULD store
(its own ``load_and_check``; nothing is written and no database is needed).
``--db``: reads the rows from the database in DATABASE_URL instead.  NOT YET RUN: it
needs a machine with Docker and B's seed loaded (knowledge/README.md).

Needs sqlalchemy and pyyaml (backend/requirements.txt).  Usage (from the repo root):
    python -m engine.scripts.compare_csv_db [--db]
"""

from __future__ import annotations

import argparse
import random
import sys

from engine_interface import Ask, CnnOutput, EngineConfig

import engine  # noqa: F401  (puts docs/contracts on sys.path)
from engine.engine import KrishimitraEngine
from engine.knowledge import NOT_SURE, InMemoryKnowledgeRepo
from engine.sim.farmer import make_farmer
from engine.sim.harness import assign_stages, context_for, load_rows
from engine.sim.run import ROOT

CFG = EngineConfig()
LIKELIHOODS = ROOT / "knowledge" / "likelihoods.csv"
TOL = 1e-12  # the two sources store the same decimals; only float scaling differs


def seeded_rows(use_db: bool):
    """(p by (disease, question, option), stages by question), as B stores them."""
    sys.path.insert(0, str(ROOT / "knowledge"))
    import seed

    if use_db:
        from app.db.session import get_session
        from sqlalchemy import select

        with get_session() as s:
            p = {(r.disease_id, r.question_id, r.option_id): r.p for r in s.scalars(select(seed.Likelihood))}
            stages = {q.id: q.stages for q in s.scalars(select(seed.SymptomQuestion))}
    else:
        res = seed.load_and_check()
        print(f"B's load check: {len(res.errors)} errors, {len(res.warnings)} warnings")
        for e in (*res.errors, *res.warnings):
            print(f"- {e}")
        p = {(r["disease_id"], r["question_id"], r["option_id"]): r["p"] for r in res.tables["likelihoods"]}
        stages = {r["id"]: r["stages"] for r in res.tables["questions"]}
    return ({k: float(v) for k, v in p.items()},
            {q: frozenset(getattr(x, "value", x) for x in v) for q, v in stages.items()})


class SeededRepo(InMemoryKnowledgeRepo):
    """The CSV repo with likelihoods and stages replaced by the seeded rows."""

    def __init__(self, p, stages) -> None:
        super().__init__(LIKELIHOODS)
        keys = {(d, q, o) for (d, q), row in self._p.items() for o in row}
        if keys != set(p) or set(stages) != set(self._options):
            raise SystemExit(f"different rows: {sorted(keys ^ set(p))[:5]}")
        self._p = {(d, q): {o: p[d, q, o] for o in row} for (d, q), row in self._p.items()}
        self._stages = stages


def play(repo, row, farmer, symptom_only: bool):
    eng, ctx = KrishimitraEngine(), context_for(row.stage)
    rng = random.Random(f"42:{farmer.name}:{row.image_id}")
    step = (eng.start_symptom_only(ctx, repo, CFG) if symptom_only
            else eng.start(CnnOutput(dict(row.probs), ood=False), ctx, repo, CFG))
    while isinstance(step, Ask):
        option = farmer.answer(row.label, step.question_id, repo, rng)
        step = eng.answer(step.state, step.question_id, option, repo, CFG, ctx=ctx)
    decision = (type(step).__name__, getattr(step, "disease_id", step.state.status),
                getattr(step, "reason", ""), step.state.answers)
    return decision, step.state.posterior


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", action="store_true", help="read the database in DATABASE_URL")
    a = ap.parse_args()

    csv_repo, db_repo = InMemoryKnowledgeRepo(LIKELIHOODS), SeededRepo(*seeded_rows(a.db))
    worst = max(abs(csv_repo.likelihood(d, q, o) / (1 - 1 / len(csv_repo.options(q))) - db_repo.likelihood(d, q, o))
                for d in csv_repo.diseases() for q in csv_repo.questions()
                for o in csv_repo.options(q) if o != NOT_SURE)
    stages_same = all(csv_repo.question_stages(q) == db_repo.question_stages(q) for q in csv_repo.questions())
    print(f"Largest difference in P(option | disease): {worst:.1e}; stages equal: {stages_same}")

    rows = assign_stages(load_rows(ROOT / "training" / "preds_test.csv", sorted(csv_repo.diseases())), 42)
    asks = [r for r in rows if play(csv_repo, r, make_farmer("honest"), False)[0][3]]
    chosen = random.Random(42).sample(asks, 20)  # images that reach a question; others never read the table
    cases = different = 0
    drift = 0.0
    for r in chosen:
        for kind in ("honest", "unsure", "mistaken"):
            for symptom_only in (False, True):
                (d1, p1), (d2, p2) = (play(repo, r, make_farmer(kind), symptom_only) for repo in (csv_repo, db_repo))
                cases += 1
                different += d1 != d2
                drift = max(drift, max(abs(p1[d] - p2[d]) for d in p1))
    print(f"{len(chosen)} images, {cases} cases: {different} with a different question, answer or decision; "
          f"largest belief difference {drift:.1e}")
    ok = worst < TOL and stages_same and not different and drift < TOL
    print("IDENTICAL" if ok else "DIFFERENT")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

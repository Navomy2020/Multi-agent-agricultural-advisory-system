# knowledge/

**Owner: Member B, domain knowledge.**

CSV files for diseases, questions, likelihoods, treatments and preventive measures.
Column format: `docs/contracts/sheets_format.md`.
Do not invent values: leave a cell empty if there is no source for it.

## Load the sheets into the database (for Members A and C)

Run from the repository root, after the one-time setup in the root `README.md`
(`.venv` with `backend/requirements.txt`, and a `.env` copied from `.env.example`).

Windows (PowerShell):

```powershell
docker compose up -d                                      # 1. start PostgreSQL
.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head   # 2. tables up to date (keeps data)
.venv\Scripts\python knowledge\seed.py --dry-run          # 3. check only, writes nothing
.venv\Scripts\python knowledge\seed.py                    # 4. check, then load
```

Linux / macOS:

```bash
docker compose up -d
.venv/bin/python -m alembic -c backend/alembic.ini upgrade head
.venv/bin/python knowledge/seed.py --dry-run
.venv/bin/python knowledge/seed.py
```

Expected report (2026-12-19): diseases 10, symptom_questions 16, question_options 66,
likelihoods 660, treatments 38, preventive_measures 12; not_sure rows 160; exit code 0.

Check the loaded data (optional, every "must return 0 rows" check lists only problems):

```powershell
Get-Content knowledge\spot_check.sql | docker compose exec -T db psql -U krishimitra -d krishimitra
```

```bash
docker compose exec -T db psql -U krishimitra -d krishimitra -f - < knowledge/spot_check.sql
```

If the seed reports an error, or a row looks wrong, send Member B the numbered error lines (or the
disease, question and option). Fixes go into `knowledge/*.csv` only, never straight into the
database; then pull and run steps 3 and 4 again.

On a brand-new database, `scripts\db_init.ps1` (or `bash scripts/db_init.sh`) can replace step 2,
but it **erases** the dev database first.

What the seed does:

- **Checks everything first** and prints every error as one numbered list. If there is any
  error, it writes nothing (exit code 1).
- **All or nothing:** one transaction (`get_session()` from `backend/app/db/session.py`).
  A database error rolls back everything.
- **Safe to re-run:** it clears and reloads `symptom_questions`, `question_options`,
  `likelihoods`, `treatments` and `preventive_measures`, and upserts `diseases`. Two runs give
  the same rows. Farmer and case tables are never touched. A disease that a case still points
  at (`cases.diagnosis`) cannot be removed; the run then fails and rolls back.
- **Report:** row counts per table (read back from the database) and the number of draft rows
  (`reviewed_by` empty).

## For Member C: how p is stored

- `likelihoods.level` is the sheet's word, `likelihoods.p` the number. Weights
  always / often / sometimes / rarely = 0.9 / 0.6 / 0.3 / 0.05, divided by their sum per
  (disease, question) over the **real options only**, 5 decimals, remainder on the largest
  option (`docs/contracts/DECISIONS.md` #7). The real options of each (disease, question) sum to 1.
- **`not_sure` rows are stored but are not probabilities:** p = 0.5 for every class. The schema
  has no flag column, so the mark is `option_id = 'not_sure'`. **Skip the Bayesian update for it**
  (`data/sources/GAPS.md` G55). Because p is the same for every class, applying it would not
  move the posterior either.
- `symptom_questions.stages` lists the crop stages in which a question may be asked (G45).

## Tests

```powershell
.venv\Scripts\python -m pytest knowledge\tests -q
```

The database tests create and drop their own database `krishimitra_test_seed` on the
`DATABASE_URL` server (`docker compose up -d` first). The dev database is not touched.

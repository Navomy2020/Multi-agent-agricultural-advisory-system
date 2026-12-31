# Krishimitra: Crop Health Agent

Helps paddy farmers identify rice diseases from a photo and get a treatment plan.

## Layout

| Folder | Owner | What it holds |
|---|---|---|
| `backend/` | A | FastAPI service |
| `knowledge/` | B | Disease and treatment CSVs |
| `engine/` | C | Diagnosis engine |
| `client/` | D | PWA and message rendering |
| `docs/contracts/` | all (frozen) | API, database and engine contracts |
| `docs/STATUS.md` | all | Who is doing what |
| `training/` | | Classifier training |

## One-time setup

Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) (and start it) and [uv](https://docs.astral.sh/uv/getting-started/installation/). Then, from the repository root:

```powershell
uv venv --python 3.11 .venv
uv pip install --python .venv -r backend/requirements.txt
```

## Run locally in 4 commands

Windows (PowerShell):

```powershell
Copy-Item .env.example .env
docker compose up -d
powershell -ExecutionPolicy Bypass -File scripts\db_init.ps1
.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --reload
```

Linux / macOS:

```bash
cp .env.example .env
docker compose up -d
bash scripts/db_init.sh
.venv/bin/python -m uvicorn app.main:app --app-dir backend --reload
```

Check it, in a second window (on Windows type `curl.exe`):

```bash
curl http://127.0.0.1:8000/healthz
# {"status":"ok","db":"ok"}
```

- Copy `.env` only the first time; copying again overwrites your changes.
- **`db_init` erases the dev database** and recreates it with `alembic upgrade head`. `bash scripts/schema_diff.sh` checks that the migrations still match `docs/contracts/schema.sql`.
- **Port 5432 already in use** (for example by a local PostgreSQL): in `.env`, change the port to 5433 in both `POSTGRES_PORT` and `DATABASE_URL` before `docker compose up -d`.
- **Password errors after editing `.env`:** the database keeps the password it was first created with. `docker compose down -v` deletes the database so the next start uses the new one.

## API endpoints of the real backend

D can point the app at http://<host>:8000 (the machine running the backend; `http://127.0.0.1:8000` on the same computer).
To reach it from a phone or another computer on the same Wi-Fi, start the server with `--host 0.0.0.0` and use that machine's IP address.

Every endpoint in `docs/contracts/openapi.yaml` is there. **For now each one returns the example response from `openapi.yaml`** (the same data as the mock), whatever you send; the real logic comes in A6. Interactive docs: `http://<host>:8000/docs`.

| Method | Path | What it does (real logic in A6) | Status now |
|---|---|---|---|
| GET | `/healthz` | Server and database check | real |
| POST | `/farmers` | Register a farmer | 201, example |
| POST | `/fields` | Register a field | 201, example |
| POST | `/health/diagnose` | Start a case from 1-3 photos (or retake) | 200, example `question` |
| POST | `/health/answer` | Answer the current question | 200, example `diagnosis` |
| POST | `/health/symptoms` | No-photo path, diagnose from symptom picks | 200, example |
| POST | `/health/plan/{case_id}` | Answer the plan questions, issue the plan | 200, example `blast` |
| GET | `/health/plan/{case_id}` | Get the issued plan | 200, example `blast` |
| POST | `/health/followup` | Day-7 / Day-14 follow-up | 200, example `improving` |
| POST | `/health/escalate` | Escalate a case to KVK | 200, example |
| GET | `/health/cases/{case_id}` | Current case state (resume) | 200, example `asking` |

Unlike the mock, the stub keeps no state and never returns an error, so the second question, `RETAKE` and error screens still need the mock. `backend/tests/test_contract.py` checks that every endpoint exists and that its response matches the contract schema.

## Treatment plans

`POST` and `GET /health/plan/{case_id}` are real (they no longer return the example). `.env` chooses who writes the plan:

* `PLAN_PROVIDER=stub` (default): the sample blast plan, whatever the disease. Not for field use.
* `PLAN_PROVIDER=generator`: member B's generator, using the case's disease, the field and the seeded tables. Every plan is checked against `plan.schema.json`; on failure the reply is 500 `PLAN_UNAVAILABLE` and nothing is saved.
* `PLAN_STUB_FALLBACK=true` (demo only, default `false`): on a generator failure, show the sample plan instead of the 500.

A plan is made once per case; a second `POST` or a `GET` returns the saved one.

## Run the mock API (no backend needed)

For client work, and for anyone who wants to call the API before `backend/` is finished. Needs Node 18 or newer.

```bash
cd client
npm install        # first time only
npm run mock       # http://localhost:4010
```

Then `curl http://localhost:4010/healthz` should answer `{"status":"ok","mock":true}`. It follows `docs/contracts/openapi.yaml`, keeps state per `case_id` (q1, q2, diagnosis, plan) and accepts real photo uploads. Unhappy paths and the demo script are in `client/README.md`. `POST /__mock/reset` forgets all cases.

## Run tests

With the database running:

```powershell
.venv\Scripts\python -m pytest backend -v
.venv\Scripts\python -m ruff check backend
```

On Linux / macOS use `.venv/bin/python`.

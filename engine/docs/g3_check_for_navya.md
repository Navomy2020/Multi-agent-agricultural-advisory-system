# Gate G3: engine check (Day 15, member C)

**For Navya (A).** The engine half is done. The real API half still needs you: it cannot run on C's PC.

| | Result |
|---|---|
| **Engine only** (in-process, C's PC) | Done: **0 mismatches** |
| **Real API** | **Not run.** No result in this file came through the API |

Why not: this PC has no `sqlalchemy`, `psycopg`, `fastapi`, `onnxruntime` or `cv2`, no `.env`, no running Docker, and no dataset photos. `backend/scripts/e2e_full.sh` does not exist, so C picked 3 cases. The server on port 8000 of this PC is D's mock, so it was not used.

## 1. What was checked, engine only

`python -B engine/scripts/g3_check.py` (about 20 seconds). It uses the CNN outputs saved in `training/preds_test.csv` (T is already in them and is not applied again) and B's CSV files.

| Check | Checks done | Mismatches |
|---|---|---|
| (a) every question is allowed at the crop stage | 5781 | 0 |
| (b) `not_sure` leaves the top-3 unchanged | 3757 | 0 |
| (c) confirm, escalate or ask, and which question, against a second calculation of ENGINE.md sections 5 and 6 | 30015 | 0 |
| (c) never more than 3 questions | 5781 | 0 |
| (c) low top probability (`ood_max_prob`) | 24238 | 0 |
| (d) follow-up status and action, all 1616 possible inputs, against `followup_rules.md` | 1616 | 0 |

- They cover the 3 cases below plus all 1514 test photos at 4 crop stages, at confirm 0.85 (live) and 0.97 (provisional).
- All three stop rules fired: confirm, `low_confidence`, `no_separating_question` (the last only once per threshold).
- The answers in the sweep are random or always `not_sure`. These are rule checks, **not** accuracy or escalation figures.
- **`ood_max_prob` 0.40 works below, not above, the limit:** a top probability under 0.40 makes the engine ignore the photo and use questions only. Exactly 0.40 still uses the photo.
- Contract tests: 177 passed. 9 were skipped, all for the old stub; `KrishimitraEngine` ran every `real_engine` test.

## 2. Commands for you: the real API

Bash (Git Bash on Windows), from the repository root, with the database seeded and `confirm_threshold: 0.85`. Port 8001 avoids D's mock.

```bash
.venv/Scripts/python -m uvicorn app.main:app --app-dir backend --port 8001     # in another window
export API=http://localhost:8001
IMG=training/data/paddy/train_images
curl -s $API/healthz
```
Expected: `{"status":"ok","db":"ok"}`. **If you see `"mock":true`, stop: that is D's mock.**

Make a field and set the helper commands. (`POST /fields` saves nothing, so the row is inserted directly, as in `scripts/e2e_demo.sh`.)

```bash
new_field() { (cd backend && ../.venv/Scripts/python - "$1" <<'PY'
import sys, uuid
from datetime import date, timedelta
from app.db.models import Farmer, Field
from app.db.session import get_session
with get_session() as s:
    farmer = Farmer(phone=f"+91{uuid.uuid4().int % 10**10:010d}", district="Palakkad")
    s.add(farmer); s.flush()
    field = Field(farmer_id=farmer.id, lat=10.5, lon=76.2, area_ha=0.4, variety="Uma",
                  sowing_date=date.today() - timedelta(days=int(sys.argv[1])), season="mundakan")
    s.add(field); s.flush()
    print(field.id)
PY
) | tr -d '\r'; }
diagnose() { curl -s -X POST $API/health/diagnose --form-string "field_id=$1" -F "photos=@$2;type=image/jpeg"; echo; }
answer() { curl -s -X POST $API/health/answer -H 'Content-Type: application/json' -d "{\"case_id\":\"$1\",\"question_id\":\"$2\",\"option_id\":\"$3\"}"; echo; }
view() { curl -s $API/health/cases/$1; echo; }
```

Probabilities may differ a little in the last digits. If a photo gets a `retake`, the gate refused it: note it, it is not an engine mismatch.

### Case 1: unsure photo, seedlings (10 days), always `not_sure`
```bash
F=$(new_field 10); diagnose $F $IMG/normal/107273.jpg
CASE=PASTE_THE_CASE_ID_HERE
view $CASE; answer $CASE q_spots_or_yellowing not_sure; view $CASE
answer $CASE q_lesion_location not_sure; view $CASE
answer $CASE q_plant_height not_sure; view $CASE
```
| Step | Expected |
|---|---|
| diagnose | `top3`: tungro 0.588, normal 0.371, brown_spot 0.027; question 1 `q_spots_or_yellowing` |
| 1st answer | question 2 `q_lesion_location` |
| 2nd answer | question 3 `q_plant_height` |
| 3rd answer | `escalation`, `esc.reason.low_confidence`; the case is `ESCALATED` |
| every `view` | (b) the same `top3` as at the start |
| all questions | (a) none of the grain-stage questions: `q_grain_head`, `q_husk_colour`, `q_head_look`, `q_grain_look` |

### Case 2: the same photo, grain stage (70 days), `not_sure` then a real answer
```bash
F=$(new_field 70); diagnose $F $IMG/normal/107273.jpg
CASE=PASTE_THE_CASE_ID_HERE
answer $CASE q_spots_or_yellowing not_sure; view $CASE
answer $CASE q_lesion_location leaf; view $CASE
```
| Step | Expected |
|---|---|
| after `not_sure` | question 2 `q_lesion_location`; `top3` unchanged |
| after `leaf` | `diagnosis` tungro, posterior 0.857 (above 0.85); `top3`: tungro 0.857, brown_spot 0.066, normal 0.040 |

- At 0.97 this case does not confirm: it asks `q_lesion_shape` as question 3 instead.
- (a) `q_shoot_pull` must never be asked at 70 days.
- The photo's real label is `normal` and the answer is made up. The case tests the rule, not the diagnosis.

### Case 3: confident photo (40 days)
```bash
F=$(new_field 40); diagnose $F $IMG/bacterial_leaf_blight/102726.jpg
```
Expected: `diagnosis` bacterial_leaf_blight, posterior 0.991, no question. `top3` starts with bacterial_leaf_blight 0.984.

### Extra: low confidence (top probability below 0.40)
```bash
F=$(new_field 40); diagnose $F $IMG/blast/107889.jpg
```
Expected: `top3` starts with bacterial_leaf_blight 0.375, and question 1 is `q_lesion_location`. The photo is ignored, so the answers alone decide.

### Follow-up: today this only shows the fixed example
```bash
curl -s -X POST $API/health/followup --form-string "case_id=$CASE" --form-string "day=7" \
  --form-string 'answers={"treatment_applied":true,"new_lesions_on_new_leaves":true,"patch_spreading":true,"pct_hills_affected":90}'
```
- **Today:** always `improving` with `followup.continue_plan`, whatever you send.
- **Once connected:** `worsening` with `fu.action.switch_or_escalate`.

This is **not** an engine mismatch: the endpoint does not call the engine. The other rows are in `followup_rules.md`, "Test cases for the code".

## 3. Mismatches

Engine: **none**. API: **not known yet**. If you find one, please send the exact command and the full reply.

## 4. Not checked, and why

| Not checked | Why |
|---|---|
| HTTP, saving the case, the 409 and 422 replies | the API cannot run here |
| That the database holds the same likelihoods and stages as the CSVs | no database (`engine/scripts/compare_csv_db.py` does this on your PC) |
| Photo to gate to CNN | no `onnxruntime`, `cv2` or photos here |
| Whether these photos pass the gate | same; 22 of 1514 good test photos do not |
| Follow-up through the API | `/health/followup` returns a fixed example |

## 5. For A to fix or decide

1. **Connect `/health/followup` to the engine** (`backend/app/api/stub.py`). Build `next_action` from the engine's `action`, never from `status`; details in `engine/reports/c6_message_for_navya.md`. Until then no farmer gets a real follow-up result.
2. **Follow-up key names differ:** `openapi.yaml` has `followup.continue_plan` and `followup.escalate_to_kvk`; the message catalogue has `fu.action.*`.
3. **ENGINE.md section 10 is the old draft.** With 50% or more hills, no new spots and no spreading, it says WORSENING; the engine says STABLE. The action is the same. Text: `ENGINE_section10_proposal.md`.
4. **Return the OOD score** from the API. The energy is only in the server log, and the engine always gets `ood=False`.
5. **`POST /farmers` and `/fields` save nothing**, so every test needs a direct database insert.
6. **`scripts/e2e_demo.sh` and `e2e_diagnose.sh` accept any server on port 8000**, also D's mock. They should stop on `"mock":true`.
7. **Confirm threshold:** the app uses 0.85; v1.1 recommends 0.97 as provisional. 0.97 or 0.95 is still a team decision.

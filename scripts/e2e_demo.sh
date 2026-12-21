#!/usr/bin/env bash
# Backup demo, no phone app needed: real photo -> /health/diagnose -> answer every question
# automatically -> final decision. Prints every request and reply.
#
#   scripts/e2e_demo.sh [photo.jpg]
#
# Needs: the database up with the knowledge seeded (docker compose up -d; knowledge/seed.py).
# If no API answers on $API (default http://localhost:8000), the script starts one itself and
# stops it at the end. Each run makes a fresh farmer and field (sowing date 40 days ago, so a
# second run never meets "OPEN_CASE_EXISTS").
# Env: API, PICK (first | not_sure | last; default first = the first real option of each question).
set -euo pipefail
cd "$(dirname "$0")/.."

API="${API:-http://localhost:8000}"
PICK="${PICK:-first}"
PY=.venv/Scripts/python; [ -x "$PY" ] || PY=.venv/bin/python
photo="${1:-}"
if [ -z "$photo" ]; then
  # Default: test-split photo 107273 (normal leaf). The engine's report (engine/NOTES.md) shows the
  # CNN alone is NOT sure about it, so the demo really asks questions. (Most photos are confirmed
  # from the picture alone with 0 questions: pass another photo to see that.) The photos are not in git.
  photo="training/data/paddy/train_images/normal/107273.jpg"
  [ -f "$photo" ] || photo="$(find data -name '*.jpg' | head -n 1)"
fi
[ -f "$photo" ] || { echo "e2e_demo: no photo found; pass one as the first argument" >&2; exit 2; }

server_pid=""
cleanup() { [ -n "$server_pid" ] && kill "$server_pid" 2>/dev/null || true; }
trap cleanup EXIT
if ! curl -s -o /dev/null "$API/healthz"; then
  echo "== no API on $API: starting one (log: e2e_demo_server.log in the temp folder)"
  log="${TMPDIR:-${TEMP:-/tmp}}/e2e_demo_server.log"
  "$PY" -m uvicorn app.main:app --app-dir backend --port "${API##*:}" >"$log" 2>&1 &
  server_pid=$!
  for _ in $(seq 1 60); do curl -s -o /dev/null "$API/healthz" && break; sleep 1; done
  curl -s -o /dev/null "$API/healthz" || { echo "e2e_demo: API did not start; see $log" >&2; exit 2; }
fi

# jget 'json text' 'python expression on d' -> prints the value (small helper, keeps curl output readable)
jget() { "$PY" -I -c 'import json,sys; d=json.loads(sys.argv[1]); print(eval(sys.argv[2]))' "$1" "$2"; }
show() { "$PY" -I -c 'import json,sys; print(json.dumps(json.loads(sys.argv[1]), indent=2, ensure_ascii=False))' "$1"; }

echo "== 1. a farmer and a field (inserted directly: POST /farmers and /fields are still stubs)"
field_id="$(cd backend && ../$PY - <<'PYEOF'
import uuid
from datetime import date, timedelta
from app.db.models import Farmer, Field
from app.db.session import get_session
with get_session() as s:
    farmer = Farmer(phone=f"+91{uuid.uuid4().int % 10**10:010d}", district="Palakkad")
    s.add(farmer); s.flush()
    field = Field(farmer_id=farmer.id, lat=10.5, lon=76.2, area_ha=0.4, variety="Uma",
                  sowing_date=date.today() - timedelta(days=40), season="mundakan")
    s.add(field); s.flush()
    print(field.id)
PYEOF
)"
echo "field $field_id (sowing date 40 days ago, season mundakan)"

echo; echo "== 2. POST /health/diagnose   photo=$photo"
reply="$(curl -s -X POST "$API/health/diagnose" --form-string "field_id=$field_id" -F "photos=@$photo;type=image/jpeg")"
show "$reply"
case_id="$(jget "$reply" 'd["case_id"]')"
echo "CNN top-3: $(jget "$reply" '", ".join(t["disease_id"] + " " + format(t["prob"], ".2f") for t in d["top3"])')"
step="$(jget "$reply" 'json.dumps(d["next"])')"

n=0
while [ "$(jget "$step" 'd["type"]')" = "question" ]; do
  n=$((n + 1))
  qid="$(jget "$step" 'd["question_id"]')"
  case "$PICK" in
    not_sure) oid=not_sure ;;
    last)     oid="$(jget "$step" '[o["option_id"] for o in d["options"] if o["option_id"]!="not_sure"][-1]')" ;;
    *)        oid="$(jget "$step" '[o["option_id"] for o in d["options"] if o["option_id"]!="not_sure"][0]')" ;;
  esac
  echo; echo "== 3.$n. question $(jget "$step" 'd["question_number"]'): $qid  options: $(jget "$step" '", ".join(o["option_id"] for o in d["options"])')"
  echo "   farmer picks: $oid"
  echo "   POST /health/answer"
  step="$(curl -s -X POST "$API/health/answer" -H 'Content-Type: application/json' \
          -d "{\"case_id\":\"$case_id\",\"question_id\":\"$qid\",\"option_id\":\"$oid\"}")"
  show "$step"
  [ "$n" -le 5 ] || { echo "e2e_demo: more than 5 questions: something is wrong" >&2; exit 1; }
done

echo; echo "== 4. GET /health/cases/$case_id  (what the app calls to resume)"
view="$(curl -s "$API/health/cases/$case_id")"
show "$view"

echo; echo "== FINAL DECISION"
jget "$view" '"state=" + d["state"] + "  questions asked=" + str(d["questions_asked"]) + "  " + ("diagnosis=" + d["diagnosis"] if d["diagnosis"] else "no diagnosis: " + json.dumps(d["next"]))'

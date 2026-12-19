#!/usr/bin/env bash
# End-to-end check of POST /health/diagnose with ONE real photo and curl. Prints the reply.
#
#   scripts/e2e_diagnose.sh [photo.jpg] [field_id]
#
# Needs: the database up (docker compose up -d) with the knowledge seeded, and the API running:
#   .venv/Scripts/python -m uvicorn app.main:app --app-dir backend --port 8000
# Without a field_id the script inserts a farmer and a field first (sowing date: 40 days ago).
# Env: API (default http://localhost:8000). Run it twice with the same field to see the
# 409 OPEN_CASE_EXISTS and then answer it with SAME_PROBLEM=true|false.
set -euo pipefail
cd "$(dirname "$0")/.."

API="${API:-http://localhost:8000}"
photo="${1:-}"
field_id="${2:-}"

if [ -z "$photo" ]; then  # default: the first photo of the test split (not in git), else any jpg under data/
  rel="$(awk -F, '$7=="test"{print $5; exit}' training/splits.csv | tr -d '\r')"
  photo="training/data/paddy/$rel"
  [ -f "$photo" ] || photo="$(find data -name '*.jpg' | head -n 1)"
fi
[ -f "$photo" ] || { echo "e2e_diagnose: no photo found; pass one as the first argument" >&2; exit 2; }

PY=.venv/Scripts/python; [ -x "$PY" ] || PY=.venv/bin/python
if [ -z "$field_id" ]; then
  # POST /farmers and /fields are still stubs (they save nothing), so insert the rows directly.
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
  echo "created field $field_id (sowing date 40 days ago, season mundakan)"
fi

extra=()
[ -n "${EXISTING_CASE_ID:-}" ] && extra+=(--form-string "existing_case_id=$EXISTING_CASE_ID" --form-string "same_problem=${SAME_PROBLEM:-true}")
[ -n "${CASE_ID:-}" ] && extra+=(--form-string "case_id=$CASE_ID")

echo "POST $API/health/diagnose  photo=$photo"
curl -s -w '\nHTTP %{http_code}\n' -X POST "$API/health/diagnose" \
  --form-string "field_id=$field_id" "${extra[@]}" -F "photos=@$photo;type=image/jpeg"

"""Creates test fields in the real server's database and prints their ids, one per line.

The real server only accepts a photo for a field that exists, and a field can have only one open case,
so make a fresh field for every demo run:

    cd backend
    ..\\.venv\\Scripts\\python ..\\client\\scripts\\new_field.py 3
"""
import os
import sys
import uuid
from datetime import date, timedelta

sys.path.insert(0, os.getcwd())  # run it from the backend folder, so that `app` is found

from app.db.models import Farmer, Field
from app.db.session import get_session

count = int(sys.argv[1]) if len(sys.argv) > 1 else 1
with get_session() as s:
    farmer = Farmer(phone=f"+91{uuid.uuid4().int % 10**10:010d}", district="Palakkad")
    s.add(farmer)
    s.flush()
    for _ in range(count):
        field = Field(farmer_id=farmer.id, lat=10.5, lon=76.2, area_ha=0.4, variety="Uma",
                      sowing_date=date.today() - timedelta(days=40), season="mundakan")
        s.add(field)
        s.flush()
        print(field.id)

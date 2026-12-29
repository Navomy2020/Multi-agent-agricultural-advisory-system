"""engine/scripts/c7_run.py against a small fake server.  No real API and no dataset photo:
the pictures are generated here, so nothing below says anything about the model."""

from __future__ import annotations

import csv
import importlib.util
import io
import json
import threading
import uuid
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("c7_run", ROOT / "engine" / "scripts" / "c7_run.py")
c7 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c7)

FIELD = str(uuid.UUID(int=7))
GPS = {1: "N", 2: (10.0, 31.0, 12.5), 3: "E", 4: (76.0, 12.0, 45.25)}


def picture(seed: int, fmt: str = "JPEG", turn: int = 6, gps: bool = True, **save) -> bytes:
    rng = np.random.default_rng(seed)
    img = Image.fromarray(rng.integers(0, 255, (40, 60, 3), dtype=np.uint8)).resize((600, 400))
    exif = Image.Exif()
    exif[0x0112], exif[0x0110] = turn, "SecretPhone"
    if gps:
        exif.get_ifd(0x8825).update(GPS)
    buf = io.BytesIO()
    img.save(buf, fmt, exif=exif, **save)
    return buf.getvalue()


def upright(data: bytes) -> np.ndarray:
    return np.asarray(ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB"))


# --- a fake server with the real API's shapes ---------------------------------------------
def question(n: int) -> dict:
    return {"type": "question", "question_id": f"q_{n}", "text": {"key": f"q.{n}", "params": {}}, "question_number": n,
            "options": [{"option_id": o, "label": {"key": o, "params": {}}} for o in ("yes", "not_sure")]}


def diagnosis(d: str, p: float) -> dict:
    return {"type": "diagnosis", "disease_id": d, "posterior": p, "confirmed": True}


ESCALATE = {"type": "escalation", "reason": {"key": "esc.reason.low_confidence", "params": {}}}
RETAKE = {"type": "retake", "reason": {"key": "gate.blurry", "params": {}}}
# what the n-th new case answers: (top probability or None, first step)
SCRIPT = [(0.99, diagnosis("blast", 0.99)), (0.55, question(1)), (None, RETAKE), (0.35, question(1)), (0.90, diagnosis("tungro", 0.9))]


class Fake:
    def __init__(self, health: dict, foreign: str | None = None) -> None:
        self.health, self.open, self.uploads, self.cases = health, foreign, [], 0
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def reply(self, status: int, body: dict) -> None:
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                self.reply(200, fake.health)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                if self.path == "/health/answer":
                    self.reply(200, fake.answer(json.loads(raw)))
                else:
                    self.reply(*fake.diagnose(self.headers["Content-Type"], raw))

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def diagnose(self, kind: str, raw: bytes) -> tuple[int, dict]:
        form = BytesParser().parsebytes(f"Content-Type: {kind}\r\n\r\n".encode() + raw)
        parts = {p.get_param("name", header="content-disposition"): p for p in form.get_payload()}
        self.uploads.append((raw, parts["photos"].get_payload(decode=True)))
        assert parts["field_id"].get_payload() == FIELD
        if self.open and "existing_case_id" not in parts:
            return 409, {"error_code": "OPEN_CASE_EXISTS", "message": {"key": "k", "params": {"case_id": self.open}}}
        if self.open:
            assert parts["existing_case_id"].get_payload() == self.open
            assert parts["same_problem"].get_payload() == "false"
        prob, step = SCRIPT[self.cases % len(SCRIPT)]
        self.cases += 1
        self.open = str(uuid.UUID(int=1000 + self.cases))
        top3 = [] if prob is None else [{"disease_id": "blast", "prob": prob}, {"disease_id": "tungro", "prob": 0.01}]
        return 200, {"case_id": self.open, "state": "X", "top3": top3, "next": step}

    def answer(self, body: dict) -> dict:
        assert body["case_id"] == self.open
        n = int(body["question_id"].removeprefix("q_"))
        if n < 3:
            return question(n + 1)
        self.open = None  # an escalated case is closed
        return ESCALATE


REAL = {"status": "ok", "db": "ok"}
MOCK = {"status": "ok", "mock": True}


@pytest.fixture
def serve():
    made = []

    def make(health=REAL, foreign=None) -> Fake:
        made.append(Fake(health, foreign))
        return made[-1]

    yield make
    for f in made:
        f.server.shutdown()
        f.server.server_close()


def folder(tmp: Path, labels: dict[int, tuple[str, str]] | None = None, consent: dict[int, str] | None = None,
           n: int = 5) -> list[str]:
    photos = tmp / "photos"
    photos.mkdir()
    with (tmp / "labels.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(c7.LABEL_COLUMNS)
        for i in range(n):
            (photos / f"p{i}.jpg").write_bytes(picture(i))
            label, source = (labels or {}).get(i, ("", ""))
            w.writerow([f"p{i}.jpg", label, source, "TestPhone", "morning", "Palakkad", (consent or {}).get(i, "yes")])
    return ["--photos", str(photos), "--labels", str(tmp / "labels.csv")]


def go(tmp: Path, fake: Fake, args: list[str], *more: str) -> tuple[int, list[dict], str]:
    code = c7.main([*args, "--api", fake.url, "--field-id", FIELD, "--out", str(tmp / "out"), *more])
    tables, texts = list((tmp / "out").glob("*.csv")), list((tmp / "out").glob("*.md"))
    if not tables:
        return code, [], ""
    with tables[0].open(newline="", encoding="utf-8") as f:
        return code, list(csv.DictReader(f)), texts[0].read_text("utf-8")


# --- location data ---------------------------------------------------------------------------
@pytest.mark.parametrize("fmt,save", [("JPEG", {}), ("JPEG", {"progressive": True}), ("PNG", {})])
@pytest.mark.parametrize("turn", [1, 3, 6, 8])
def test_metadata_goes_and_the_picture_stays_exactly(fmt, save, turn) -> None:
    data = picture(1, fmt, turn, **save)
    assert Image.open(io.BytesIO(data)).getexif().get_ifd(0x8825)  # the test photo really has GPS
    clean, mime = c7.clean_photo(data)
    exif = Image.open(io.BytesIO(clean)).getexif()
    assert not exif.get_ifd(0x8825) and set(exif) <= {0x0112} and b"SecretPhone" not in clean
    assert mime == f"image/{fmt.lower()}"
    assert np.array_equal(upright(data), upright(clean))


def test_xmp_comments_and_anything_after_the_picture_go() -> None:
    data = picture(2)
    xmp = b"http://ns.adobe.com/xap/1.0/\x00<x exif:GPSLatitude='10,31N'/>"
    extra = b"".join(b"\xff" + m + (len(b) + 2).to_bytes(2, "big") + b
                     for m, b in ((b"\xe1", xmp), (b"\xed", b"Photoshop 3.0\x00Palakkad"), (b"\xfe", b"Palakkad")))
    data = data[:2] + extra + data[2:] + picture(3) + b"video GPSLatitude"
    clean, _ = c7.clean_photo(data)
    assert b"GPSLatitude" not in clean and b"Palakkad" not in clean and b"SecretPhone" not in clean
    assert np.array_equal(upright(data), upright(clean))


@pytest.mark.parametrize("data", [b"", b"hello", picture(1)[:4000], picture(1, "PNG")[:4000]])
def test_a_broken_file_is_a_clear_error(data) -> None:
    with pytest.raises(ValueError):
        c7.clean_photo(data)


def test_clean_to_writes_copies_and_leaves_the_originals(tmp_path) -> None:
    args = folder(tmp_path, consent={1: "no"}, n=2)
    before = (tmp_path / "photos" / "p0.jpg").read_bytes()
    assert c7.main([*args, "--clean-to", str(tmp_path / "clean")]) == 0
    assert [p.name for p in (tmp_path / "clean").iterdir()] == ["p0.jpg"]
    assert b"SecretPhone" not in (tmp_path / "clean" / "p0.jpg").read_bytes()
    assert (tmp_path / "photos" / "p0.jpg").read_bytes() == before


# --- a whole run --------------------------------------------------------------------------------
def test_five_generated_photos_always_not_sure(tmp_path, serve) -> None:
    fake = serve()
    labels = {0: ("blast", "Krishi Bhavan officer"), 1: ("blast", ""), 2: ("sheath_blight", "Krishi Bhavan officer"),
              4: ("blast", "Krishi Bhavan officer")}
    code, rows, text = go(tmp_path, fake, folder(tmp_path, labels), "--answers", "not_sure")
    assert code == 0
    assert [r["outcome"] for r in rows] == ["confirmed", "escalated", "retake", "escalated", "confirmed"]
    assert rows[1]["answers"] == "q_1=not_sure; q_2=not_sure; q_3=not_sure" and rows[1]["questions_asked"] == "3"
    for raw, photo in fake.uploads:  # nothing private leaves the PC
        assert b"SecretPhone" not in raw and b"p0.jpg" not in raw
        assert not Image.open(io.BytesIO(photo)).getexif().get_ifd(0x8825)
    for line in (
        "- passed: 4 of 5", "- retake asked: 1 of 5", "  - gate.blurry: 1",
        "low confidence (top probability below 0.40): 1 of 4", "- at least one question: 2 of 4",
        "- questions in total: 6", "NOT a real escalation rate",
        "rows with a known label and a source: 2**; of these the model judged 2", "- CNN top answer right: 2 of 2",
        "confirmed and right: 1 of 2; confirmed and WRONG: 1 of 2; not confirmed: 0 of 2",
        "- labelled without a source, left out: 1", "p2.jpg=sheath_blight",
    ):
        assert line in text, line
    assert "%" not in text and "- escalated:" not in text


def test_stop_at_the_first_question(tmp_path, serve) -> None:
    code, rows, text = go(tmp_path, serve(), folder(tmp_path), "--answers", "stop")
    assert code == 0 and [r["outcome"] for r in rows].count("stopped_at_question") == 2
    assert "NOT a real escalation rate" in text and "No accuracy can be given" in text


def test_a_person_answers(tmp_path, serve, monkeypatch) -> None:
    typed = iter(["9", "1", "2", "1"] + ["1"] * 3)  # 9 is refused and asked again
    monkeypatch.setattr("builtins.input", lambda *_: next(typed))
    code, rows, text = go(tmp_path, serve(), folder(tmp_path))
    assert code == 0 and rows[1]["answers"] == "q_1=yes; q_2=not_sure; q_3=yes"
    assert "- escalated: 2 of 4" in text and "NOT a real" not in text


def test_consent_size_and_type_are_counted_and_not_sent(tmp_path, serve, monkeypatch) -> None:
    fake = serve()
    args = folder(tmp_path, consent={0: "no", 1: ""})
    (tmp_path / "photos" / "p2.jpg").write_bytes(b"not a photo")
    (tmp_path / "photos" / "extra.jpg").write_bytes(picture(9))
    big = picture(3)
    (tmp_path / "photos" / "p3.jpg").write_bytes(big)
    monkeypatch.setattr(c7, "MAX_BYTES", len(c7.clean_photo(big)[0]) - 1)
    (tmp_path / "photos" / "p4.jpg").write_bytes(picture(4, quality=20))
    code, rows, text = go(tmp_path, fake, args, "--answers", "stop")
    assert code == 0 and [r["outcome"] for r in rows] == [
        "not_sent_no_consent", "not_sent_no_consent", "not_sent_unreadable", "not_sent_over_5mb", "confirmed"]
    assert len(fake.uploads) == 1 and "over 5 MB: 1" in text and "(not sent): 1 (extra.jpg)" in text


# --- refusals ---------------------------------------------------------------------------------------
def test_mock_is_refused_unless_allowed_and_then_marked(tmp_path, serve, capsys) -> None:
    fake, args = serve(MOCK), folder(tmp_path)
    assert go(tmp_path, fake, args, "--answers", "stop")[0] == 2
    assert "MOCK" in capsys.readouterr().err and not fake.uploads
    code, rows, text = go(tmp_path, fake, args, "--answers", "stop", "--allow-mock")
    assert code == 0 and "NOT REAL RESULTS" in text and rows[0]["server"] == "MOCK"


def test_api_not_running(tmp_path, serve, capsys) -> None:
    fake = serve()
    fake.server.shutdown()
    fake.server.server_close()
    assert go(tmp_path, fake, folder(tmp_path))[0] == 2
    assert "does not answer" in capsys.readouterr().err


def test_database_down(tmp_path, serve, capsys) -> None:
    assert go(tmp_path, serve({"status": "ok", "db": "down"}), folder(tmp_path))[0] == 2
    assert "database is down" in capsys.readouterr().err


def test_somebody_elses_open_case_is_not_closed(tmp_path, serve, capsys) -> None:
    fake = serve(foreign=str(uuid.UUID(int=5)))
    assert go(tmp_path, fake, folder(tmp_path))[0] == 2
    assert "already has an open case" in capsys.readouterr().err and fake.cases == 0


def test_folders_inside_the_repo_are_refused(tmp_path, serve, capsys) -> None:
    args = folder(tmp_path)
    code = c7.main([*args, "--api", serve().url, "--field-id", FIELD, "--out", str(ROOT / "engine" / "reports")])
    assert code == 2 and "inside the repository" in capsys.readouterr().err


@pytest.mark.parametrize("row,message", [
    ("../p0.jpg,,,,,,yes", "plain file name"), ("missing.jpg,,,,,,yes", "not in"), ("p0.jpg,,,,,,yes\nP0.jpg,,,,,,yes", "twice"),
])
def test_bad_labels_file(tmp_path, serve, capsys, row, message) -> None:
    args = folder(tmp_path)
    (tmp_path / "labels.csv").write_text(",".join(c7.LABEL_COLUMNS) + "\n" + row + "\n", encoding="utf-8")
    assert go(tmp_path, serve(), args)[0] == 2
    assert message in capsys.readouterr().err

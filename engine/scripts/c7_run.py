"""C7: send real field photos to the real API and count what happens.

Protocol, measures and limits: engine/docs/c7_real_photo_plan.md.

    python engine/scripts/c7_run.py --api http://localhost:8000 --field-id <uuid> \
        --photos D:/c7/photos --labels D:/c7/labels.csv --out D:/c7/results

    python engine/scripts/c7_run.py --photos ... --labels ... --clean-to D:/c7/clean
        only writes copies without location data; sends nothing

Answers to the engine's questions (--answers):
    ask       the person who saw the plant answers in this window (default)
    not_sure  always "not sure"            NOT a real escalation rate
    stop      stop at the first question   NOT a real escalation rate

- Photos and results must be outside the repository; the script refuses folders inside it.
- The originals are never changed.  Metadata is removed from the bytes in memory before sending:
  everything except the rotation tag, so GPS, phone id and embedded thumbnails go.  The picture
  itself is not compressed again (that could change the API's blur check).
- Photos over 5 MB are counted and not sent; they are never shrunk.
- T is never applied here; the API's probabilities are used as they come.
- Use a TEST field.  Each photo starts a new case and replaces the previous one of this run.
  If the field already has an open case from somebody else, the script stops.

Needs only the standard library and Pillow (PyYAML, if present, shows the questions in English).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import struct
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zlib
from collections import Counter
from datetime import datetime
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
CLASS_NAMES = ROOT / "disease_classifier_v1" / "class_names.json"
LABEL_COLUMNS = ["file", "label_or_empty", "label_source", "phone_model", "light", "district", "consent_ok"]
CONSENT_OK = {"yes", "not_farm"}
MAX_BYTES = 5 * 1024 * 1024  # docs/contracts/openapi.yaml: 5 MB per photo
LOW_CONFIDENCE = 0.40  # ood_max_prob; the API does not return a real OOD score
BINS = (0.40, 0.60, 0.85, 0.97)
GPS_IFD, ORIENTATION = 0x8825, 0x0112
MAX_QUESTIONS = 10  # safety stop only; the engine asks at most 3
RESULT_COLUMNS = [
    "file", "label", "label_source", "phone_model", "light", "district", "server", "answer_mode", "outcome",
    "detail", "case_id", "top1", "top1_prob", "top2", "top2_prob", "top3", "top3_prob", "low_confidence",
    "questions_asked", "answers", "final_disease", "final_posterior",
]


class Stop(Exception):
    """A clear message for the person running the script; no traceback."""


# ---- photos: remove the metadata without touching the picture ------------------------
def _orientation_tiff(value: int) -> bytes:
    """The smallest EXIF block: one entry, the rotation tag."""
    return b"II*\x00\x08\x00\x00\x00" + struct.pack("<HHHIHHI", 1, ORIENTATION, 3, 1, value, 0, 0)


def _clean_jpeg(data: bytes, orientation: int) -> bytes:
    out = bytearray(b"\xff\xd8")
    if orientation != 1:
        body = b"Exif\x00\x00" + _orientation_tiff(orientation)
        out += b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body
    i = 2
    while i + 1 < len(data):
        if data[i] != 0xFF:
            raise ValueError("damaged JPEG")
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        if marker == 0xD9:  # end of the picture: anything after it (second photo, video) is dropped
            return bytes(out + b"\xff\xd9")
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            out += data[i:i + 2]
            i += 2
            continue
        if i + 4 > len(data):
            break
        end = i + 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
        if end < i + 4 or end > len(data):
            break
        body = data[i + 4:end]
        # Kept: JFIF (E0), Adobe colour (EE), ICC colour profile (E2).  Dropped: every other
        # application block (EXIF, XMP, IPTC, maker notes, multi-picture) and comments.
        dropped = marker == 0xFE or (0xE0 <= marker <= 0xEF and not (
            (marker == 0xE0 and body.startswith(b"JFIF\x00")) or (marker == 0xEE and body.startswith(b"Adobe"))
            or (marker == 0xE2 and body.startswith(b"ICC_PROFILE\x00"))))
        if not dropped:
            out += data[i:end]
        i = end
        if marker == 0xDA:  # picture data: runs until the next real marker
            start = i
            while i + 1 < len(data) and not (data[i] == 0xFF and data[i + 1] not in (0x00, *range(0xD0, 0xD8))):
                i += 1
            if i + 1 >= len(data):
                break
            out += data[start:i]
    raise ValueError("damaged JPEG")


def _clean_png(data: bytes, orientation: int) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    keep = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"sBIT", b"cICP"}
    out, i = bytearray(data[:8]), 8
    while i + 12 <= len(data):
        size, kind = struct.unpack(">I4s", data[i:i + 8])
        end = i + 12 + size
        if end > len(data):
            break
        if kind in keep:
            out += data[i:end]
        if kind == b"IHDR" and orientation != 1:
            out += chunk(b"eXIf", _orientation_tiff(orientation))
        if kind == b"IEND":
            return bytes(out)
        i = end
    raise ValueError("damaged PNG")


def clean_photo(data: bytes) -> tuple[bytes, str]:
    """(the photo without metadata, its MIME type).  ValueError if it is not a usable JPEG/PNG."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            kind, turn = img.format, img.getexif().get(ORIENTATION, 1)
    except Exception as exc:  # Pillow raises many types for a broken file
        raise ValueError("not a readable image") from exc
    turn = turn if turn in range(1, 9) else 1
    if data[:3] == b"\xff\xd8\xff":  # an iPhone/Samsung multi-picture JPEG is called "MPO" by Pillow
        clean, mime = _clean_jpeg(data, turn), "image/jpeg"
    elif kind == "PNG":
        clean, mime = _clean_png(data, turn), "image/png"
    else:
        raise ValueError(f"{kind} is not JPEG or PNG")
    with Image.open(io.BytesIO(clean)) as img:  # look again before anything leaves this PC
        if img.getexif().get_ifd(GPS_IFD) or "xmp" in img.info:
            raise RuntimeError("location data is still in the photo; nothing was sent")
    return clean, mime


# ---- labels.csv ----------------------------------------------------------------------
def read_labels(path: Path, photos: Path) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as f:  # Excel writes a BOM
            reader = csv.DictReader(f)
            if reader.fieldnames != LABEL_COLUMNS:
                raise Stop(f"{path}: the columns must be exactly {','.join(LABEL_COLUMNS)}; found {reader.fieldnames}")
            rows = [{k: (v or "").strip() for k, v in r.items() if k} for r in reader]
    except OSError as exc:
        raise Stop(f"cannot read {path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise Stop(f"{path} is not UTF-8. In Excel choose 'CSV UTF-8'.") from exc
    rows = [r for r in rows if any(r.values())]
    if not rows:
        raise Stop(f"{path} has no rows")
    seen = set()
    for r in rows:
        name = r["file"]
        if not name or Path(name).name != name or "/" in name or "\\" in name:
            raise Stop(f"labels.csv: 'file' must be a plain file name, got {name!r}")
        if name.lower() in seen:
            raise Stop(f"labels.csv: {name} is listed twice")
        seen.add(name.lower())
        if not (photos / name).is_file():
            raise Stop(f"labels.csv lists {name}, but it is not in {photos}")
    return rows


def outside_repo(path: Path, what: str) -> Path:
    path = path.resolve()
    if path == ROOT or ROOT in path.parents:
        raise Stop(f"{what} is inside the repository ({path}). Farm photos and results must stay outside it.")
    return path


# ---- the API ---------------------------------------------------------------------------
class Api:
    def __init__(self, base: str, timeout: float = 60) -> None:
        if urllib.parse.urlsplit(base).scheme not in ("http", "https"):
            raise Stop(f"--api must start with http:// or https://, got {base!r}")
        self.base, self.timeout = base.rstrip("/"), timeout

    def call(self, method: str, path: str, body: bytes | None = None, kind: str = "") -> tuple[int, dict]:
        req = urllib.request.Request(self.base + path, data=body, method=method)
        if kind:
            req.add_header("Content-Type", kind)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as exc:
            status, raw = exc.code, exc.read()
        except OSError as exc:  # refused, unknown host, timeout
            raise Stop(f"The API at {self.base} does not answer ({exc}). Is it running? Ask A, or start it as in README.md.") from exc
        try:
            reply = json.loads(raw)
        except ValueError:
            reply = {}
        return status, reply if isinstance(reply, dict) else {}

    def check(self, allow_mock: bool) -> str:
        status, health = self.call("GET", "/healthz")
        if status != 200 or health.get("status") != "ok":
            raise Stop(f"{self.base}/healthz answered HTTP {status}; this is not the Krishimitra API.")
        if health.get("mock"):
            if not allow_mock:
                raise Stop(f"{self.base} is a MOCK server (the client's fake answers), not the real API. "
                           "Start the real API on another port, for example 8001.")
            return "MOCK"
        if health.get("db") != "ok":
            raise Stop(f"The API at {self.base} runs, but its database is down.")
        return "real"

    def diagnose(self, field_id: str, photo: bytes, mime: str, **fields: str) -> tuple[int, dict]:
        mark = uuid.uuid4().hex
        parts = [f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                 for k, v in {"field_id": field_id, **fields}.items()]
        # The file's own name is not sent: it can hold a date or a place.
        parts.append(f'--{mark}\r\nContent-Disposition: form-data; name="photos"; filename="leaf"\r\n'
                     f"Content-Type: {mime}\r\n\r\n".encode() + photo + f"\r\n--{mark}--\r\n".encode())
        return self.call("POST", "/health/diagnose", b"".join(parts), f"multipart/form-data; boundary={mark}")

    def answer(self, case_id: str, question_id: str, option_id: str) -> tuple[int, dict]:
        body = json.dumps({"case_id": case_id, "question_id": question_id, "option_id": option_id}).encode()
        return self.call("POST", "/health/answer", body, "application/json")


def error_text(status: int, reply: dict) -> str:
    message = reply.get("message") or {}
    return f"HTTP {status} {reply.get('error_code', '')} {message.get('key', '')} {message.get('params', '')}".strip()


# ---- questions -------------------------------------------------------------------------
def english() -> dict[str, str]:
    try:
        import yaml
    except ImportError:
        return {}
    texts: dict[str, str] = {}
    for name in ("message_keys.yaml", "message_keys_b.yaml"):  # B's file has the newer question texts
        path = ROOT / "docs" / "contracts" / name
        if path.exists():
            found = yaml.safe_load(path.read_text("utf-8")) or {}
            texts |= {k: v["en"] for k, v in found.items() if isinstance(v, dict) and v.get("en")}
    return texts


def ask_person(file: str, step: dict, texts: dict[str, str]) -> str:
    def text(message: dict, fallback: str) -> str:
        return texts.get(message.get("key", ""), fallback)

    options = step["options"]
    print(f"\n{file}: question {step['question_number']}: {text(step['text'], step['question_id'])}")
    for i, o in enumerate(options, 1):
        print(f"  {i}. {text(o['label'], o['option_id'])}")
    while True:
        try:
            got = input("Number: ").strip()
        except EOFError:
            raise Stop("No answer could be read. Use --answers not_sure or stop when nobody is at the keyboard.") from None
        if got.isdigit() and 1 <= int(got) <= len(options):
            return options[int(got) - 1]["option_id"]
        print(f"Please type a number from 1 to {len(options)}.")


# ---- one photo ---------------------------------------------------------------------------
class Runner:
    def __init__(self, api: Api, field_id: str, server: str, mode: str) -> None:
        self.api, self.field_id, self.server, self.mode = api, field_id, server, mode
        self.my_cases: set[str] = set()
        self.texts = english() if mode == "ask" else {}

    def send(self, photo: bytes, mime: str) -> tuple[int, dict]:
        status, reply = self.api.diagnose(self.field_id, photo, mime)
        if status == 409 and reply.get("error_code") == "OPEN_CASE_EXISTS":
            old = str(reply["message"]["params"]["case_id"])
            if old not in self.my_cases:
                raise Stop(f"Field {self.field_id} already has an open case ({old}) that this run did not make. "
                           "Use a new test field; the script does not close other people's cases.")
            status, reply = self.api.diagnose(self.field_id, photo, mime, existing_case_id=old, same_problem="false")
        if status == 404:
            raise Stop(f"The API does not know field {self.field_id}. POST /fields saves nothing today: ask A for a test field.")
        return status, reply

    def run(self, row: dict[str, str], path: Path) -> dict[str, object]:
        res: dict[str, object] = dict.fromkeys(RESULT_COLUMNS, "")
        res |= {k: row[k] for k in ("file", "label_source", "phone_model", "light", "district")}
        res |= {"label": row["label_or_empty"], "server": self.server, "answer_mode": self.mode}
        if row["consent_ok"].lower() not in CONSENT_OK:
            return res | {"outcome": "not_sent_no_consent"}
        try:
            photo, mime = clean_photo(path.read_bytes())
        except ValueError as exc:
            return res | {"outcome": "not_sent_unreadable", "detail": str(exc)}
        if len(photo) > MAX_BYTES:
            return res | {"outcome": "not_sent_over_5mb", "detail": f"{len(photo)} bytes"}

        status, reply = self.send(photo, mime)
        if status != 200:
            return res | {"outcome": "api_error", "detail": error_text(status, reply)}
        res["case_id"] = reply["case_id"]
        self.my_cases.add(str(reply["case_id"]))
        for i, t in enumerate(reply["top3"][:3], 1):
            res |= {f"top{i}": t["disease_id"], f"top{i}_prob": t["prob"]}
        if reply["top3"]:
            res["low_confidence"] = "yes" if reply["top3"][0]["prob"] < LOW_CONFIDENCE else "no"

        step, answers = reply["next"], []
        res["questions_asked"] = 0
        while step["type"] == "question":
            res["questions_asked"] = len(answers) + 1
            if self.mode == "stop" or len(answers) >= MAX_QUESTIONS:
                return res | {"outcome": "stopped_at_question", "detail": step["question_id"],
                              "answers": "; ".join(answers)}
            option = "not_sure" if self.mode == "not_sure" else ask_person(row["file"], step, self.texts)
            answers.append(f"{step['question_id']}={option}")
            res["answers"] = "; ".join(answers)
            status, step = self.api.answer(str(res["case_id"]), step["question_id"], option)
            if status != 200:
                return res | {"outcome": "api_error", "detail": error_text(status, step)}
        if step["type"] == "retake":
            return res | {"outcome": "retake", "detail": step["reason"]["key"], "questions_asked": ""}
        if step["type"] == "diagnosis":
            return res | {"outcome": "confirmed", "final_disease": step["disease_id"], "final_posterior": step["posterior"]}
        return res | {"outcome": "escalated", "detail": step["reason"]["key"]}


# ---- summary: counts, no percentages -----------------------------------------------------
def summary(results: list[dict], listed: int, unlisted: list[str], server: str, api: str, mode: str,
            threshold: float | None, classes: list[str], stopped: str) -> str:
    out = Counter(r["outcome"] for r in results)
    judged = [r for r in results if r["top1"]]  # the model gave probabilities, so the gate passed
    gate_seen = len(judged) + out["retake"]
    sent = sum(not str(r["outcome"]).startswith("not_sent") for r in results)
    lines = ["# C7 real-photo run", ""]
    if server == "MOCK":
        lines += ["**NOT REAL RESULTS: a mock server answered. This only shows that the script works.**", ""]
    if stopped:
        lines += [f"**INCOMPLETE: the run stopped early. {stopped}**", ""]
    lines += [
        f"- Run: {datetime.now():%Y-%m-%d %H:%M}, server {api} ({server}), answers: {mode}",
        f"- Confirm threshold of the server: {threshold if threshold is not None else 'not given; ask A (the API does not return it)'}",
        "- Counts only. With 30 to 50 photos, one photo more or less changes any rate by 2 to 3 points.", "",
        "## Photos",
        f"- listed in labels.csv: {listed}; handled: {len(results)}; sent to the API: {sent}",
        f"- in the folder but not in labels.csv (not sent): {len(unlisted)}" + (f" ({', '.join(unlisted)})" if unlisted else ""),
        f"- not sent, no consent: {out['not_sent_no_consent']}",
        f"- not sent, over 5 MB: {out['not_sent_over_5mb']} (never shrunk; tell D and A if this is many)",
        f"- not sent, not a readable JPEG or PNG: {out['not_sent_unreadable']}",
        f"- API errors: {out['api_error']}", "",
        "## Input gate",
        f"- passed: {len(judged)} of {gate_seen}",
        f"- retake asked: {out['retake']} of {gate_seen}",
    ]
    for reason, n in sorted(Counter(r["detail"] for r in results if r["outcome"] == "retake").items()):
        lines.append(f"  - {reason}: {n}")

    lines += ["", f"## CNN top probability ({len(judged)} photos that passed the gate)"]
    edges = (0.0, *BINS, None)
    for lo, hi in zip(edges, edges[1:]):
        n = sum(lo <= float(r["top1_prob"]) and (hi is None or float(r["top1_prob"]) < hi) for r in judged)
        lines.append(f"- {f'{lo:.2f} to below {hi:.2f}' if hi is not None else f'{lo:.2f} and above'}: {n}")
    low = sum(r["low_confidence"] == "yes" for r in judged)
    lines += ["", f"- **low confidence (top probability below 0.40): {low} of {len(judged)}.** "
              "This is not an OOD score; the API does not return one.", "", "## Questions"]
    asked = [r for r in judged if r["questions_asked"]]
    lines.append(f"- at least one question: {len(asked)} of {len(judged)}")
    if mode != "stop":
        lines.append(f"- questions in total: {sum(int(r['questions_asked']) for r in asked)}")

    decided = out["confirmed"] + out["escalated"]
    if mode == "ask":
        lines += ["", "## Decisions (questions answered by a person)", f"- escalated: {out['escalated']} of {decided}",
                  f"- confirmed: {out['confirmed']} of {decided}"]
    else:
        lines += ["", f"## Decisions with --answers {mode}: NOT a real escalation rate",
                  "Nobody who saw the plant answered the questions. Do not compare these counts with the hold-out numbers.",
                  f"- confirmed: {out['confirmed']}; escalated: {out['escalated']}; stopped at the first question: {out['stopped_at_question']}"]
    for reason, n in sorted(Counter(r["detail"] for r in results if r["outcome"] == "escalated").items()):
        lines.append(f"  - {reason}: {n}")

    labelled = [r for r in results if r["label"]]
    sourced = [r for r in labelled if r["label_source"]]
    known = [r for r in sourced if r["label"] in classes]
    usable = [r for r in known if r["top1"]]
    lines += ["", "## Accuracy: only photos whose disease is known",
              f"- **rows with a known label and a source: {len(known)}**; of these the model judged {len(usable)}"]
    if usable:
        done = [r for r in usable if r["outcome"] == "confirmed"]
        right = sum(r["final_disease"] == r["label"] for r in done)
        lines += [f"- CNN top answer right: {sum(r['top1'] == r['label'] for r in usable)} of {len(usable)}",
                  f"- confirmed and right: {right} of {len(usable)}; confirmed and WRONG: {len(done) - right} of {len(usable)}; "
                  f"not confirmed: {len(usable) - len(done)} of {len(usable)}"]
        for source, n in sorted(Counter(r["label_source"] for r in usable).items()):
            lines.append(f"  - label source: {source}: {n}")
    else:
        lines.append("- No accuracy can be given.")
    if len(labelled) > len(sourced):
        lines.append(f"- labelled without a source, left out: {len(labelled) - len(sourced)}")
    other = [r for r in sourced if r["label"] not in classes]
    if other:
        lines.append(f"- label is not one of the model's 10 classes, left out ({len(other)}); check the spelling: "
                     + ", ".join(f"{r['file']}={r['label']} -> {r['outcome']} {r['final_disease']}".strip() for r in other))
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--api", help="address of the API, for example http://localhost:8000")
    ap.add_argument("--field-id", help="id of a TEST field in the API's database (ask A)")
    ap.add_argument("--photos", type=Path, required=True)
    ap.add_argument("--labels", type=Path, required=True)
    ap.add_argument("--out", type=Path, help="new or existing folder for the results, outside the repository")
    ap.add_argument("--answers", choices=("ask", "not_sure", "stop"), default="ask")
    ap.add_argument("--server-threshold", type=float, help="the server's confirm_threshold, written in the summary")
    ap.add_argument("--allow-mock", action="store_true", help="try the script on a mock; the summary says it is not real")
    ap.add_argument("--clean-to", type=Path, help="only write copies without metadata to this folder; send nothing")
    a = ap.parse_args(argv)
    try:
        photos = outside_repo(a.photos, "--photos")
        if not photos.is_dir():
            raise Stop(f"--photos: {photos} is not a folder")
        rows = read_labels(outside_repo(a.labels, "--labels"), photos)
        if a.clean_to:
            target = outside_repo(a.clean_to, "--clean-to")
            if target == photos:
                raise Stop("--clean-to must be another folder; the originals are never changed")
            target.mkdir(parents=True, exist_ok=True)
            written = 0
            for r in rows:
                if r["consent_ok"].lower() not in CONSENT_OK:
                    print(f"skipped (no consent): {r['file']}")
                    continue
                try:
                    data, _ = clean_photo((photos / r["file"]).read_bytes())
                except ValueError as exc:
                    print(f"skipped ({exc}): {r['file']}")
                    continue
                (target / r["file"]).write_bytes(data)
                written += 1
            print(f"{written} photos without metadata written to {target}")
            return 0

        if not (a.api and a.field_id and a.out):
            raise Stop("--api, --field-id and --out are needed (or use --clean-to)")
        try:
            uuid.UUID(a.field_id)
        except ValueError:
            raise Stop(f"--field-id is not a valid id: {a.field_id!r}") from None
        out = outside_repo(a.out, "--out")
        api = Api(a.api)
        server = api.check(a.allow_mock)
        names = {r["file"].lower() for r in rows}
        unlisted = sorted(p.name for p in photos.iterdir()
                          if p.is_file() and p.name.lower() not in names and p.resolve() != a.labels.resolve())
        runner, results, stopped = Runner(api, a.field_id, server, a.answers), [], ""
        for r in rows:
            try:
                results.append(runner.run(r, photos / r["file"]))
            except (Stop, KeyboardInterrupt) as exc:  # keep what was measured so far
                stopped = str(exc) or "Stopped by the user."
                break
            print(f"{r['file']}: {results[-1]['outcome']} {results[-1]['detail']}".rstrip())
        if results:
            out.mkdir(parents=True, exist_ok=True)
            stem = f"c7_{datetime.now():%Y%m%d_%H%M%S}_{a.answers}"
            with (out / f"{stem}.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, RESULT_COLUMNS)
                w.writeheader()
                w.writerows(results)
            text = summary(results, len(rows), unlisted, server, a.api, a.answers, a.server_threshold,
                           json.loads(CLASS_NAMES.read_text("utf-8")), stopped)
            (out / f"{stem}.md").write_text(text, encoding="utf-8")
            print(f"\n{text}\nWritten: {out / stem}.csv and .md")
        if stopped:
            raise Stop(stopped)
    except Stop as exc:
        print(f"c7_run: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

# Real-server test log (Day 11)

Server: Navya's backend (`main` at 310d808, `/answer` and `/cases` real), model on this laptop's CPU. App: `api.config.json` mode `real`, routes through the Vite proxy at `http://192.168.1.2:5173/api`.

## Part 1: done on the laptop, with dataset image files (curl through the same proxy the phone uses)

This proves the routes, the replies and the timings. It is **not** the phone test: no phone camera, no phone browser, no compression step.

| # | Photo (file) | Retake? | Questions asked | Result |
|---|---|---|---|---|
| 1 | `training/data/paddy/train_images/blast/109843.jpg` | no | 1: `q_lesion_shape` (answered "pointed at both ends") | blast, confirmed (0.90). First reply took 1.0 s |
| 2 | `data/gate_synthetic/100039__motion_s4.jpg` | **yes**, `gate.blurry`, state `RETAKE` | none | Resent to the same `case_id` with `blast/100004.jpg`: confirmed at once, blast 0.998, no question |
| 3 | `training/data/paddy/train_images/blast/107889.jpg` | no | 3: `q_lesion_location`, `q_lesion_shape`, `q_yellow_start`, all "Not sure" | **escalation**, `esc.reason.low_confidence`, KCC 1800-180-1551. First top3: bacterial leaf blight 0.37, tungro 0.31, brown spot 0.24 |
| 4 | a generated green noise image (not a leaf) | no | 1 (`q_lesion_location`) | **Not stopped by the gate**: top3 starts with `normal` 0.34. The gate does not recognise "not a leaf" for a plain green picture. Real grass photos (Part 2) must be tried |

Other behaviours, checked the same way:

| Situation | What the server did | What the app does |
|---|---|---|
| Same answer sent twice (case already confirmed) | `409 CASE_WRONG_STATE`, key `err.case.already_decided`, `params.get_case` | `sendAnswer` calls `GET /health/cases/{id}` and moves on to `next` (the diagnosis) |
| `GET /health/cases/{id}` | 200 with `next` of the current state, in `ASKING`, `CONFIRMED` and `ESCALATED` | used for the 409 recovery and when the app is reopened |
| Second photo on a field that has an open case | `409 OPEN_CASE_EXISTS`, `params.case_id` | "Is this the same problem?" dialog (Day 10) |
| ... answered Yes (`same_problem=true`) | the same `case_id` comes back, state `CONFIRMED` | continues that case |
| ... answered No (`same_problem=false`) | a new `case_id`, state `ASKING` | new check |
| `POST /health/plan/{case_id}` for a real case id | not on the real server: goes to the mock, which accepts a case it has not seen (`npm run mock:plans` only) and answers with the sample plan | plan screen with "Sample plan" |
| Backend stopped | the Vite proxy answers `502`, empty body | upload: "Service is temporarily busy" + Retry, photos kept. Status line: `not reachable` |

Not run on a screen yet (needs a browser on the phone): the Malayalam text of each screen. Many questions and options have no Malayalam in the contract file (`ml_status: empty`), so they show in English until B and a native speaker fill them.

## Part 2: real phone photos (to fill in on the phone)

Do these on the phone, in this order, with the app opened as in `README.md`. Write one line per photo. Delete the examples that do not apply.

| # | What was photographed | How (camera / laptop screen) | Retake? (reason shown) | Questions asked (screen text) | Result | Seconds from "Analyse" to answer |
|---|---|---|---|---|---|---|
| 1 | Grass or garden leaf, in good light | camera | | | | |
| 2 | Same leaf, hand shaking or out of focus | camera | | | | |
| 3 | Same leaf, in a dark corner / covered by a hand | camera | | | | |
| 4 | Dataset photo `blast/109843.jpg` on the laptop screen | camera, screen at full brightness, no glare | | | | |
| 5 | Dataset photo `blast/107889.jpg` on the laptop screen | camera | | | | |
| 6 | Dataset photo from another class (`brown_spot` or `normal`) | camera | | | | |

Tips: for the screen photos put the image full screen, brightness high, hold the phone 15 to 20 cm away, fill the frame with the leaf. A photo of a screen can show a moire pattern; if the app asks for a retake, note the reason: that is a result too.

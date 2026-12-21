# Demo script (about 4 minutes, one page)

Language: start in Malayalam, switch to English once (button top right) to show both.
Plan screens carry the label "Sample plan" until the real plan generator is behind `/health/plan`.

## Before you start
- Laptop and phone on the same Wi-Fi. Backend running for the real run, or `npm run mock` for the safe run.
- `npm run dev`, open the **Network** address on the phone. In dev, the line under the header must say `Server: real - connected` (or `mock`).
- Real server: add `?field=<field id>` to the address (the e2e script prints one). Mock: no field needed.
- Copy the 3 photos below to the phone (gallery). Clear the app's saved data first so it starts at the tips screen.

## The 3 photos (all from the project data, not our own claims about accuracy)
1. **Clear blast leaf**: `training/data/paddy/train_images/blast/109843.jpg`. Real server: asks questions, then confirms blast. (`.../blast/100004.jpg` is so clear that the server confirms at once, with no questions: use it only if you want a short run.)
2. **Blurry photo (retake)**: `data/gate_synthetic/100039__motion_s4.jpg`. The server answers "photo is blurry" (`gate.blurry`).
3. **Hard case that escalates**: needs the mock for now, because the real `/health/answer` is still a stub (it always says blast, 0.93). Open the app with `?prefer=example%3Descalate_late` on the mock: questions are asked, then "We are not sure". Real photo to attach: `training/data/paddy/train_images/blast/107889.jpg` (the CNN is unsure about it).

## What to tap, and one sentence per screen

| Screen | Tap | Say |
|---|---|---|
| Tips | Next | "The app asks for one leaf, good light, a steady hand." |
| Capture | Gallery, photo 2 (blurry), Analyse | "A blurry photo is not guessed at." |
| Retake | Gallery, photo 1 (clear), Analyse | "It tells the farmer what was wrong and asks again." |
| Question 1 | pick an answer, Next | "Two or three simple questions, with 'Not sure' always allowed." |
| Question 2 | pick an answer, Next | "Each answer narrows the choice; nothing is typed." |
| Result | (read it) | "A named disease with a plain word, 'Very likely', never a percentage." |
| Plan (Sample plan) | Treatment type, harvest days, View plan | "A dated plan with dose per field; this plan is a sample until the plan generator is connected." |
| Offline | switch on airplane mode, close the app, reopen | "The saved plan opens with no internet." |
| Language | tap English / മലയാളം | "Same screens in both languages." |
| Same problem | with a case open, clear app data, send a photo again | "If a check is already open, the app asks: is this the same problem?" Tap Yes (continues) or No (new check). |
| Escalation (mock, photo 3) | Call, or "Show this to the officer" | "When we are not sure, we say so and send the farmer to a person." |

## If something goes wrong
- Server not reachable: the Retry button on screen is part of the story; say "the app keeps the photos".
- Wrong screen: clear the app's site data, reload.

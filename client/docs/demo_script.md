# Demo script (about 4 minutes, one page): real server

Language: start in Malayalam, switch to English once (button top right) to show both.
**This build:** photo check, questions and diagnosis come from the real server. The treatment plan also comes from the real server but is still a **sample** (always the blast example, whatever was answered): the plan screen says "Sample plan" on purpose. Say so.

## Before you start (once, 10 minutes before)
Full steps: `client/README.md`, "Real server on your phone".
1. Database up, backend running (`/healthz` gives `ok`), `npm run mock:plans`, `npm run dev` with `"mode": "real"`.
2. Make two fresh fields (a field can hold only one open case): `cd backend` then `..\.venv\Scripts\python ..\client\scripts\new_field.py 2`. Call them **A** and **B**.
3. Phone: same Wi-Fi, open `http://<laptop Wi-Fi IP>:5173/?field=<A>`. The line under the header must say `Server: real - connected`.
4. Copy the 3 photos below to the phone gallery. Clear the app's site data so it starts at the tips screen.
5. Do one full dry run before recording (it uses up fields A and B: make 2 new ones afterwards).

## The 3 photos (all from the project data; the screen says what the server answered, not our claim about accuracy)
| | File | What the real server did when tried on 2026-12-21 |
|---|---|---|
| 1 | `training/data/paddy/train_images/blast/109843.jpg` | asks 1 question ("What shape are the spots on the leaf?"), then blast, "Very likely" |
| 2 | `data/gate_synthetic/100039__motion_s4.jpg` (blurry) | "photo is blurry": retake screen. Then send photo 1 on the retake |
| 3 | `training/data/paddy/train_images/blast/107889.jpg` | asks 3 questions; with "Not sure" three times it ends in "We are not sure": escalation to a person |

If the model gives a different first question on the day, answer what the screen asks: the taps are the same (pick, Next).

## What to tap (field A, photos 2 then 1, then the plan)

| Screen | Tap | Say |
|---|---|---|
| Tips | Next | "The app asks for one leaf, good light, a steady hand." |
| Capture | Choose from gallery, **photo 2 (blurry)**, Check leaf | "A blurry photo is not guessed at." |
| Retake | read the reason, Choose from gallery, **photo 1**, Check leaf | "It tells the farmer what was wrong and asks again." (A short "Checking your leaf photo" spinner shows while the server works.) |
| Question 1 of 3 | "Long spots, pointed at both ends", Next | "Simple pictures and words; 'Not sure' is always allowed." |
| Result | read it | "A named disease with a plain word, 'Very likely', never a percentage." |
| View treatment plan | Organic, harvest days (type 40), View plan | "A dated plan with dose per field. **This plan is a sample**: the plan generator is not connected yet; the screen says so." |
| Offline | switch on airplane mode, close the app, reopen | "The saved plan opens with no internet." Switch airplane mode off. |
| Language | tap English / മലയാളം | "Same screens in both languages." |

## Same problem (still field A, the case is open)
| Screen | Tap | Say |
|---|---|---|
| (clear the app's site data so it starts at the tips) Tips, Capture | Next, Choose from gallery, photo 1, Check leaf | "The farmer sends a photo again for the same field." |
| "Is this the same problem?" | **Yes** (continues) or **No, a new problem** | "If a check is already open, the app asks instead of guessing." |

## Escalation (field B: open `http://<laptop IP>:5173/?field=<B>` in a new tab)
| Screen | Tap | Say |
|---|---|---|
| Tips, Capture | Next, Choose from gallery, **photo 3**, Check leaf | "A hard leaf." |
| Question 1, 2, 3 | **Not sure**, Next (three times) | "The farmer does not know, and the app does not pretend." |
| "We are not sure" | Call (KVK line), or "Show this to the officer" | "When we are not sure, we say so and send the farmer to a person." |

## If something goes wrong
- "Service is temporarily busy" with Retry: the backend or Wi-Fi dropped. Say "the app keeps the photos", fix it, tap Retry.
- First photo takes about 1 second on this laptop; if it spins for more than 10 seconds, check the backend window.
- A photo says "retake" when you did not expect it (glare, a screen photo): that is the gate working. Use the original file from the gallery instead.
- `409`/"same problem" dialog on a fresh run: that field already has an open case. Use another field id.
- Wrong screen: clear the app's site data, reload.

# C7: real-photo test plan (member C)

**Status: prepared, no real photo tested yet.** Script: `engine/scripts/c7_run.py`.

## 1. What this test can and cannot say

- **We have no expert to confirm diseases, so for most field photos we cannot measure accuracy.** We only see how the app behaves.
- Accuracy is counted only for photos whose disease is known, for example a field a Krishi Bhavan officer has diagnosed. The source must be in `labels.csv`. Our own opinion, the app's answer or a web search is **not** a source.
- **30 to 50 photos give only rough numbers.** One photo moves a rate by 2 to 3 points, so we report counts ("4 of 38"), not percentages.
- Photos from one field or one phone resemble each other, so 40 photos from 3 fields say less than 40 from 20 fields. Report the number of fields and phones too.
- The people who take the photos are us, not farmers. Farmers' photos may be worse.

## 2. What we measure

| Measure | From | Note |
|---|---|---|
| Gate: passed, and retakes by reason (blurry, dark, overexposed) | API reply | |
| CNN top probability, in 5 groups | `top3` | T is already in it; never apply it again |
| **Low confidence (top probability below 0.40)** | `top3` | not an OOD score: the API does not return one (asked of A) |
| Photos with at least one question, and total questions | API reply | |
| Escalations, by reason | API reply | real only when a person who saw the plant answers (`--answers ask`) |
| Photos over 5 MB, unreadable, or without consent | script | counted, not sent |
| Accuracy, with the number of known labels next to it | `labels.csv` | known labels with a source only |

`--answers not_sure` and `--answers stop` are reported separately and marked **"NOT a real escalation rate"**.

### Numbers to compare with (dataset photos, not field photos)

| | confirm 0.85 (live) | confirm 0.95 | confirm 0.97 (provisional) |
|---|---|---|---|
| Escalated, hold-out, clean | 145 of 15100 | 404 of 15100 | 645 of 15100 |
| Escalated, hold-out, damaged copies | 381 of 19180 | 990 of 19180 | 1472 of 19180 |
| Photos with at least one question, all test photos | 51 of 1514 | not counted | 211 of 1514 |

- Escalations: runs with simulated farmers (20% wrong answers), `engine/reports/c5_report.md`. Question counts: `engine/scripts/g3_check.py`.
- The gate refused 22 of the 1514 test photos. Low confidence: 2 of 1514.
- Field photos will probably do worse. Compare only with the column of the threshold the server really used.

## 3. Taking the photos

1. **30 to 50 photos, any phone.** Aim for 3 or more phones and 10 or more fields. Include about 10 healthy-looking leaves.
2. One leaf or plant part per photo, as the app asks. Do not delete bad photos: retakes are a result.
3. **Before running the app,** a second person marks which photos look good to the eye (sharp, leaf clearly visible). Section 5 needs this list.
4. **Write down at once:** phone model, time of day and light, district. If the disease is known: who said so, and when.
5. Note what the plant looked like (spots, leaf colour, plant height, grains), so the same person can answer the app's questions honestly later. "Not sure" is a valid answer.
6. **No faces, people, house names, vehicle numbers or documents.** If one is in the picture, delete the photo.
7. **On a farm, ask the farmer first.** Say what the photo is for and that no name or place is kept. No consent, no photo. Do not write the farmer's name anywhere.
8. **Never store a place beyond the district**: not in file names, notes or `labels.csv`.

### Location data (EXIF GPS)

- Best: turn off location in the phone's camera settings first.
- Copy the photos by cable. Chat apps shrink photos, which changes the result.
- Before anyone else gets the photos, make clean copies, check them, and then delete the originals from the PC and the phone:
  ```powershell
  python engine/scripts/c7_run.py --photos D:\c7\original --labels D:\c7\labels.csv --clean-to D:\c7\photos
  ```
- `c7_run.py` also cleans every photo in memory before sending. It removes all metadata (GPS, phone id, XMP, comments, extra pictures or video after the photo) and keeps only the rotation. The picture is not compressed again.
- iPhones: set the camera to "Most Compatible" (JPEG). HEIC is not accepted.

### Where the photos are kept

**Outside the repository, and never committed.** The script refuses folders inside it. Delete the photos when C7 is finished, unless the farmer agreed to longer. The API keeps its own copies in `data/images` on A's PC (ignored by git): A deletes those too.

## 4. labels.csv

Save as UTF-8 ("CSV UTF-8" in Excel), outside the repository. Exactly these columns:

```csv
file,label_or_empty,label_source,phone_model,light,district,consent_ok
p001.jpg,,,Redmi Note 12,morning; cloudy,Palakkad,yes
p002.jpg,blast,Krishi Bhavan officer 2027-01-05,Galaxy A14,noon; full sun,Thrissur,yes
p003.jpg,,,Galaxy A14,evening; shade,Ernakulam,not_farm
```

- `label_or_empty`: empty if the disease is not known. Otherwise one of the 10 ids in `disease_classifier_v1/class_names.json`. Another known disease (for example `sheath_blight`) is listed separately and left out of the accuracy, because the model cannot name it.
- `label_source`: who diagnosed it, by role, not name. A label without a source is left out.
- `light`: time of day, then the light.
- `consent_ok`: `yes`, or `not_farm` if it is not on a farm. Anything else: the photo is not sent.

### Running it

```powershell
python engine/scripts/c7_run.py --api http://localhost:8001 --field-id <test field from A> `
  --photos D:\c7\photos --labels D:\c7\labels.csv --out D:\c7\results --server-threshold 0.85
```

- Ask A for a **test field** and the server's threshold. The field's sowing date decides which questions are allowed, so crops at different stages need a field each, and a run each.
- The script stops with a clear message if the API is down, is a mock, or the field has somebody else's open case.

### The app shrinks photos; this test does not

The app makes photos at most 1280 pixels long and saves them again as JPEG before sending (`client/src/utils/image.ts`). This test sends the full photo, as agreed. So:

- **The gate and CNN results may differ from what a farmer gets in the app.** If the gate refuses many photos, send a few through the app as well before changing a threshold.
- **If many real photos are over 5 MB, tell D and A.** The app shrinks its own photos, but any other way of sending would be refused.

## 5. What would make us change something

Written before the test, so the result does not choose the limit. Examples are for 40 photos. These numbers are **project proposals, not from a source**. Below 30 photos, change nothing.

| Signal | Limit | Then | Who decides |
|---|---|---|---|
| Gate refuses **good** photos (section 3, step 3) | more than 30% (more than 12 of 40) | re-tune `gate_config.yaml` | A, with C |
| Low confidence on healthy-looking leaves | more than 2 of 10 | look at the photos first, then `ood_max_prob` | C, with A |
| At least one question | more than half of the passed photos (more than 20 of 40) | check phone, light and size before the confirm threshold | C, then the team |
| Questions in almost every case | more than 80% (more than 32 of 40) | stop: probably a fault, not a threshold | A and C |
| Escalated, `--answers ask` only | more than 20% (more than 8 of 40); hold-out at 0.97 was 645 of 15100 clean and 1472 of 19180 damaged | check the reasons; consider 0.95 instead of 0.97 | whole team (more expert work) |
| Confirmed as the **wrong** disease, known labels only | 2 or more photos | do not lower the threshold; show the cases to an expert | C, B and an expert |
| Photos over 5 MB | more than 5 of 40 | tell D and A | D and A |

- **0.97 or 0.95 is still a pending team decision.** v1.1 uses 0.97 as provisional and the live app uses 0.85. This test can show the cost in questions and escalations. Without known labels it **cannot** show which one is more often right.
- Change one setting at a time, and test it on new photos, not on the ones that led to the change.

## 6. Tested so far

- `engine/tests/test_c7_run.py`: 30 tests with a fake local server and generated pictures.
- **The test on 5 dataset images was not done:** there are no dataset images on this PC. 5 generated pictures were used instead, against the fake server. That shows the script works; it says nothing about the model or the gate.
- **Not tested: the real API.** First step next week: A runs the script on 5 dataset photos.

## 7. Who is needed

- **A:** running API, test field(s), the server's threshold, the OOD score in the API reply, the 5-photo trial.
- **B (Sulfa):** a contact at a Krishi Bhavan for fields with a known disease; help answering the questions.
- **An expert:** the diagnosis for any photo that should count for accuracy.
- **D:** only if many photos are over 5 MB, or the app and this test disagree.

# Evidence slide: spot shape, blast vs brown spot

**Question the farmer sees (`q_lesion_shape`):** "What shape are the spots on the leaf? If there are no spots, choose Not sure."

## Options and the levels we store

| Option (what the farmer reads) | Blast level | Brown spot level |
|---|---|---|
| `spindle`: Long spots, pointed at both ends | **always** | rarely |
| `oval`: Small round or oval spots | sometimes | **always** |
| `streak`: Thin, narrow lines along the leaf | rarely | rarely |
| `blotch`: Rust-coloured patches with uneven edges | rarely | rarely |
| `not_sure` | no information, the belief does not move | no information |

Level words become numbers in `engine/knowledge.py` (always 0.9, often 0.6, sometimes 0.3, rarely 0.05), shared out over the four real options. Result for the two diseases:

| Option | P(option, blast) | P(option, brown spot) | Ratio |
|---|---|---|---|
| spindle | 0.554 | 0.038 | **14.6 : 1 for blast** |
| oval | 0.185 | 0.686 | **3.7 : 1 for brown spot** |

(Each row is multiplied by 0.8 because `not_sure` takes 0.2. The ratios do not change.) A farmer who answers "spindle" moves the belief strongly to blast; "oval" moves it to brown spot, less strongly.

## Evidence words (open the PDF and check)

| Level row | Words in the source | Where |
|---|---|---|
| blast / spindle = always | "Symptoms on leaves appear as spindle shaped water soaked greyish green spots, which gradually enlarge in size and develop to spots with grey centre and brown margin." | `sources/pop2016.pdf`, **printed p.32** (PDF page 40), right column, under "Blast (Pyricularia grisea)" |
| blast / spindle = always | "Leaf blast is seen as elliptical spots resembling a spindle shape, which tapers toward each end." | `sources/Fungus Chapter 2--Foliar Diseases.pdf`, **p.48** (PDF page 48), section 12.3 "Symptoms" |
| brown spot / oval = always | "On the leaves small definite spots of oval or oblong shape and dark brown colour are formed." | `sources/pop2016.pdf`, **printed p.33** (PDF page 41), left column, under "Brown spot (Helminthosporium oryzae)" |
| brown spot / oval = always | "BSp on rice leaves typically shows oval necrotic lesions surrounded by chlorotic halos." Figure 2 caption: "Typical oval necrotic lesions of brown spot." | `sources/Fungus Chapter 2--Foliar Diseases.pdf`, **p.3** (PDF page 3), section 1.2 "Symptoms" |

Page numbers: the KAU-POP printed page is the PDF page minus 8. The IRRI file's printed page equals its PDF page.

## What is NOT backed by a source (say this to the reviewer)

- **blast / oval = sometimes** is a JUDGMENT. The only text behind it is IRRI p.50, "On plants of resistant varieties, lesions are usually minute brown specks of pin-head size", which we read as round. No source calls a blast spot "oval". A farmer may still call an elliptical spindle spot oval (flagged in `engine/NOTES.md`, Day 6, flag 4).
- **streak and blotch = rarely, for both diseases** are NOT DESCRIBED: neither source mentions them for blast or brown spot. We treat "not described" as "rarely". KAU-POP p.33 lists narrow linear spots under a different disease, narrow brown spot.
- **brown spot / spindle = rarely** is also NOT DESCRIBED.
- **`reviewed_by` is empty on all 10 rows.** No expert has reviewed these levels.
- Shape alone does not decide the case: KAU-POP p.33 says brown spot can also have a "light brown or grey center", which is why a second question (spot centre) exists. Both diseases can show a grey centre (`q_spot_centre` is marked EXPERT REVIEW REQUIRED).

## Where the data lives

`knowledge/likelihoods.csv`, rows `blast,q_lesion_shape,*` and `brown_spot,q_lesion_shape,*` (columns `level`, `pop_ref`, `evidence_note`). Question text: `docs/contracts/message_keys_b.yaml`, keys `q.lesion_shape` and `opt.lesion_shape.*`.

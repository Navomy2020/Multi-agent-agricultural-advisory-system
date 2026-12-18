# GAPS.md — Gaps, conflicts and review flags (DRAFT, Member B)

Created 2026-12-04, updated after the original PDFs were supplied. Open items; nothing here has been resolved.
Labels: SOURCE MISSING, PAGE UNREADABLE, NOT FOUND, NOT VERIFIED, EXPERT REVIEW REQUIRED, SCHEMA CONFIRMATION REQUIRED.

## A. Missing or unreadable sources
| # | Gap | Label | Effect |
|---|---|---|---|
| A1 | KAU POP 2024 edition not obtained; only the 2016 edition (15th ed.) is available. | SOURCE MISSING | All doses and products are from 2016 and may be outdated. Every treatment row needs this caveat until the 2024 book is checked. |
| A2 | Malayalam POP (2017): the text layer is garbled (legacy fonts). Pages render visually. | PAGE UNREADABLE (as text) | No Malayalam text can be extracted automatically; terms would have to be read from page images. |
| A3 | RESOLVED: the original English PDF was supplied. Printed page = PDF page minus 8, so page citations are exact for this edition. | RESOLVED | Cite printed pages. A human should still spot-check a few against the physical book. |
| A4 | IIRR Rice Clinic / riceportal.in / ricexpert.in not opened (redirect loop in my tool); no PDFs saved. | SOURCE MISSING | No IIRR facts. |
| A5 | IRRI rice-diseases chapters are Google Drive PDFs, not downloaded into `sources/`. IRRI Knowledge Bank not opened. | SOURCE MISSING | No IRRI facts can be cited yet. |
| A6 | NRRI Technology Brief No. 6 only read through a web fetch; the second NRRI record not opened. | NOT VERIFIED | No CRRI facts can be cited yet. |
| A7 | APS Compendium (paid book) not available. | SOURCE MISSING | Symptom differentials only; check college library. |
| A8 | The 2024 POP edition is reported (by Member B, 2026-12-12) to have removed chemicals without a label claim. Not checked here: the 2024 book is not available (A1), and all rows use `pop2016.pdf` only. | SOURCE MISSING / NOT VERIFIED | Every product in `treatments.csv` must be re-checked against the 2024 edition before use. |

## B. POP (2016) coverage gaps found while reading the rice chapter
| # | Gap | Label |
|---|---|---|
| B1 | No symptom or management text for bacterial_panicle_blight in the rice chapter. | NOT FOUND |
| B2 | No symptom or management text for downy_mildew. | NOT FOUND |
| B3 | Tungro: no symptom or management text (only variety reaction, ETL, and leaf hopper vector advice). | NOT FOUND |
| B4 | Hispa: symptoms present, but no management or dose; not listed in Table 10. | NOT FOUND |
| B5 | Bacterial leaf streak: only a one-line symptom description. | NOT VERIFIED (thin) |
| B6 | Favourable weather/conditions for blast and brown spot are not stated in the disease text. | NOT FOUND |
| B7 | No pre-harvest interval (PHI) for any fungicide or antibiotic in Table 11. The only waiting periods found are for the insecticides quinalphos (7 days) and malathion (3 days) in the notes after Table 10. | NOT FOUND. Leave `phi_days` empty; the generator must not drop or invent these. |
| B8 | No repeat-spray interval (`repeat_days`) for any disease in Table 11. | NOT FOUND |
| B9 | No crop-stage limits (`stage_min_das` / `stage_max_das`) for fungicide use, except ETL stage groups in Table 8 and "at panicle emergence" / "before heading" wording for some diseases. | NOT FOUND |
| B10 | Water volume: POP gives 500 L (high volume) / 200 L (low volume) for fungicide spraying under the sheath blight notes, and 200/300/500 L per ha at 10/25/45 DAT for insecticide high-volume spraying. Not per product. | EXPERT REVIEW REQUIRED |
| B11 | Growth-stage table (seedling, tillering, panicle initiation, flowering, maturity by variety duration) is NOT a single table in POP. What exists: variety durations (Table 3), seedling age, fertilizer stages (Table 6), "panicle initiation about thirty days before flowering". | NOT FOUND (as a table) |
| B12 | No disease-by-season or disease-by-stage association table. Only ETL stage groups (Table 8) and variety susceptibility remarks (Table 3). | NOT FOUND |
| B13 | Table 11 (p.35) checked against the page image. Row 9 (Trifloxystrobin 25% + Tebuconazole 50%, 200 g/ha) really lists both brown spot and glume discolouration, and blast and sheath blight. The antibiotic doses are printed as "150 g-1 300 l-1 ha-1" (Streptocycline) and "1000 ml-1 500 l-1 ha-1" (Validamycin): the unit layout is ambiguous. | EXPERT REVIEW REQUIRED for the antibiotic dose units. Do not enter those two doses until clarified. |

## C. Product registration or restriction flags (Member B to check personally)
All products named in POP Table 10 and Table 11 are unchecked against CIB&RC and the Kerala Agriculture Department. Specific flags for Member B review: none decided by us. Examples that need checking before any treatment row is used: streptocycline (antibiotic), aureofungin, iprobenphos, carbendazim, mancozeb, quinalphos, thiophanate. This is a list of items to check, not a statement that any is restricted. NOT VERIFIED.

## D. Conflicts between sources
None recorded yet (only one source has been read).

## E. Questions for agricultural expert review
1. Does the 2024 POP change any blast, brown spot or BLB recommendation compared with 2016?
2. Where POP gives no PHI or repeat interval, what should the plan generator do (omit the field, warn, or ask for the label)?
3. Which stage cut-offs (seedling, vegetative, reproductive, ripening) should be used for varieties of different duration?
4. The likelihood levels (always / often / sometimes / rarely) for all draft questions.

## F. Schema and contract items
| # | Item | Label |
|---|---|---|
| F1 | Navya's schema.sql not available. | SCHEMA CONFIRMATION REQUIRED |
| F2 | The Day 0 contract files (sheets_format.md and others) were not in the supplied repository. | NOT FOUND |
| F3 | `KAU-POP-ML` as an extra source_id is a proposal. | NEEDS TEAM CONFIRMATION |
| F4 | ENGINE.md section 9 says B's seed script normalises likelihoods; the Day 0 brief said Navomy's script does. | NEEDS TEAM CONFIRMATION |

## G. Added during the Day-0 sample CSVs (2026-12-04)
| # | Gap | Label |
|---|---|---|
| G1 | brown_spot prevention: the POP p.36 preventive P. fluorescens programme names brown spot, so a seed-treatment row (`pv_brown_spot_01`) was added in B2. No other brown_spot preventive or cultural measure was found. | RESOLVED IN PART |
| G2 | Seed-treatment rates (Carbendazim, P. fluorescens, per kg of seed) are in POP but there is no column for them. Not entered. The proposed `application` column does allow the soil rate (P. fluorescens 2.5 kg/ha) to be stored. | SCHEMA CONFIRMATION REQUIRED |
| G3 | Rate ranges (Hexaconazole 800-1000 ml/ha, POP p.35) are stored using the proposed `rate_per_ha_max` column. If the team rejects the column, the row must be removed. | SCHEMA CONFIRMATION REQUIRED |
| G4 | POP does not say whether P. fluorescens is "organic". `organic` left empty in `tr_blast_03`. | EXPERT REVIEW REQUIRED |
| G5 | Propineb 50 WP appears twice in POP Table 11 (rows A4 and A6, p.35). Only one sample row entered. | EXPERT REVIEW REQUIRED |
| G6 | Likelihood levels in `likelihoods.csv` (16 rows) are Member B's reading of POP wording. Question `q_spot_centre` is a weak discriminator, since both diseases can show a grey centre. | EXPERT REVIEW REQUIRED |
| G7 | No PHI, repeat interval or crop-stage limit in POP for any sample fungicide, so those cells are empty. Registration status of all five sample products NOT VERIFIED. | NOT FOUND / NOT VERIFIED |
| G8 | Option `spindle` replaces Navomy's placeholder `diamond`. | NEEDS TEAM CONFIRMATION |

## G (continued). Added during B2 data entry (2026-12-08)
| # | Gap | Label |
|---|---|---|
| G9 | blast, brown_spot: POP doses conflict. Tebuconazole 250 EC is 750 ml/ha on p.35 and 300 ml/ha on p.364; Trifloxystrobin 25% + Tebuconazole 50% is 200 g/ha on p.35 and 250 g/ha on p.364. Doses not entered. | EXPERT REVIEW REQUIRED |
| G10 | brown_spot: Hexaconazole 5 EC (800-1000 ml on p.35, 500-1000 ml on p.363) and Mancozeb 75 WP (2 kg on p.35, 1500-2000 on p.362) differ. Table 11 (p.35) used, as it is rice-specific. | EXPERT REVIEW REQUIRED |
| G11 | blast: Carbendazim 50 WP spray lists blast on p.363, but Table 11 (p.35) does not. Not entered. | EXPERT REVIEW REQUIRED |
| G12 | bacterial_leaf_blight: Streptocycline has an unclear unit on p.35, 100-150 ppm on p.364 and 250 ppm on p.393. Not entered; adds to B13. | EXPERT REVIEW REQUIRED |
| G13 | bacterial_leaf_blight: copper hydroxide (2 g/l, ad hoc) and Streptocycline 250 ppm come only from the SRI annexure on p.393 (headed "Rice and Pulses"; BLB is item 2, after SRI). Table 11 does not list copper hydroxide for BLB, and prints a different Streptocycline dose (G12). Neither entered. | EXPERT REVIEW REQUIRED |
| G14 | bacterial_leaf_blight: P. fluorescens spray is 10 g/l on p.36 but 2% mixed with 2% cowdung extract in the p.393 annexure ("in organic management"). P.36 used; `organic` left empty for cowdung extract and P. fluorescens. | EXPERT REVIEW REQUIRED |
| G15 | bacterial_leaf_blight: bleaching powder 5 kg/ha in irrigation water (p.34). `application` has no irrigation-water value, so the dose is not stored. | SCHEMA CONFIRMATION REQUIRED |
| G16 | All: p.334 says not to use chemicals along with biocontrol agents. No column for this; the plan generator must not combine them. | SCHEMA CONFIRMATION REQUIRED |
| G17 | All: the Appendix 10 column header (p.358) assumes 500 l water per ha. Not per product, so `water_l_per_ha` left empty. Adds to B10. | EXPERT REVIEW REQUIRED |

## G (continued). Added during B2 data entry, Day 3 (2026-12-12)
| # | Gap | Label |
|---|---|---|
| G18 | bacterial_leaf_streak: the only POP treatment is Streptocycline (Table 11, p.35, shared with bacterial blight); dose not entered (B13, G12). The BLB measures (cowdung extract and bleaching powder p.34, P. fluorescens p.36) name bacterial blight only and were not copied. No preventive measure in POP; only a variety reaction (Jayathi, Table 3 p.8). | NOT FOUND / EXPERT REVIEW REQUIRED |
| G19 | bacterial_panicle_blight: not in KAU-POP 2016 (whole book searched; extends B1), so `pop_ref` is empty. Only `pathogen` (Burkholderia glumae; the chapter also names B. gladioli) and `plant_part` (panicle) are taken from Mew et al. 2018, Rice diseases: Biology and selected management practices, IRRI, Part II Section 2 Chapter 4 (Grain diseases), section 1 Grain rot, p.1-2, as decided by Member B on 2026-12-12. IRRI calls the disease grain rot; "bacterial panicle blight" is the US name (p.1). No treatments, doses or preventive measures: no KAU-POP source. | NOT FOUND (POP) / EXPERT REVIEW REQUIRED |
| G20 | downy_mildew: not in the KAU-POP 2016 rice chapter (extends B2; the book mentions downy mildew only for other crops), so `pop_ref` is empty. Only `pathogen` (Sclerophthora macrospora) and `plant_part` (leaf) are taken from Mew et al. 2018, IRRI, Fungal diseases Chapter 2 (Foliar diseases), section 2 Downy mildew, p.16, as decided by Member B on 2026-12-12. The PDF prints "macrospore" in the main text (p.16-17) and "macrospora" in the references (p.18-19); "macrospora" used, spelling to be confirmed by an expert. Symptoms start on the leaves and also affect panicles at flowering (p.16); `leaf` chosen. The disease develops at 15-25 °C and occurs only in temperate rice environments (p.16) and is not expected regularly (p.18); "may be rare in Kerala" is Member B's inference, Kerala is not named. No treatments, doses or preventive measures: no KAU-POP source. | NOT FOUND (POP) / EXPERT REVIEW REQUIRED |
| G21 | dead_heart: no `application` value for granules. Granule rows (Cartap 4 G, Chlorantraniliprole 0.4 G, Carbosulfan 6 G, Fipronil 0.3 G) use `soil` as a PROPOSAL, accepted by Member B on 2026-12-12. Alternative: add `granule` to the enum. | NEEDS TEAM CONFIRMATION (Navya, Navomy) |
| G22 | dead_heart: Carbosulfan 6 G is 17 kg/ha (Table 10 row 2, p.31), 8 kg/ha (row 21, p.32) and 16.67 kg (p.358). Dose not entered. Carbosulfan 25 EC 800-1000 ml is only in the appendix (p.358), not in Table 10, and was not entered. | EXPERT REVIEW REQUIRED |
| G23 | dead_heart: Table 10 was first read from the PDF text layer (no renderer available); rows 20-21 (p.32) lined up differently in two extraction modes. Checked by Member B against the printed pages on 2026-12-12: row 20 Fipronil 0.3G 10 kg/ha is for rice gall midge only, row 21 Carbosulfan 6G 8 kg/ha is for stem borer, gall midge and leaf folder. So Fipronil, named for stem borer on p.26, has no stem borer dose in Table 10 and none is entered; the Carbosulfan conflict stays (G22). | CHECKED (Member B, printed page) |
| G24 | dead_heart: Bacillus thuringiensis 200 g/ha and chitin-based Pseudomonas 2.5 kg/ha (p.26) have no application method in POP; Trichogramma japonicum and T. chilonis 1 lakh/ha, released weekly 6-8 times (p.26, p.38), have no unit or application value. None entered. | NOT FOUND / SCHEMA CONFIRMATION REQUIRED |
| G25 | dead_heart: timing is given as 15-20 DAT and boot leaf stage (p.26), not days after sowing, so `stage_min` and `stage_max` are empty. Table 10 doses are for booting and later, and "can be reduced" for early stages, with no amount given (p.32). | NOT FOUND |
| G26 | dead_heart: pheromone trap numbers (3/ha monitoring, 20/ha mating confusion, Table 9 p.28; 8/acre mass trapping, p.38) have no column, so they are not stored, and the farmer text gives no number. | SCHEMA CONFIRMATION REQUIRED |
| G27 | dead_heart: `spray` for non-granular products and per-litre biological rates is inferred from Table 10 note 4 (spray fluid, p.32) and the appendix header (p.358). POP does not write "spray" on each row. | EXPERT REVIEW REQUIRED |
| G28 | dead_heart: Azadirachtin 1% at 15, 30, 45 and 60 DAT is in the general rice IPM package (p.38), not the stem borer section, so `repeat_days` was not entered. | EXPERT REVIEW REQUIRED |

## G (continued). Added during B2 and B3 data entry, Day 4 (2026-12-12)
| # | Gap | Label |
|---|---|---|
| G29 | tungro: RESOLVED 2026-12-12. The IRRI virus chapter (IRRI-VIR1) is now in `sources/` as `irri_virus_leafhopper_borne.pdf`; symptoms are on p.58-59. Questions for pairs 1 (tungro / blast) and 5 (normal / tungro): q_leaf_colour, q_plant_height, and q_lesion_shape (pair 1 only). KAU-POP still has no tungro symptoms (B3). `plant_part` = `hill` is an inference from "1 affected hill/ m2" (KAU-POP p.27); the IRRI chapter describes symptoms on the whole plant. | RESOLVED (plant_part: EXPERT REVIEW REQUIRED) |
| G30 | tungro: POP has no tungro management. Quinalphos and imidacloprid are named only for leaf hoppers (Nephotettix spp.) "if needed" (p.30). Using them for tungro is vector control and an inference: the POP rice chapter does not say that leaf hoppers spread tungro; it only gives a separate green leaf hopper threshold for "RTV endemic areas" (p.27). That the green leafhopper transmits tungro is stated in IRRI-VIR1 p.51 (never used for doses). | EXPERT REVIEW REQUIRED |
| G31 | tungro: imidacloprid has no leaf hopper dose in POP. Table 10 row 10 (p.31) gives 150 ml of 200 SL per ha for brown plant hopper only. Dose not entered. | NOT FOUND |
| G32 | hispa: no management or dose in POP (confirms B4), so there are no treatment rows. Indoxacarb is listed for "blue beetle" (Table 10 row 11, p.31); POP does not say that this is hispa, so it was not used. The only preventive row is the threshold check (p.27). | NOT FOUND |
| G33 | tungro: Table 8 stage B (p.27) prints the green leaf hopper threshold as 10 insects/hill, but 21 insects/hill in RTV endemic areas. A higher limit in endemic areas looks like a misprint (checked on the page image). Not used in any row or text. | EXPERT REVIEW REQUIRED |
| G34 | B3 questions: `check_samples.py` accepts one citation per cell and only the source_id `IRRI`, whose page numbers restart in each chapter. `IRRI p.16` (q_leaf_underside) is Fungus Chapter 2; `IRRI p.2` (q_grain_head, q_husk_colour) is Part II Section 2 Chapter 4; `IRRI p.58-59` (q_leaf_colour, q_plant_height) is Part II Section 3 Chapter 1. The chapter and any second source are in the notes of `message_keys_b.yaml`. | NEEDS TEAM CONFIRMATION |
| G35 | B3 questions: `not_sure` is entered as an option row with the label `common.not_sure`, as Member C's engine expects (engine/NOTES.md). The contract leaves this open (sheets_format.md 4.3 and 6). | NEEDS TEAM CONFIRMATION |
| G36 | B3 questions: no rows in `likelihoods.csv` yet (B4), so `check_samples.py` reports missing rows until B4 is done. | PENDING (B4) |
| G37 | B3 questions: the sources do not describe healthy plants directly. The `normal` side of q_grain_head, q_husk_colour, q_white_marks, q_leaf_colour and q_plant_height is implied by the disease text. | EXPERT REVIEW REQUIRED |
| G38 | tungro: PROPOSAL for the lead to decide. `pathogen` stays "Rice tungro virus", as printed in KAU-POP p.8 (decided by Member B on 2026-12-12). IRRI-VIR1 p.56 says tungro is caused by two viruses together, rice tungro bacilliform virus (RTBV) and rice tungro spherical virus (RTSV), and that these names were adopted to avoid confusion with the old single name. Proposed change, not applied: name both viruses (RTBV + RTSV) in the cell. | NEEDS TEAM CONFIRMATION (lead) |
| G39 | tungro questions: IRRI-VIR1 p.71 says field diagnosis from symptoms is often inconclusive, because tolerant varieties show milder symptoms that are confused with physiological disorders or insect damage. Symptoms are also weaker on plants infected late (p.59). Downy mildew also causes dwarfing and yellowing (IRRI-FUNG2 p.18), so q_leaf_colour and q_plant_height must not be used to separate tungro from downy_mildew. | EXPERT REVIEW REQUIRED |

## G (continued). Added during B4 likelihoods (2026-12-16)
| # | Gap | Label |
|---|---|---|
| G40 | bacterial_leaf_blight, bacterial_leaf_streak: RESOLVED 2026-12-16. The IRRI chapter on foliar bacterial diseases (IRRI-BACT2) is now in `sources/` as `Part II Section-2 Chapter 2 (1).pdf`; page 1 reads "Chapter 2. Foliar bacterial diseases". (The file `irri_bacterial_foliar_ch2.pdf` supplied earlier that day was a copy of the virus chapter and was never used.) All 60 rows for these two classes were re-read with it. Five levels changed, all from its text: leaf blight q_spot_centre `pale_all` rarely to sometimes (p.3), q_white_marks `white_patches` rarely to sometimes (p.3-4), q_white_marks `none` often to sometimes (JUDGMENT, p.3-4), q_plant_height `shorter` rarely to sometimes (p.5); leaf streak q_leaf_colour `brown` rarely to sometimes (p.87). | RESOLVED (levels: EXPERT REVIEW REQUIRED) |
| G41 | B4 likelihoods, for Member C and the lead: `rarely` on every option of a question is not neutral. Levels are normalised per (`disease_id`, `question_id`), so a class with all options `rarely` gets equal shares. With the engine rule (`not_sure` fixed at 1/n), q_grain_head `upright` gives 0.25 for tungro, dead_heart and downy_mildew, but 0.04 for normal and blast (0.47 for bacterial_panicle_blight), so the answer favours those three classes without evidence. In q_spot_centre, `dark_uniform` gives normal 0.25 and blast 0.19; in q_lesion_shape, `oval` gives normal 0.20 and blast 0.19, so a spot symptom favours a healthy plant over blast. 13 (class, question) pairs are affected. In `app/knowledge/seed.py`, where `not_sure` is normalised with the other options, q_grain_head `not_sure` is 0.67 for those three classes and 0.24 for the others, so it is not neutral in the database either. No level was changed for this. Decision needed on how to handle a question that the sources do not answer for a class. | NEEDS TEAM CONFIRMATION (Member C, lead) |

## G (continued). Added on Day 6, after Member C's B4 review (2026-12-16)
| # | Gap | Label |
|---|---|---|
| G42 | bacterial_panicle_blight / normal and normal / tungro: no new question. The sources do not describe a healthy plant (G37), so no visible difference is described for both sides. The same holds for every other pair with `normal`. The existing questions (q_grain_head, q_husk_colour, q_leaf_colour, q_plant_height) stay, with RULE rows for `normal`. | NOT FOUND / EXPERT REVIEW REQUIRED |
| G43 | Pairs where each disease already has its own answer to an existing question, and no further sign described for both was found: bacterial_leaf_blight / blast, bacterial_leaf_blight / brown_spot, bacterial_leaf_streak / blast, bacterial_leaf_streak / brown_spot, blast / brown_spot. No question added. | NOT FOUND / EXPERT REVIEW REQUIRED |
| G44 | `check_samples.py`, PROPOSAL for the lead (not applied): the checker should expect every disease for every question, per sheets_format 4.4 ("every disease in the scope x every option of every question"). Today it expects rows only for the diseases in `separates`, so the complete 10-class table gives 369 "outside the questions' 'separates' scope" errors (221 before Day 6). These are known and are not data errors. Filling `separates` with all 10 classes would hide them, but the column would lose its meaning. | NEEDS TEAM CONFIRMATION (lead) |
| G45 | q_head_look and q_grain_look apply only after heading. The engine should not ask them before heading. There is no column for this, so it is stated only here and in the notes of `message_keys_b.yaml`. Until the engine handles it, the question text tells the farmer to choose Not sure if there are no heads or grains yet. q_husk_colour also needs the grains to be visible (crop stage), because it asks about the grain husks (IRRI Part II Section 2 Chapter 4 p.2); since Day 7 its question text also has the Not sure hint, in the same words as q_grain_look. | NEEDS TEAM CONFIRMATION (Member C, lead) |
| G46 | q_shoot_pull: the bacterial_leaf_blight side ("kresek plants are not" easily pulled out, IRRI-BACT2 p.5) is about the kresek phase on young plants only. The source does not say how firmly the shoots sit in the leaf blight phase. | EXPERT REVIEW REQUIRED |
| G47 | q_head_look, readings to confirm. blast `white_empty`: KAU-POP p.32 says the whole panicle is chaffy if infected before grain filling, but gives no colour; level `sometimes`, because it depends on the time of infection. bacterial_panicle_blight `neck_dark`: IRRI Part II Section 2 Chapter 4 p.2 says the rachis remains green, read as no dark neck. downy_mildew and tungro both have `partly_out`, so this question does not separate them; q_shoot_number does. | EXPERT REVIEW REQUIRED |
| G48 | G41 after Day 6: 12 (class, question) pairs are still `rarely` on every option. bacterial_leaf_blight q_spot_centre left the list because the IRRI chapter describes yellow spots (p.3), not to fix G41. No new question adds such a pair. A "no spots" option would help in q_spot_centre (normal, dead_heart, tungro, possibly hispa) and q_lesion_shape (normal, dead_heart); not written, the lead decides. | NEEDS TEAM CONFIRMATION (Member C, lead) |

## G (continued). Added on Day 7, final question sheet (2026-12-17)
| # | Gap | Label |
|---|---|---|
| G49 | q_leaf_underside separates nothing: on no option are any two of the 10 classes 2 or more level steps apart (45 pairs checked). Downy mildew shows the fluff only at times (IRRI Fungus Chapter 2 p.16), so `fluff` is `sometimes` for it and `rarely` for every other class. Question kept, no level changed. Keep or drop it: the team decides. | NEEDS TEAM CONFIRMATION (Member C, lead) |
| G50 | Overlapping questions. q_spot_centre `pale_all` and q_white_marks `white_patches` both ask about whitish patches; q_leaf_colour and q_yellow_start both ask about yellow leaves. If both of a pair are asked, one sign may be counted twice. Also, q_yellow_start `elsewhere` mixes two answers (yellow in another place, and not yellow); a new option would be needed to split it. | NEEDS TEAM CONFIRMATION (Member C) |
| G51 | Image plan: `sheets_format.md` has only `image_hint_url` (a URL or empty), so the plan is in `data/sources/image_plan.csv` and the field photos in `data/sources/SHOT_LIST.md`. 32 of the 38 options are planned as own photos; 6 are TBD because they show downy mildew (G20) or bacterial panicle blight (G19). Photo hosting is still open, so `image_hint_url` stays empty. | PENDING / NEEDS TEAM CONFIRMATION (Member D) |
| G52 | Paddy Doctor photos (the training dataset): licence NOT VERIFIED. No README or LICENSE file in the repo covers the photos; `training/GUIDE.md` only names the Kaggle competition. The team and the guide must read the Rules tab of https://www.kaggle.com/competitions/paddy-disease-classification and confirm whether photos may be shown in an app and what credit is required. Until then no Paddy Doctor photo is planned for the app. | NOT VERIFIED / NEEDS TEAM CONFIRMATION (team, guide) |
| G53 | The database has no option-order column: `question_options` in `docs/contracts/schema.sql` stores no position, and `app/knowledge/seed.py` does not save the CSV row order. The order set on Day 7 (for example fewer, same, more) can therefore be lost when options are read from the database. Proposal for Member A, not applied: add an order column and fill it from the CSV row order. | SCHEMA CONFIRMATION REQUIRED (Member A) |

## G (continued). Added on Day 8, broad questions and seed script (2026-12-18)
| # | Gap | Label |
|---|---|---|
| G54 | Broad question "affected plants in patches or spread across the field" DROPPED: the sources describe the field pattern for only 2 of the 10 classes. tungro: infected plants appear as spots and form patches that fuse and eventually cover entire fields (IRRI Part II Section 3 Chapter 1 p.75). bacterial_leaf_blight: plants with BB are observed either in aggregation or randomly (IRRI Part II Section 2 Chapter 2 p.30). The KAU-POP patch mentions (p.29, p.30, p.33) are for brown plant hopper, mealy bug, root and cyst nematodes and foot rot, none of which is one of our classes. | NOT FOUND (question dropped) |
| G55 | not_sure was not neutral after normalisation; fixed by excluding it, engine skips update (tell C). Detail: `knowledge/seed.py` normalises each (disease, question) over the real options only (DECISIONS #7 rounding: 5 dp, remainder on the largest option, sum within 1e-4). The not_sure rows are still stored, with their level (same for all classes) and p = 0.5 for every class. The schema has no column to flag them, so the mark is `option_id = 'not_sure'` (label `common.not_sure`); the engine must skip the update for it. Because p is the same for every class, an engine that did apply it would still not change the posterior. A flag column is a proposal for Member A, not applied. | NEEDS TEAM CONFIRMATION (Member C; Member A for a flag column) |
| G56 | `questions.csv` has a new last column `stages` (crop_stage names joined by `;`, G45), seeded into `symptom_questions.stages`. `docs/contracts/check_samples.py` still expects the old header, so it reports a header mismatch, and `sheets_format.md` 4.2 does not list the column yet. Both wait until Member A's contract PR is merged. Run on a copy without the column, the checker reports only the known G44 scope errors. | PENDING (after Member A's contract PR) |
| G57 | Absence rule (Day 8, Member B): for an absence option (none, no_fluff, no_insects, neither, and the comparison options one_colour, same_height, same, green, not_easy), a class whose sources do not describe the feature gets `often`; a class described as having it gets `rarely` or `sometimes` as the evidence says. Rows are tagged "RULE: absence option; not described in <refs>". `normal` keeps `always` on symptom-absence options (G37) and gets `often` for q_insects_seen `no_insects`. Level changes: downy_mildew q_leaf_underside `no_fluff` often to sometimes (IRRI Fungus Ch2 p.16); bacterial_leaf_blight q_plant_height `same_height` and q_shoot_number `same` often to sometimes (IRRI Bact Ch2 p.5). 53 other rows only re-tagged. | EXPERT REVIEW REQUIRED |
| G58 | Broad question q_insects_seen: no source describes what the hispa beetle looks like, and none says stem borer larvae are seen in the stem (KAU-POP p.26 gives only feeding injuries at the base). Seeing green leafhoppers does not prove tungro (IRRI Part II Section 3 Chapter 1 p.51: GLH is the vector). | EXPERT REVIEW REQUIRED |

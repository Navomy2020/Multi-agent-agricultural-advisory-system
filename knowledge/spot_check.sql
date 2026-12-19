-- Spot checks for the seeded knowledge tables (Member B).
-- Every check named "must return 0 rows" lists only problems.
-- Run (from the repository root, PowerShell or bash):
--   docker compose exec -T db psql -U krishimitra -d krishimitra -f - < knowledge/spot_check.sql
-- PowerShell has no "<": use
--   Get-Content knowledge\spot_check.sql | docker compose exec -T db psql -U krishimitra -d krishimitra

\echo '== 1a. diseases: expect 10'
SELECT count(*) AS diseases FROM diseases;

\echo '== 1b. disease x question x REAL option with no likelihood row (must return 0 rows)'
SELECT d.id AS disease_id, o.question_id, o.option_id
FROM diseases d
CROSS JOIN question_options o
LEFT JOIN likelihoods l
  ON l.disease_id = d.id AND l.question_id = o.question_id AND l.option_id = o.option_id
WHERE o.option_id <> 'not_sure' AND l.disease_id IS NULL
ORDER BY 1, 2, 3;

\echo '== 1c. expected vs actual real-option rows (expect equal)'
SELECT (SELECT count(*) FROM diseases)
       * (SELECT count(*) FROM question_options WHERE option_id <> 'not_sure') AS expected,
       (SELECT count(*) FROM likelihoods WHERE option_id <> 'not_sure') AS actual;

\echo '== 2a. (disease, question) whose real options do not sum to 1 within 1e-4 (must return 0 rows)'
SELECT disease_id, question_id, sum(p) AS total
FROM likelihoods
WHERE option_id <> 'not_sure'
GROUP BY disease_id, question_id
HAVING abs(sum(p) - 1) > 0.0001
ORDER BY 1, 2;

\echo '== 2b. not_sure rows: expect p = 0.5 for all, one row per disease x question'
SELECT count(*) AS not_sure_rows, min(p) AS min_p, max(p) AS max_p
FROM likelihoods WHERE option_id = 'not_sure';

\echo '== 3a. questions with no stages (must return 0 rows)'
SELECT id FROM symptom_questions
WHERE stages IS NULL OR cardinality(stages) = 0;

\echo '== 3b. stages per question (read)'
SELECT id, stages FROM symptom_questions ORDER BY id;

\echo '== 3c. panicle/grain questions not exactly reproductive;ripening (must return 0 rows)'
SELECT id, stages FROM symptom_questions
WHERE id IN ('q_grain_head', 'q_husk_colour', 'q_head_look', 'q_grain_look')
  AND stages <> '{reproductive,ripening}'::crop_stage[];

\echo '== 3d. q_shoot_pull not exactly seedling;vegetative (must return 0 rows)'
SELECT id, stages FROM symptom_questions
WHERE id = 'q_shoot_pull'
  AND stages <> '{seedling,vegetative}'::crop_stage[];

\echo '== 4. treatments with no pop_ref (must return 0 rows)'
SELECT id, disease_id, product FROM treatments
WHERE pop_ref IS NULL OR btrim(pop_ref) = '';

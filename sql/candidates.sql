-- Candidate pairs between printed author names and HR staff.
-- Inputs (registered by match.py):
--   b_fam(record_id, cand_id, fam_key, given_join, given_initials, n_initials, full_tokens)
--   hr_fam(staff_id, family_key, family_source)
--   hr_giv(staff_id, given_parts, given_key, given_initials, given_source)
--   b_ids(record_id, orcid, email)   hr_ids(staff_id, orcid, email)
-- Three blocking paths: family-name key, ORCID, e-mail. Strong identifiers create
-- candidates even when the printed name matches nothing, so conflicts become visible.

WITH name_pairs AS (
    SELECT b.record_id, b.cand_id, f.staff_id, f.family_source,
           b.given_join, b.given_initials AS b_init, b.n_initials, b.full_tokens,
           g.given_key, g.given_initials AS h_init, g.given_source,
           string_split(g.given_parts, '|') AS h_parts
    FROM b_fam b
    JOIN hr_fam f ON b.fam_key = f.family_key
    JOIN hr_giv g ON g.staff_id = f.staff_id
),
fuzzy_family AS (   -- typo in the printed family name: given name agrees exactly, family name nearly
    SELECT b.record_id, b.cand_id, f.staff_id, 'fuzzy' AS family_source,
           b.given_join, b.given_initials AS b_init, b.n_initials, b.full_tokens,
           g.given_key, g.given_initials AS h_init, g.given_source,
           string_split(g.given_parts, '|') AS h_parts
    FROM b_fam b
    JOIN hr_giv g ON b.n_initials = 0 AND length(b.given_join) >= 3 AND b.given_join = g.given_key
    JOIN hr_fam f ON f.staff_id = g.staff_id
    WHERE f.family_key <> b.fam_key AND length(b.fam_key) >= 4
      AND jaro_winkler_similarity(b.fam_key, f.family_key) >= 0.9
),
all_pairs AS (
    SELECT * FROM name_pairs
    UNION ALL
    SELECT * FROM fuzzy_family
),
graded AS (
    SELECT *,
        CASE
            WHEN given_join = '' THEN 'none'
            WHEN n_initials = 0 AND given_join = given_key THEN 'exact'
            WHEN n_initials = 0 AND length(given_join) >= 5
                 AND jaro_winkler_similarity(given_join, given_key) >= 0.92 THEN 'fuzzy'
            WHEN n_initials > 0 AND b_init = h_init AND length(h_init) >= 2
                 AND list_has_all(h_parts, full_tokens) THEN 'initials'
            WHEN n_initials > 0 AND b_init = h_init
                 AND list_has_all(h_parts, full_tokens) THEN 'initial_single'
            WHEN n_initials > 0 AND length(b_init) = 1 AND starts_with(h_init, b_init) THEN 'initial_first'
            ELSE 'mismatch'
        END AS given_match
    FROM all_pairs
),
best_name AS (   -- best spelling per record x staff
    SELECT record_id, staff_id,
           arg_max(family_source, rank_score) AS family_source,
           arg_max(given_match, rank_score)   AS given_match,
           arg_max(given_source, rank_score)  AS given_source
    FROM (
        SELECT *,
            (CASE given_match WHEN 'exact' THEN 60 WHEN 'fuzzy' THEN 40 WHEN 'initials' THEN 30
                              WHEN 'initial_single' THEN 15 WHEN 'initial_first' THEN 15
                              WHEN 'none' THEN 5 ELSE 0 END)
          + (CASE family_source WHEN 'official' THEN 3 WHEN 'former' THEN 3 WHEN 'surname_group' THEN 1 WHEN 'fuzzy' THEN 0 ELSE 2 END)
            AS rank_score
        FROM graded
    )
    GROUP BY record_id, staff_id
),
id_pairs AS (
    SELECT b.record_id, h.staff_id FROM b_ids b JOIN hr_ids h ON b.orcid <> '' AND b.orcid = h.orcid
    UNION
    SELECT b.record_id, h.staff_id FROM b_ids b JOIN hr_ids h ON b.email <> '' AND lower(b.email) = lower(h.email)
)
SELECT coalesce(n.record_id, i.record_id) AS record_id,
       coalesce(n.staff_id, i.staff_id)   AS staff_id,
       n.family_source, coalesce(n.given_match, 'no_name_match') AS given_match, n.given_source
FROM best_name n
FULL OUTER JOIN id_pairs i ON n.record_id = i.record_id AND n.staff_id = i.staff_id
-- drop pairs whose given name contradicts the HR record, unless an identifier links them
WHERE coalesce(n.given_match, '') <> 'mismatch' OR i.staff_id IS NOT NULL;

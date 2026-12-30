-- Saved queries of the lake explorer, loaded into bronze.brz_query by `just lake`.
-- Each opens with '-- name: <id>', then '-- <title>'. Edit one here and the next build adds a new version.

-- name: judge-passed-owner-bad
-- Judge passed it, owner labelled it bad (the eval set's hardest cases)
SELECT e.entity_id, e.shot, e.seed, l.value_text AS owner_label, n.value_text AS owner_note
FROM feature_store.entity_media e
JOIN feature_store.feat_media j ON j.entity_id = e.entity_id AND j.feature_group = 'claude_judge' AND j.feature_name = 'passed'
JOIN feature_store.feat_media l ON l.entity_id = e.entity_id AND l.feature_group = 'review' AND l.feature_name = 'label'
LEFT JOIN feature_store.feat_media n ON n.entity_id = e.entity_id AND n.feature_group = 'review' AND n.feature_name = 'note'
WHERE j.value_num = 1 AND l.value_text <> 'good'
ORDER BY e.entity_id;

-- name: bm25-lessons
-- BM25: lessons and notes about a tool reaching its target
SELECT ref_id, ref_kind, _score, text
FROM bm25('tool target gripped', k := 10)
ORDER BY _score DESC;

-- name: ann-head-lookalikes
-- ANN + SQL: contact sheets that look like "an extra head", with judge and owner verdicts
SELECT a.ref_id AS entity_id, round(a._distance, 3) AS distance, a.uri AS sheet,
       max(CASE WHEN m.feature_group = 'claude_judge' AND m.feature_name = 'passed' THEN m.value_num END) AS judge_passed,
       max(CASE WHEN m.feature_group = 'review' AND m.feature_name = 'label' THEN m.value_text END) AS owner_label
FROM ann('an animal with a second head', k := 20) a
LEFT JOIN feature_store.feat_media m ON m.entity_id = a.ref_id
WHERE a.ref_kind = 'contact_sheet'
GROUP BY ALL ORDER BY distance;

-- name: hybrid-wing-drop
-- Hybrid (BM25 + vectors): "wing hanging below the belly" across notes, lessons and sheets
SELECT ref_id, ref_kind, round(_relevance_score, 3) AS score, text, uri
FROM hybrid('wing hanging below the belly', k := 15);

-- name: stale-features
-- Feature rows whose model or rules version is no longer current
SELECT m.feature_group, m.group_version, g.group_version AS current_version, count(*) AS rows
FROM feature_store.feat_media m JOIN feature_store.feat_group g USING (feature_group)
WHERE m.group_version NOT IN (g.group_version, 'human')
GROUP BY ALL ORDER BY rows DESC;

-- name: label-history
-- Owner label history (SCD2): corrections show as a closed row plus a current row
SELECT media_id, category, note, "by", status, valid_from, valid_to, is_current
FROM bronze.brz_label
WHERE media_id IN (SELECT media_id FROM bronze.brz_label GROUP BY 1 HAVING count(*) > 1)
ORDER BY media_id, valid_from;

-- name: bucket-usage
-- Bucket usage by layer and kind (free tier is 10 GB; we stop at 5)
SELECT layer, kind, count(*) AS files, round(sum(object_bytes) / 1e6, 1) AS mb
FROM bronze.brz_media WHERE is_current AND stored
GROUP BY ALL ORDER BY mb DESC;

-- name: prompt-history
-- How each shot's motion prompt was reworded, and how many takes each wording made
SELECT p.prompt_id, p.valid_from, p.is_current, count(e.entity_id) AS takes, p.text
FROM bronze.brz_prompt p
LEFT JOIN feature_store.entity_media e ON e.prompt_id = p.prompt_id AND e.prompt_version = p.prompt_version
WHERE p.kind = 'motion' AND p.prompt_id LIKE 'motion/%'
GROUP BY ALL ORDER BY p.prompt_id, p.valid_from;

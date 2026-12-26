-- ANN + SQL: contact sheets that look like "an extra head", with judge and owner verdicts
SELECT a.ref_id AS entity_id, round(a._distance, 3) AS distance, a.uri AS sheet,
       max(CASE WHEN m.feature_group = 'claude_judge' AND m.feature_name = 'passed' THEN m.value_num END) AS judge_passed,
       max(CASE WHEN m.feature_group = 'review' AND m.feature_name = 'label' THEN m.value_text END) AS owner_label
FROM ann('an animal with a second head', k := 20) a
LEFT JOIN feature_store.feat_media m ON m.entity_id = a.ref_id
WHERE a.ref_kind = 'contact_sheet'
GROUP BY ALL ORDER BY distance;

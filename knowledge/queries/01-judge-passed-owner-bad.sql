-- Judge passed it, owner labelled it bad (the eval set's hardest cases)
SELECT e.entity_id, e.shot, e.seed, l.value_text AS owner_label, n.value_text AS owner_note
FROM feature_store.entity_media e
JOIN feature_store.feat_media j ON j.entity_id = e.entity_id AND j.feature_group = 'claude_judge' AND j.feature_name = 'passed'
JOIN feature_store.feat_media l ON l.entity_id = e.entity_id AND l.feature_group = 'review' AND l.feature_name = 'label'
LEFT JOIN feature_store.feat_media n ON n.entity_id = e.entity_id AND n.feature_group = 'review' AND n.feature_name = 'note'
WHERE j.value_num = 1 AND l.value_text <> 'good'
ORDER BY e.entity_id;

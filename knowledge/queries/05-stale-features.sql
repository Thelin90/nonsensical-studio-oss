-- Feature rows whose model or rules version is no longer current
SELECT m.feature_group, m.group_version, g.group_version AS current_version, count(*) AS rows
FROM feature_store.feat_media m JOIN feature_store.feat_group g USING (feature_group)
WHERE m.group_version NOT IN (g.group_version, 'human')
GROUP BY ALL ORDER BY rows DESC;

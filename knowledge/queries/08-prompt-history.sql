-- How each shot's motion prompt was reworded, and how many takes each wording made
SELECT p.prompt_id, p.valid_from, p.is_current, count(e.entity_id) AS takes, p.text
FROM bronze.brz_prompt p
LEFT JOIN feature_store.entity_media e ON e.prompt_id = p.prompt_id AND e.prompt_version = p.prompt_version
WHERE p.kind = 'motion' AND p.prompt_id LIKE 'motion/mike-headless-chicken/%'
GROUP BY ALL ORDER BY p.prompt_id, p.valid_from;

-- BM25: lessons and notes about a tool reaching its target
SELECT ref_id, ref_kind, _score, text
FROM bm25('tool target gripped', k := 10)
ORDER BY _score DESC;

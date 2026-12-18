-- Hybrid (BM25 + vectors): "wing hanging below the belly" across notes, lessons and sheets
SELECT ref_id, ref_kind, round(_relevance_score, 3) AS score, text, uri
FROM hybrid('wing hanging below the belly', k := 15);

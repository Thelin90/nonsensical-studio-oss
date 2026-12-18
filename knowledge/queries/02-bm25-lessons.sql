-- BM25: lessons and notes about the eyedropper
SELECT ref_id, ref_kind, _score, text
FROM bm25('eyedropper target neck', k := 10)
ORDER BY _score DESC;

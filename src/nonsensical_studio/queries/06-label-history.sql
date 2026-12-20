-- Owner label history (SCD2): corrections show as a closed row plus a current row
SELECT media_id, category, note, "by", status, valid_from, valid_to, is_current
FROM bronze.brz_label
WHERE media_id IN (SELECT media_id FROM bronze.brz_label GROUP BY 1 HAVING count(*) > 1)
ORDER BY media_id, valid_from;

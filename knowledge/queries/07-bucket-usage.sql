-- Bucket usage by layer and kind (free tier is 10 GB; we stop at 5)
SELECT layer, kind, count(*) AS files, round(sum(object_bytes) / 1e6, 1) AS mb
FROM bronze.brz_media WHERE is_current AND stored
GROUP BY ALL ORDER BY mb DESC;

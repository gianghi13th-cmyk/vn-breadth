"""Read-only SQLite queries aligned to the in-session source-minute filter.

Times use ISO-8601 local Asia/Ho_Chi_Minh minute_bucket strings:
YYYY-MM-DDTHH:MM+07:00. No timezone conversions or synthetic observations.
"""
WINDOW = """(
    (substr(minute_bucket,12,5) BETWEEN '08:55' AND '11:30')
    OR (substr(minute_bucket,12,5) BETWEEN '13:00' AND '15:10')
)"""

PER_INDEX_COVERAGE_SQL = f"""
SELECT trading_date,index_code,COUNT(*) AS stored_rows,
       COUNT(DISTINCT CASE WHEN {WINDOW} THEN minute_bucket END) AS snapshots,
       MIN(CASE WHEN {WINDOW} THEN minute_bucket END) AS first_minute,
       MAX(CASE WHEN {WINDOW} THEN minute_bucket END) AS last_minute,
       MAX(received_at) AS last_received
FROM ws_index_snapshots
GROUP BY trading_date,index_code
ORDER BY trading_date DESC,index_code
"""

DAILY_COVERAGE_SQL = f"""
WITH per_index AS (
    SELECT trading_date,index_code,
           COUNT(*) AS stored_rows,
           COUNT(DISTINCT CASE WHEN {WINDOW} THEN minute_bucket END) AS minutes_valid,
           MIN(CASE WHEN {WINDOW} THEN minute_bucket END) AS first_minute,
           MAX(CASE WHEN {WINDOW} THEN minute_bucket END) AS last_minute
    FROM ws_index_snapshots
    GROUP BY trading_date,index_code
)
SELECT trading_date,
       COUNT(*) AS indices,
       SUM(stored_rows) AS stored_rows,
       SUM(CASE
           WHEN minutes_valid >= 140
                AND substr(first_minute,12,5) <= '09:30'
                AND substr(last_minute,12,5) >= '14:45'
           THEN 1 ELSE 0 END) AS covered_indices
FROM per_index
GROUP BY trading_date
ORDER BY trading_date DESC
"""

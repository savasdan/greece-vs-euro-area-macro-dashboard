/* =============================================================================
   Checks to run after EXEC gold.usp_load_gold;
   ============================================================================= */

-- 1. Last load: rows per step
SELECT step, rows_loaded, run_at
FROM gold.load_log
WHERE run_at = (SELECT MAX(run_at) FROM gold.load_log)
ORDER BY step;

-- 2. Latest value per indicator for Greece and euro area (monthly)
WITH last AS (
    SELECT f.*, ROW_NUMBER() OVER (PARTITION BY indicator_key, country_code ORDER BY month_date DESC) AS rn
    FROM gold.fact_macro_monthly f
    WHERE country_code IN ('GR', 'EA', 'DE')
)
SELECT i.category, l.indicator_key, l.country_code, l.month_date, ROUND(l.value, 3) AS value, i.unit
FROM last l JOIN gold.dim_indicator i ON i.indicator_key = l.indicator_key
WHERE l.rn = 1
ORDER BY i.category, l.indicator_key, l.country_code;

-- 3. Duplicates must be 0 in every fact
SELECT 'monthly' AS fact, COUNT(*) AS duplicate_keys FROM (
    SELECT month_date, country_code, indicator_key FROM gold.fact_macro_monthly
    GROUP BY month_date, country_code, indicator_key HAVING COUNT(*) > 1) x
UNION ALL
SELECT 'daily', COUNT(*) FROM (
    SELECT [date], country_code, indicator_key FROM gold.fact_rates_daily
    GROUP BY [date], country_code, indicator_key HAVING COUNT(*) > 1) x
UNION ALL
SELECT 'quarterly', COUNT(*) FROM (
    SELECT quarter_date, country_code, indicator_key FROM gold.fact_macro_quarterly
    GROUP BY quarter_date, country_code, indicator_key HAVING COUNT(*) > 1) x;

-- 4. Facts whose indicator/country/date is missing from the dims (must be empty)
SELECT DISTINCT 'indicator' AS missing, f.indicator_key AS value
FROM gold.fact_macro_monthly f LEFT JOIN gold.dim_indicator i ON i.indicator_key = f.indicator_key
WHERE i.indicator_key IS NULL
UNION ALL
SELECT DISTINCT 'country', f.country_code
FROM gold.fact_macro_monthly f LEFT JOIN gold.dim_country c ON c.country_code = f.country_code
WHERE c.country_code IS NULL;

/* =============================================================================
   gold.usp_load_facts: rebuild all fact tables from lh_silver.dbo.silver_observations

   Rules
   - Monthly fact: monthly series as published; daily market series (ESTR) as
     monthly average; ECB policy rates (DFR, MRO) as the rate in force at month
     end (they are published only on change dates); FX_SPOT daily is left out of
     the monthly fact because FX_SPOT_AVG is the official monthly average.
   - Daily fact: ESTR and FX as published; DFR/MRO forward-filled to every day.
   - Quarterly / annual facts: series as published (GDP, debt, deficit).
   - Derived monthly indicators (see dim_indicator.is_derived = 1):
       BOND_SPREAD_DE      = (10y country - 10y DE) * 100, in bps
       HICP_GAP_EA         = HICP country - HICP EA
       REAL_DFR            = DFR (month end) - HICP EA          (country EA)
       MORTGAGE_SPREAD_DFR = mortgage rate country - DFR          (21 countries, EA)
   ============================================================================= */
CREATE OR ALTER PROCEDURE gold.usp_load_facts
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @now   datetime2(3) = SYSUTCDATETIME();
    DECLARE @today date = CAST(SYSUTCDATETIME() AS date);

    /* ---- staging: Silver observations with the Gold indicator_key ---- */
    DROP TABLE IF EXISTS gold.stg_obs;
    CREATE TABLE gold.stg_obs (
        indicator_code varchar(40), indicator_key varchar(60), country_code varchar(10),
        frequency varchar(1), period_date date, value float
    );
    INSERT INTO gold.stg_obs
    SELECT  indicator_code,
            CASE WHEN sub_item = 'TOTAL' THEN indicator_code ELSE indicator_code + '_' + sub_item END,
            country_code, frequency, CAST(period_date AS date), value
    FROM lh_silver.dbo.silver_observations
    WHERE value IS NOT NULL;

    /* ---- ECB policy rates as validity ranges [valid_from, valid_to) ---- */
    DROP TABLE IF EXISTS gold.stg_policy_rates;
    CREATE TABLE gold.stg_policy_rates (
        indicator_key varchar(60), country_code varchar(10), valid_from date, valid_to date, value float
    );
    INSERT INTO gold.stg_policy_rates
    SELECT  indicator_key, country_code, period_date,
            COALESCE(LEAD(period_date) OVER (PARTITION BY indicator_key ORDER BY period_date),
                     DATEADD(day, 1, @today)),
            value
    FROM gold.stg_obs
    WHERE indicator_code IN ('ECB_DFR', 'ECB_MRO');

    /* =========================== DAILY =========================== */
    TRUNCATE TABLE gold.fact_rates_daily;

    INSERT INTO gold.fact_rates_daily
    SELECT  period_date, YEAR(period_date)*10000 + MONTH(period_date)*100 + DAY(period_date),
            country_code, indicator_key, value
    FROM gold.stg_obs
    WHERE frequency IN ('D', 'B') AND indicator_code NOT IN ('ECB_DFR', 'ECB_MRO');

    INSERT INTO gold.fact_rates_daily
    SELECT  d.[date], d.date_key, r.country_code, r.indicator_key, r.value
    FROM gold.stg_policy_rates r
    JOIN gold.dim_date d ON d.[date] >= r.valid_from AND d.[date] < r.valid_to;

    INSERT INTO gold.load_log SELECT @now, 'fact_rates_daily', COUNT_BIG(*), NULL FROM gold.fact_rates_daily;

    /* =========================== MONTHLY =========================== */
    TRUNCATE TABLE gold.fact_macro_monthly;

    -- monthly series as published
    INSERT INTO gold.fact_macro_monthly
    SELECT  period_date, YEAR(period_date)*10000 + MONTH(period_date)*100 + 1,
            country_code, indicator_key, value
    FROM gold.stg_obs
    WHERE frequency = 'M';

    -- daily market series -> monthly average (current month = average so far)
    INSERT INTO gold.fact_macro_monthly
    SELECT  m.month_date, YEAR(m.month_date)*10000 + MONTH(m.month_date)*100 + 1,
            m.country_code, m.indicator_key, AVG(m.value)
    FROM (
        SELECT DATEFROMPARTS(YEAR(period_date), MONTH(period_date), 1) AS month_date,
               country_code, indicator_key, value
        FROM gold.stg_obs
        WHERE frequency IN ('D', 'B')
          AND indicator_code NOT IN ('ECB_DFR', 'ECB_MRO', 'FX_SPOT')
    ) m
    GROUP BY m.month_date, m.country_code, m.indicator_key;

    -- policy rates: rate in force on the last day of the month (or today for the current month)
    INSERT INTO gold.fact_macro_monthly
    SELECT  DATEFROMPARTS(d.[year], d.[month], 1), d.[year]*10000 + d.[month]*100 + 1,
            r.country_code, r.indicator_key, r.value
    FROM gold.dim_date d
    JOIN gold.stg_policy_rates r
      ON d.[date] >= r.valid_from AND d.[date] < r.valid_to
    WHERE (d.is_month_end = 1 AND d.[date] <= @today) OR d.[date] = @today;

    -- derived: 10y bond spread vs Germany, in bps
    INSERT INTO gold.fact_macro_monthly
    SELECT  c.month_date, c.date_key, c.country_code, 'BOND_SPREAD_DE', (c.value - de.value) * 100
    FROM gold.fact_macro_monthly c
    JOIN gold.fact_macro_monthly de
      ON de.month_date = c.month_date AND de.indicator_key = 'BOND_10Y' AND de.country_code = 'DE'
    WHERE c.indicator_key = 'BOND_10Y' AND c.country_code <> 'DE';

    -- derived: inflation gap vs euro area
    INSERT INTO gold.fact_macro_monthly
    SELECT  c.month_date, c.date_key, c.country_code, 'HICP_GAP_EA', c.value - ea.value
    FROM gold.fact_macro_monthly c
    JOIN gold.fact_macro_monthly ea
      ON ea.month_date = c.month_date AND ea.indicator_key = 'HICP_YOY' AND ea.country_code = 'EA'
    WHERE c.indicator_key = 'HICP_YOY' AND c.country_code <> 'EA';

    -- derived: real deposit facility rate
    INSERT INTO gold.fact_macro_monthly
    SELECT  dfr.month_date, dfr.date_key, 'EA', 'REAL_DFR', dfr.value - h.value
    FROM gold.fact_macro_monthly dfr
    JOIN gold.fact_macro_monthly h
      ON h.month_date = dfr.month_date AND h.indicator_key = 'HICP_YOY' AND h.country_code = 'EA'
    WHERE dfr.indicator_key = 'ECB_DFR';

    -- derived: mortgage rate minus DFR (pass-through)
    INSERT INTO gold.fact_macro_monthly
    SELECT  m.month_date, m.date_key, m.country_code, 'MORTGAGE_SPREAD_DFR', m.value - dfr.value
    FROM gold.fact_macro_monthly m
    JOIN gold.fact_macro_monthly dfr
      ON dfr.month_date = m.month_date AND dfr.indicator_key = 'ECB_DFR'
    WHERE m.indicator_key = 'MIR_MORTGAGE_NB';

    INSERT INTO gold.load_log SELECT @now, 'fact_macro_monthly', COUNT_BIG(*), NULL FROM gold.fact_macro_monthly;

    /* =========================== QUARTERLY / ANNUAL =========================== */
    TRUNCATE TABLE gold.fact_macro_quarterly;
    INSERT INTO gold.fact_macro_quarterly
    SELECT  period_date, YEAR(period_date)*10000 + MONTH(period_date)*100 + 1,
            country_code, indicator_key, value
    FROM gold.stg_obs WHERE frequency = 'Q';
    INSERT INTO gold.load_log SELECT @now, 'fact_macro_quarterly', COUNT_BIG(*), NULL FROM gold.fact_macro_quarterly;

    TRUNCATE TABLE gold.fact_macro_annual;
    INSERT INTO gold.fact_macro_annual
    SELECT  period_date, YEAR(period_date)*10000 + 101,
            country_code, indicator_key, value
    FROM gold.stg_obs WHERE frequency = 'A';
    INSERT INTO gold.load_log SELECT @now, 'fact_macro_annual', COUNT_BIG(*), NULL FROM gold.fact_macro_annual;

    DROP TABLE IF EXISTS gold.stg_obs;
    DROP TABLE IF EXISTS gold.stg_policy_rates;
END;
GO

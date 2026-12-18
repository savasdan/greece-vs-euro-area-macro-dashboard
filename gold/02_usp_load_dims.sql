/* =============================================================================
   gold.usp_load_dims: rebuild dim_date, dim_country, dim_indicator from lh_silver
   ============================================================================= */
CREATE OR ALTER PROCEDURE gold.usp_load_dims
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @now datetime2(3) = SYSUTCDATETIME();

    /* ---- dim_date ---- */
    TRUNCATE TABLE gold.dim_date;
    INSERT INTO gold.dim_date
    SELECT  CAST([date] AS date),
            YEAR([date]) * 10000 + MONTH([date]) * 100 + DAY([date]),
            [year], [quarter], [month], month_name, year_month, year_quarter,
            is_month_end, is_quarter_end, is_year_end
    FROM lh_silver.dbo.dim_date;
    INSERT INTO gold.load_log VALUES (@now, 'dim_date', @@ROWCOUNT, NULL);

    /* ---- dim_country ---- */
    TRUNCATE TABLE gold.dim_country;
    INSERT INTO gold.dim_country
    SELECT  country_code, country_name, is_euro_area, euro_adoption_year,
            CASE WHEN country_code IN ('EA','U2','I8','I9','I10','B0','B6','EU') THEN 1 ELSE 0 END,
            sort_order
    FROM lh_silver.dbo.dim_country;
    INSERT INTO gold.load_log VALUES (@now, 'dim_country', @@ROWCOUNT, NULL);

    /* ---- dim_compare_country: same rows, used by the comparison-country slicer ---- */
    TRUNCATE TABLE gold.dim_compare_country;
    INSERT INTO gold.dim_compare_country
    SELECT country_code, country_name, is_aggregate, sort_order FROM gold.dim_country;
    INSERT INTO gold.load_log VALUES (@now, 'dim_compare_country', @@ROWCOUNT, NULL);

    /* ---- dim_indicator: published indicators ---- */
    TRUNCATE TABLE gold.dim_indicator;
    INSERT INTO gold.dim_indicator
    SELECT  CASE WHEN sub_item = 'TOTAL' THEN indicator_code ELSE indicator_code + '_' + sub_item END,
            indicator_code, sub_item, indicator_name, unit, category,
            frequency, higher_is_better, 0
    FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY indicator_code, sub_item ORDER BY frequency) AS rn
        FROM lh_silver.dbo.dim_indicator
    ) d
    WHERE rn = 1;

    /* ---- dim_indicator: derived in Gold ---- */
    INSERT INTO gold.dim_indicator VALUES
      ('BOND_SPREAD_DE',      'BOND_SPREAD_DE',      'TOTAL', '10-year bond spread vs Germany',                 'bps', 'Bonds',      'M', 0,    1),
      ('HICP_GAP_EA',         'HICP_GAP_EA',         'TOTAL', 'Inflation gap vs euro area (country - EA)',      'pp',  'Inflation',  'M', NULL, 1),
      ('REAL_DFR',            'REAL_DFR',            'TOTAL', 'Real ECB deposit rate (DFR - euro area HICP)',   '%',   'Rates',      'M', NULL, 1),
      ('MORTGAGE_SPREAD_DFR', 'MORTGAGE_SPREAD_DFR', 'TOTAL', 'Mortgage rate minus ECB deposit rate',           'pp',  'Bank rates', 'M', 0,    1);

    INSERT INTO gold.load_log
    SELECT @now, 'dim_indicator', COUNT(*), NULL FROM gold.dim_indicator;
END;
GO

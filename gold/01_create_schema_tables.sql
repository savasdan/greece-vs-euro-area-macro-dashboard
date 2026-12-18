/* =============================================================================
   wh_gold – 01: schema and tables
   Run once (re-running drops and recreates the tables; data is rebuilt by
   gold.usp_load_gold from lh_silver anyway).
   Source: lh_silver (same workspace, cross-database query: lh_silver.dbo.<table>)
   ============================================================================= */
IF SCHEMA_ID('gold') IS NULL EXEC('CREATE SCHEMA gold');
GO

DROP TABLE IF EXISTS gold.dim_date;
CREATE TABLE gold.dim_date (
    [date]          date        NOT NULL,
    date_key        int         NOT NULL,   -- yyyymmdd
    [year]          int         NOT NULL,
    [quarter]       int         NOT NULL,
    [month]         int         NOT NULL,
    month_name      varchar(3)  NOT NULL,
    year_month      varchar(7)  NOT NULL,   -- 2026-11
    year_quarter    varchar(7)  NOT NULL,   -- 2026-Q3
    is_month_end    bit         NOT NULL,
    is_quarter_end  bit         NOT NULL,
    is_year_end     bit         NOT NULL
);

DROP TABLE IF EXISTS gold.dim_country;
CREATE TABLE gold.dim_country (
    country_code        varchar(10)  NOT NULL,
    country_name        varchar(100) NOT NULL,
    is_euro_area        bit          NULL,
    euro_adoption_year  int          NULL,
    is_aggregate        bit          NOT NULL,  -- EA, EU etc.: never sum/average with countries
    sort_order          int          NOT NULL   -- GR = 1, EA = 2, rest = 3
);

-- Copy of dim_country with no relationship in the model: drives the "comparison country" slicer
DROP TABLE IF EXISTS gold.dim_compare_country;
CREATE TABLE gold.dim_compare_country (
    country_code  varchar(10)  NOT NULL,
    country_name  varchar(100) NOT NULL,
    is_aggregate  bit          NOT NULL,
    sort_order    int          NOT NULL
);

DROP TABLE IF EXISTS gold.dim_indicator;
CREATE TABLE gold.dim_indicator (
    indicator_key    varchar(60)  NOT NULL,     -- indicator_code, plus _<sub_item> when not TOTAL
    indicator_code   varchar(40)  NOT NULL,
    sub_item         varchar(20)  NOT NULL,
    indicator_name   varchar(200) NOT NULL,
    unit             varchar(30)  NULL,
    category         varchar(30)  NULL,
    native_frequency varchar(1)   NULL,         -- D/B/M/Q/A as published
    higher_is_better bit          NULL,         -- NULL = neutral
    is_derived       bit          NOT NULL      -- computed in Gold (spreads, gaps)
);

DROP TABLE IF EXISTS gold.fact_macro_monthly;
CREATE TABLE gold.fact_macro_monthly (
    month_date     date        NOT NULL,        -- first day of month
    date_key       int         NOT NULL,
    country_code   varchar(10) NOT NULL,
    indicator_key  varchar(60) NOT NULL,
    value          float       NOT NULL
);

DROP TABLE IF EXISTS gold.fact_macro_quarterly;
CREATE TABLE gold.fact_macro_quarterly (
    quarter_date   date        NOT NULL,        -- first day of quarter
    date_key       int         NOT NULL,
    country_code   varchar(10) NOT NULL,
    indicator_key  varchar(60) NOT NULL,
    value          float       NOT NULL
);

DROP TABLE IF EXISTS gold.fact_macro_annual;
CREATE TABLE gold.fact_macro_annual (
    year_date      date        NOT NULL,        -- 1 January
    date_key       int         NOT NULL,
    country_code   varchar(10) NOT NULL,
    indicator_key  varchar(60) NOT NULL,
    value          float       NOT NULL
);

DROP TABLE IF EXISTS gold.fact_rates_daily;
CREATE TABLE gold.fact_rates_daily (
    [date]         date        NOT NULL,
    date_key       int         NOT NULL,
    country_code   varchar(10) NOT NULL,
    indicator_key  varchar(60) NOT NULL,
    value          float       NOT NULL
);

DROP TABLE IF EXISTS gold.load_log;
CREATE TABLE gold.load_log (
    run_at       datetime2(3) NOT NULL,
    step         varchar(60)  NOT NULL,
    rows_loaded  bigint       NULL,
    message      varchar(400) NULL
);
GO

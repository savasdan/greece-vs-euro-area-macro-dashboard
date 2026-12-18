# Technical notes

Greece vs Euro area macro dashboard on Microsoft Fabric. Source: ECB Data Portal API (free, no key).
Medallion: `config_series` → Bronze (`bronze_ecb_observations`, `ops_load_log`) → Silver → Gold → Power BI.

## 0. Workspace layout

| Item | Type | Holds | Written by |
|---|---|---|---|
| `lh_bronze` | Lakehouse | `config_series`, `bronze_ecb_observations`, `ops_load_log` | `nb_00_config_series`, `nb_01_bronze_ingest` |
| `lh_silver` | Lakehouse | `silver_observations`, `dim_country`, `dim_indicator`, `dim_date` | `nb_02_silver_transform` (reads `lh_bronze`) |
| `wh_gold` | Warehouse | schema `gold`: dims + facts for Power BI | stored procedure `gold.usp_load_gold` (T-SQL, reads `lh_silver` cross-database) |

- Notebooks use fully qualified names (`lh_bronze.config_series`), so they don't depend on which Lakehouse is "default". Still attach: `lh_bronze` to nb_00/nb_01, both `lh_bronze` and `lh_silver` to nb_02.
- If "Lakehouse schemas" was enabled when creating a Lakehouse, names become `lh_bronze.dbo.table`: change `BRONZE_LH` / `SILVER_LH` at the top of each notebook to `"lh_bronze.dbo"` / `"lh_silver.dbo"`.
- Run order: `nb_00` (only when config changes) → `nb_01` → `nb_02` → `EXEC gold.usp_load_gold;` in `wh_gold`.
- Power BI connects only to `wh_gold`, so readers never need access to Bronze/Silver.

## 1. ECB dataflows (datasets) we use

| Dataflow | Full name | What we take from it |
|---|---|---|
| **HICP** | Harmonised Index of Consumer Prices | Inflation: index and annual rate, plus components (core, energy, food, services, goods). Replaces the old `ICP` dataset (discontinued Feb 2026). Provider code `4D0`. |
| **FM** | Financial Market data | ECB policy rates: DFR (deposit facility rate), MRO (main refinancing operations rate), and Euribor 3M. |
| **EST** | Euro Short-Term Rate | €STR, the daily overnight interbank rate. |
| **IRS** | Interest Rate Statistics | 10-year government bond yields (Maastricht convergence criterion). Used for the GR–DE spread. |
| **MIR** | MFI Interest Rate statistics | Rates banks charge or pay: mortgages, loans to businesses, household time deposits. |
| **EXR** | Exchange Rates | Official euro reference rates vs USD, GBP, CHF, JPY (daily and monthly average). |
| **MNA** | Main National Accounts | Real GDP, year-on-year growth. |
| **LFSI** | Labour Force Survey Indicators | Unemployment rate: total (ages 15-74, `UNEMP_RATE`) and youth (ages 15-24, `UNEMP_YOUTH`). |
| **GFS** | Government Finance Statistics | Government debt and deficit/surplus as % of GDP. |

**Euro area code differs per dataflow:** `U2` for HICP, MIR, FM, EST. `I10` for MNA, LFSI, GFS (`I9` stopped at 2026-Q1).
**Greek GDP in MNA** is published with unit `XDC`, not `EUR`, hence `EUR+XDC` in the GDP key.

## 2. `config_series` columns

One row = one call to the ECB API.

| Column | Meaning |
|---|---|
| `series_id` | Unique name of the row, e.g. `GDP_YOY`. This is how you find it in the log. Don't rename it (renaming = new full load). |
| `dataflow` | ECB dataset to call (see section 1). |
| `series_key` | Exact filter of the call. Dimensions separated by `.`. `+` means "and" (`GR+I10` = Greece and euro area). An empty position (`M..N`) means all values, e.g. all countries. First dimension = frequency (`D`, `B`, `M`, `Q`, `A`). |
| `indicator_code` | Indicator as it will appear in Silver/Gold, e.g. `HICP_YOY`. Several rows can share it (e.g. two `HICP_INDEX` rows for GR and EA). |
| `country_code` | Filled only when the row is for one country. Empty (`None`) when it returns several; the country then comes from the data. |
| `unit` | `%`, `% of GDP`, `index`, `ccy per EUR`. |
| `category` | Report grouping: Inflation, Rates, Bonds, Bank rates, FX, Real economy, Fiscal. Maps to Power BI pages. |
| `name` | Human-readable description, shown in visuals. |
| `is_active` | `false` = `nb_01` skips the row. Pauses an indicator without deleting it. |

Test a key in the browser:
`https://data-api.ecb.europa.eu/service/data/<dataflow>/<series_key>?format=csvdata&lastNObservations=1`

## 3. Bronze tables

Two tables: one holds the **data**, the other the **history of loads**. When something is missing, the log shows which call failed and when, without digging through the data.

### `bronze_ecb_observations`
One row per value (series × period × load). Everything is text, exactly as the ECB sent it. Append-only.

| Column | Meaning |
|---|---|
| `series_id`, `dataflow` | Which config row the value came from. |
| `series_key` | Full key of that specific series, e.g. `M.GR.N.000000.4D0.ANR`. Silver derives country and indicator from it. |
| `time_period` | Period as published: `2026-11`, `2026-Q3`, `2026-12-15`, `2025`. |
| `obs_value` | The value. |
| `request_url` | Exact URL called; re-open it in a browser if something looks wrong. |
| `_ingested_at`, `_batch_id` | When and in which run the row was loaded. Since we append, Silver uses these to keep the latest version of each value. |

### `ops_load_log`
One row per config series per run.

| Column | Meaning |
|---|---|
| `batch_id` | The run; same as `_batch_id` in Bronze. |
| `series_id`, `dataflow`, `series_key` | Which call was made. |
| `mode` | `full` or `incremental`. |
| `updated_after` | For incremental: changes requested since this timestamp. |
| `status` | `success`, `no_data` (nothing new), `error`. |
| `rows_written`, `series_count` | Rows and distinct series returned. |
| `duration_s` | Seconds the call took. |
| `error` | Error message, if any. |
| `started_at` | When the call started. |

Find problems: `SELECT * FROM ops_load_log WHERE status = 'error' ORDER BY started_at DESC`

## 4. `time_period` → dates (done in Silver)

Bronze keeps `time_period` as the ECB sends it. Silver reads the frequency (first character of the series key: D, M, Q, A) and creates:
- **`period_date`**: a real date, first day of the period. `2026-11` → 2026-11-01, `2026-Q3` → 2026-07-01, `2025` → 2025-01-01.
- **`frequency`**: D, M, Q or A.

Everything then joins to one `dim_date`. In Gold each frequency has its own fact table, so quarterly GDP is never accidentally compared with monthly inflation.

## 5. What's inside a Lakehouse table folder

Never touch these folders by hand.

- **`_delta_log/`**: the Delta transaction log. Each write adds a JSON listing which parquet files were added or removed; every 10 commits a checkpoint is written. Powers `DESCRIBE HISTORY` and time travel (`VERSION AS OF`).
- **`part-0000X…parquet`**: the data files. Not partitions (we don't use `partitionBy`); Spark wrote one file per task. For a table this small (~200 KB) no partitioning is needed; run `OPTIMIZE` occasionally to merge small files.
- **`metadata/`**: almost certainly the Iceberg metadata OneLake generates automatically so Iceberg tools can read the table.
- **`_metadata/`**: Fabric-internal file for managing the table (not Delta). Exact contents not confirmed.

## 6. HICP component codes (ICP_ITEM, provider 4D0)

| Code | Meaning |
|---|---|
| `000000` | All items (headline) |
| `XEF000` | Core: excl. energy, food, alcohol & tobacco |
| `NRGY00` | Energy |
| `FOOD00` | Food incl. alcohol & tobacco |
| `SERV00` | Services |
| `GOODS0` | Goods |
| `IGXE00` | Non-energy industrial goods |

Always read ECB CSVs with `dtype=str`, otherwise `000000` becomes `0`.


## 7. Gold (`wh_gold`, schema `gold`)

SQL files: `gold/` (`01_create_schema_tables.sql` once, `02`–`04` stored procedures, `05_checks.sql` after each load).
Everything is a full rebuild from `lh_silver`, so `EXEC gold.usp_load_gold;` can be run any number of times.

| Table | Grain | Content |
|---|---|---|
| `gold.dim_date` | day | Calendar 2015 → end of next year, `date_key` = yyyymmdd. |
| `gold.dim_country` | country | + `is_aggregate` (EA, EU, B6…: never sum/average with countries), `sort_order` (GR 1, EA 2). |
| `gold.dim_compare_country` | country | Copy of `dim_country` (`country_code`, `country_name`, `is_aggregate`, `sort_order`), filled by `gold.usp_load_dims`. No relationship in the model: it only drives the report slicer "Compare Greece with". |
| `gold.dim_indicator` | indicator_key | `indicator_key` = `indicator_code` or `indicator_code_SUBITEM` (e.g. `HICP_COMP_YOY_CORE`, `FX_SPOT_AVG_USD`). `is_derived` = computed in Gold. |
| `gold.fact_macro_monthly` | month × country × indicator | Main fact for the report. |
| `gold.fact_macro_quarterly` | quarter × country × indicator | GDP growth. |
| `gold.fact_macro_annual` | year × country × indicator | Debt, deficit. |
| `gold.fact_rates_daily` | day × indicator | €STR, FX, DFR/MRO forward-filled to every day. |
| `gold.load_log` | run × step | Rows loaded per step. |

**Rules in the monthly fact**
- Monthly series as published.
- €STR: monthly average. FX: use `FX_SPOT_AVG_*` (official monthly average); daily FX only in `fact_rates_daily`.
- DFR / MRO: rate **in force at month end** (the ECB publishes them only on change dates). Their `start_period` in `config_series` is `2014-01`, so the rate set on 2014-09-10 covers Jan–Nov 2015. Rows before 2015 stay in Silver but never reach Gold facts (they are joined to `dim_date`, which starts 2015).

**Derived indicators** (`is_derived = 1`, monthly)
| Key | Formula | Unit |
|---|---|---|
| `BOND_SPREAD_DE` | (10y country − 10y DE) × 100 | bps |
| `HICP_GAP_EA` | HICP country − HICP EA | pp |
| `REAL_DFR` | DFR (month end) − HICP EA (country EA) | % |
| `MORTGAGE_SPREAD_DFR` | mortgage rate − DFR (21 euro area countries, EA) | pp |

Power BI: Direct Lake on `wh_gold`, relationships `fact.indicator_key → dim_indicator`, `fact.country_code → dim_country`, `fact.date_key → dim_date.date_key`.


## 8. Daily pipeline `pl_ecb_daily`

Data Pipeline in workspace `ECB_project`. Steps, each only if the previous succeeded:
1. `nb_01_bronze_ingest` (parameters `full_load`, `only_series_ids` come from the pipeline parameters; defaults `false` / empty).
2. `nb_02_silver_transform`. Its last cell **refreshes the SQL analytics endpoint of `lh_silver`** and waits, so the Warehouse sees the new Silver data. Nobody has to refresh it by hand; if the refresh fails the pipeline stops here.
3. Stored procedure `gold.usp_load_gold` on `wh_gold`.
4. **Semantic model refresh** activity (built-in pipeline activity, Power BI connection created in the UI with your sign-in): reframes the Direct Lake model `sm_ecb_macro`, "Wait on completion" on.

`nb_00_config_series` is not in the pipeline: run it by hand only after changing the list of series.

Reload one series from scratch (e.g. after changing its `start_period`): run the pipeline with `full_load = true` and `only_series_ids = "ECB_DFR,ECB_MRO"`.


## 9. Semantic model `sm_ecb_macro` (Direct Lake on `wh_gold`)

Definition (TMDL) in `semantic_model/sm_ecb_macro.SemanticModel/`. Direct Lake reads the Delta files of `wh_gold` directly: no import, no scheduled data refresh. A "refresh" only reframes the model to the latest table versions (seconds); the pipeline's Semantic model refresh activity does it as the last step.

**Tables:** `dim_date` (marked as date table on `date`), `dim_country`, `dim_indicator`, the 4 facts, `load_log` (hidden). `dim_compare_country` has no relationship to anything (see Comparison country below). All fact columns are hidden: build visuals from dim columns + measures.

**Relationships** (many-to-one, single direction), from every fact: `date_key → dim_date.date_key`, `country_code → dim_country.country_code`, `indicator_key → dim_indicator.indicator_key`. The facts are not related to each other (galaxy schema): put dims, never fact columns, on slicers and axes.

**Measures** (on the fact tables, by display folder). Always filter **one indicator** (`dim_indicator`), because values of different indicators must not be averaged together.
| Folder | Measures |
|---|---|
| Monthly | `Monthly Value`, `Monthly Value GR`, `Monthly Value EA`, `Monthly GR vs EA`, `Monthly Change 12M` |
| Monthly\Latest | `Latest Month`, `Latest Monthly Value` (+ GR / EA), `Latest GR vs EA`, `Latest Monthly Change 12M` (for KPI cards; latest month inside the current filters) |
| Quarterly, Annual, Daily | `<Freq> Value` (+ GR / EA), `<Freq> GR vs EA`, `Latest <Freq> Period`, `Latest <Freq> Value` (+ GR / EA) |
| Info | `Selected Indicator`, `Selected Unit`, `Last Gold Load` |

Format: values `#,0.00`; the unit comes from `dim_indicator[unit]` (show it with `Selected Unit`).

**Comparison country** (display folders Compare and Sparkline)
- `Compare Country Code` = the country picked in `dim_compare_country`, or `EA` when nothing or several are picked. `Compare Country Name` and `Compare Label` (chart subtitle) build on it. `Compare Label` adds "(no data for this indicator)" when the country has none.
- Pattern of every `... Compare` measure: `VAR c = [Compare Country Code] RETURN CALCULATE(<base measure>, TREATAS({c}, dim_country[country_code]))`. TREATAS applies the pick to `dim_country`, so no relationship is needed.
- Measures: `Monthly / Quarterly / Annual Value Compare`, `Latest <Freq> Value Compare`, `Monthly GR vs Compare`, `Latest GR vs Compare`, `Latest Monthly Change 12M GR / Compare`, `Latest Month GR / Compare`, `Latest Quarterly Period GR`. The differences are blank when either side is missing. `Latest Monthly / Quarterly Compare Text` show "n/a" on KPI cards.
- Sparkline helpers: `Monthly Value GR / Compare / EA 24M` and `Quarterly Value GR / Compare 24M` keep only the last 24 months up to the latest data.
- `Monthly / Quarterly / Annual Value GR + Compare`, `Latest Monthly Value GR + Compare` (and the `24M` versions for the sparklines): used with `dim_country[country_name]` in the legend, so the legend shows the name of the selected country. They return a value only for Greece and the country picked in the slicer.
- `Monthly Value Bond Peers + Compare`, `Bond Chart Label`: 10-year bond chart. Five fixed countries (GR, DE, IT, ES, PT) plus the country picked in the slicer.
- `Inflation Gap Title`, `Unemployment Gap Title`: chart titles with the name of the selected country.
- Colours in these charts are fixed per country name (`NAMES` in `report/build_report.py`): Greece blue, every other country amber. Add the name there when a new country is loaded.
- `Highlight Color GR`: returns `#0D5EAF` for Greece and `#B8BEC6` for every other country (conditional bar colour).

**Pipeline:** the Semantic model refresh activity lists its tables one by one. `dim_compare_country` must be ticked there (or all ticks removed, to refresh the whole model). The same goes for any new table.

**Country coverage** (since 2026-12-17; the lists are `EA21` and `NON_EURO` in `nb_00_config_series`)
| Countries | Indicators |
|---|---|
| All 27 EU countries + euro area + EU27 (`B6`) | Headline inflation, HICP components, unemployment (total and youth), GDP, government debt and balance |
| All 21 euro area countries + euro area | Mortgage / business loan / deposit rates |
| All 21 euro area countries, no aggregate | 10-year bonds (and the spread vs Germany) |
| EU, changing composition (`B0`) | Headline inflation only. Loaded, but hidden from the report slicer |

Shorter histories: bank rates for Bulgaria start in 2026-01 and for Croatia in 2023-01 (euro entry), Irish household deposits in 2017-07, Estonian 10-year bonds in 2020-06.


## 10. Power BI report

**ECB Macro – Greece vs Euro Area** (on `sm_ecb_macro`, in English)

| Page | Question it answers |
|---|---|
| Overview | Where does Greece stand today versus the comparison country? |
| Inflation | Is Greek inflation converging to the euro area? |
| Monetary policy & banks | How fast did ECB decisions reach Greek borrowers? |
| Bonds & public finances | Do markets trust Greece again? |
| Growth & jobs | Is Greece catching up? |
| Exchange rates | The euro against major currencies |

- **Colours:** Greece is always `#0D5EAF` (blue), the comparison country always `#F2A900` (amber), other countries grey or muted. Series that belong to neither (ECB rates, FX) are dark grey, with red for €STR.
- **Shared slicers** (synced across pages): "Period" on `dim_date[date]` and "Compare Greece with" on `dim_compare_country[country_name]` (single select, default Euro area, Greece and `B0` excluded by a slicer filter). The Exchange rates page has only "Period". The period ends on the last calendar date (end of next year), not on the last data date.
- **Country coverage:** see section 9. Where the chosen country has no data, cards show "n/a" and chart subtitles say so.
- **Units:** the measures take their display format from `dim_indicator[unit]` (hidden measures `Value Format` and `Gap Format`): % for rates and shares of GDP, pp for differences, bps for the spread, nothing for exchange rates and indices. The % is only appended, values are not multiplied by 100. It shows in tooltips, axes, labels and cards.
- **10-year bond chart:** shows GR, DE, IT, ES, PT plus the country picked in the slicer (amber). Euro area countries only; Estonia starts in 2020-06. If one of the four peers is picked it keeps its own colour. The spread chart is always Greece vs Germany.
- **Overview cards:** inflation, unemployment and GDP show the latest period of each country under its own number (`Latest Month GR` / `Compare`, `Latest Quarterly Period GR` / `Compare`), because some countries publish later than Greece.
- **Exchange rates page:** the table uses `FX Latest`, `FX Change 1M` and `FX Change 12M` (last rate on or before the same day 1 / 12 months earlier; positive = stronger euro; they ignore the Period slicer). Its monthly charts use `fact_macro_monthly[month_date]`, formatted as "Aug 2024", instead of `dim_date[date]`.
- **Files:** `report/build_report.py` writes the report definition (PBIR) into `report/ECB_Macro.Report/`. It prints `STALE` for files left from an earlier build: move those away before uploading. It only writes local files; uploading to Fabric is a separate step. Edits made in the Power BI UI are not in the script and would be overwritten by an upload.
- **Screenshots:** `report/screenshots/`, one PNG per page, taken from a PDF export.

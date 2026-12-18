# Greece vs Euro Area: an end-to-end macro dashboard on Microsoft Fabric

How does the Greek economy compare with the euro area, and how quickly do ECB decisions reach Greek borrowers? This project answers that with a daily pipeline that loads official data from the **ECB Data Portal**, models it in a medallion architecture on **Microsoft Fabric**, and serves it to a six-page **Power BI** report through **Direct Lake**.

![Overview page](report/screenshots/1_overview.png)

**Stack:** Microsoft Fabric (Lakehouse, Warehouse, Data Pipeline) · PySpark · T-SQL · Delta Lake · Direct Lake · DAX / TMDL · Power BI (PBIR) · Python

## Highlights

- **Metadata-driven ingestion.** Every API request is a row in `config_series`. Adding an indicator means adding a row, not writing a new notebook.
- **Incremental loads.** After the first full load, each series asks the API only for what changed since its last successful run (`updatedAfter`). Revised values arrive as new rows and Silver keeps the latest one.
- **Logging and checks.** Each request is logged with its status, row count, duration and error. SQL checks look for duplicate keys and missing dimension rows.
- **Star schema with one fact table per frequency** (daily, monthly, quarterly, annual), so quarterly GDP is never mixed with monthly inflation by accident.
- **Pick any comparison country.** One slicer switches the comparison between the euro area, the EU and the other EU countries, using DAX `TREATAS` on a disconnected table.
- **Report as code.** `report/build_report.py` generates the whole Power BI report definition.

## Architecture

```mermaid
flowchart LR
    API["ECB Data Portal<br/>REST API (CSV)"] --> B
    CFG["config_series<br/>one row per request"] --> B
    subgraph Fabric["Microsoft Fabric"]
        B["<b>Bronze</b><br/>lh_bronze (Lakehouse)<br/>raw text, append-only, load log"]
        S["<b>Silver</b><br/>lh_silver (Lakehouse)<br/>typed, deduplicated, dimensions"]
        G["<b>Gold</b><br/>wh_gold (Warehouse)<br/>star schema, derived indicators"]
        M["<b>Semantic model</b><br/>sm_ecb_macro (Direct Lake)"]
        B -->|"PySpark: nb_02"| S -->|"T-SQL: gold.usp_load_gold"| G --> M
    end
    M --> R["Power BI report<br/>6 pages"]
```

The Data Pipeline `pl_ecb_daily` runs the steps in order, and each step starts only if the previous one succeeded:

| Step | What it does |
|---|---|
| 1. Bronze ingest | `nb_01` calls the ECB API for every active series and appends the raw response. |
| 2. Silver transform | `nb_02` parses the ECB series keys, types and deduplicates the values, builds the dimensions, then refreshes the Lakehouse SQL endpoint so Gold reads current data. |
| 3. Gold load | `gold.usp_load_gold` rebuilds the dimensions and facts. It is safe to run again at any time. |
| 4. Model refresh | Points the Direct Lake model to the latest table versions. No data is copied. |

Gold also computes four indicators the ECB does not publish in this form:

| Indicator | Formula | Unit |
|---|---|---|
| Bond spread vs Germany | (10-year yield − German 10-year yield) × 100 | bps |
| Inflation gap | country HICP − euro area HICP | pp |
| Real deposit rate | ECB deposit rate − euro area HICP | % |
| Mortgage spread | new mortgage rate − ECB deposit rate | pp |

## Data source

All data comes from the [ECB Data Portal](https://data.ecb.europa.eu) REST API, which is free and needs no API key. History starts in January 2015, where available.

| Dataset | Used for |
|---|---|
| `HICP` | Inflation: headline and components |
| `FM`, `EST` | ECB policy rates, Euribor 3-month, €STR |
| `IRS` | 10-year government bond yields |
| `MIR` | Mortgage, business loan and deposit rates |
| `EXR` | Euro exchange rates (USD, GBP, CHF, JPY) |
| `MNA` | Real GDP growth |
| `LFSI` | Unemployment, total and youth |
| `GFS` | Government debt and budget balance |

Example request, which you can open in a browser:

```
https://data-api.ecb.europa.eu/service/data/HICP/M.GR.N.000000.4D0.ANR?format=csvdata&lastNObservations=1
```

## Key findings

Figures are from the data load of 18 December 2026. The screenshots show the same load, with the report filtered to January 2024 to December 2026. The ECB revises data, so newer loads can differ slightly.

- **Markets price Greek debt very differently now.** The 10-year spread over Germany fell from a peak of 1,188 bps (April 2015) to 90 bps (November 2026). Greece now borrows more cheaply than Italy (4.19% vs 4.50%).
- **Unemployment has nearly converged.** It fell from 25.6% to 7.7% between January 2015 and October 2026. The gap to the euro area shrank from 14.2 pp to 1.1 pp.
- **Debt is high but falling fast.** It went from 209.4% of GDP in 2020 to 145.4% in 2025, with a budget surplus of 2.0% of GDP in 2025, against a euro area deficit of 3.0%.
- **Growth is ahead of the euro area.** Real GDP grew 2.0% year on year in Q3 2026, against 1.3%.
- **Inflation is the weak spot.** Greece was at 4.4% in November 2026 against 3.7% in the euro area, with energy rising fastest (21.7%).
- **New mortgages are now cheaper than the euro area average.** The rate was 3.24% against 3.71% in October 2026. In December 2021 it was 2.53% against 1.31%.

## Report pages

| Page | Question it answers |
|---|---|
| Overview | Where does Greece stand today versus the comparison country? |
| [Inflation](report/screenshots/2_inflation.png) | Is Greek inflation converging to the euro area? |
| [Monetary policy & banks](report/screenshots/3_monetary_policy.png) | How fast did ECB decisions reach Greek borrowers? |
| [Bonds & public finances](report/screenshots/4_bonds.png) | Do markets trust Greece again? |
| [Growth & jobs](report/screenshots/5_growth_jobs.png) | Is Greece catching up? |
| [Exchange rates](report/screenshots/6_exchange_rates.png) | How strong is the euro against major currencies? |

![Bonds and public finances page](report/screenshots/4_bonds.png)

![Monetary policy and banks page](report/screenshots/3_monetary_policy.png)

## Repository structure

```
├── notebooks/        PySpark notebooks: series config, Bronze ingest, Silver transform
├── gold/             T-SQL: tables, load procedures, data checks
├── pipeline/         Data Pipeline definition (template)
├── semantic_model/   Direct Lake semantic model (TMDL)
├── report/           Power BI report definition (PBIR), its generator, screenshots
└── docs/             Technical notes: tables, columns, measures, ECB key syntax
```

## How to run it

You need a Microsoft Fabric workspace with an active capacity (a trial works if your tenant allows it).

1. **Create the storage.** In one workspace, create the Lakehouses `lh_bronze` and `lh_silver` and the Warehouse `wh_gold`. If your Lakehouses have schemas enabled, change `BRONZE_LH` and `SILVER_LH` at the top of the notebooks (for example to `lh_bronze.dbo`).
2. **Import the notebooks** from `notebooks/`. Attach `lh_bronze` to `nb_00` and `nb_01`, and both Lakehouses to `nb_02`, with `lh_silver` as the default.
3. **Run them in order:** `nb_00_config_series`, `nb_01_bronze_ingest`, `nb_02_silver_transform`. The first run loads the full history.
4. **Build Gold.** In `wh_gold`, run the scripts `01` to `04` from `gold/`, then `EXEC gold.usp_load_gold;`. Use `05_checks.sql` to verify the result.
5. **Fill in the placeholders** below in your own copy.
6. **Deploy the pipeline, semantic model and report** in that order, with the [Fabric REST API](https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/item-definition-overview), which accepts these definition files. The report needs the ID of the deployed model.
7. **Finish the pipeline.** Add a *Semantic model refresh* activity after the Gold step in the Fabric UI, then set a daily schedule.

| Placeholder | Replace with | Files |
|---|---|---|
| `{{WS_ID}}` | Workspace ID | `pipeline/pl_ecb_daily.template.json` |
| `{{NB01_ID}}`, `{{NB02_ID}}` | IDs of the Bronze and Silver notebooks | `pipeline/pl_ecb_daily.template.json` |
| `{{WH_ID}}` | ID of `wh_gold` | pipeline template, `semantic_model/.../definition/expressions.tmdl` |
| `{{WH_SQL_ENDPOINT}}` | SQL connection string of `wh_gold` | pipeline template, `semantic_model/.../definition/expressions.tmdl` |
| `{{MODEL_ID}}` | ID of the deployed semantic model | `report/ECB_Macro.Report/definition.pbir` |

To regenerate the report definition, run `ECB_MODEL_ID=<your model id> python3 report/build_report.py`. It needs only the Python standard library.

## Notes

- Table, column and measure details, plus lessons learned about ECB series keys, are in [docs/technical_notes.md](docs/technical_notes.md).
- This is a personal portfolio project. It is not affiliated with or endorsed by the European Central Bank, and nothing in it is investment advice.
- Source of the data: ECB Data Portal.

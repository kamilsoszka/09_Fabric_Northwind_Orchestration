# Fabric Northwind Orchestration

[![CI](https://github.com/kamilsoszka/fabric-northwind-orchestration/actions/workflows/ci.yml/badge.svg)](https://github.com/kamilsoszka/fabric-northwind-orchestration/actions/workflows/ci.yml)
[![Microsoft Fabric](https://img.shields.io/badge/Microsoft_Fabric-Warehouse_%26_Data_Factory-742774?logo=microsoft&logoColor=white)](#architecture)
[![PySpark](https://img.shields.io/badge/Ingestion-PySpark-E25A1C?logo=apachespark&logoColor=white)](#why-staging)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Config-driven ingestion, orchestration, dimensional modeling, automated data quality, operational monitoring, CI/CD governance, and controlled Development-to-Test deployment built with Microsoft Fabric.

## TL;DR

- **Problem:** Truncating active Warehouse tables prior to external OData extraction risks leaving analytical tables empty or partially populated whenever the public API times out or drops connections mid-load.
- **Solution:** Implemented a **Staging + Transactional Promotion** pattern (`Notebook_1` PySpark ingestion into `dbo.stg_*` -> `dbo.usp_promote_northwind_staging` truncate-and-reload in a single T-SQL transaction), a curated star-schema dimensional model (`analytics` schema), automated GitHub Actions CI (`Pytest` + `Ruff`), and controlled `Development -> Test` Deployment Pipeline promotion.
- **Result:** `2,155` `FactSales` rows reconciled (`0.00` freight discrepancy across `830` distinct orders), **11 logged checks (8 row-count, 3 date-integrity) + in-transaction key, RI, and reconciliation controls** passing, and end-to-end validated Test pipeline execution (`v2.0.0`).

## Project Screenshots

### Workspace and Task Flow

![Microsoft Fabric workspace and Northwind Orchestration Task Flow](workspace-overview.png)

### Deployment Pipeline

![Microsoft Fabric Northwind Orchestration Deployment Pipeline](deployment-pipeline.png)

## Project Overview

Fabric Northwind Orchestration (`v2.0.0`) demonstrates how to build, operate, monitor, version, and deploy a controlled batch data pipeline in Microsoft Fabric.

The solution:

- ingests eight Northwind source tables from a public OData service using a PySpark Notebook;
- isolates ingestion into Warehouse staging tables before promoting data via a single T-SQL transaction (truncate-and-reload);
- rebuilds a curated dimensional model and continuous date dimension;
- validates dimensional relationships, keys, and business rules;
- reconciles source and analytical data;
- records successful and failed pipeline executions;
- supports environment-specific configuration via Variable Library;
- enforces automated code and configuration checks via GitHub Actions CI (`Pytest`, `Ruff`);
- versions supported Fabric items in GitHub and deploys controlled changes from Development to Test.

The project was built with Microsoft Fabric Trial resources and requires no Azure subscription or paid services.

## Business Scenario

A company needs a repeatable, resilient, and observable process for loading operational sales data into an analytical warehouse:

- ingest customer, order, product, employee, supplier, category, shipping, and order-line data;
- prevent duplicate accumulation and protect active tables against partial loads during repeated full loads;
- rebuild a dimensional analytical model while preserving a clearly defined fact-table grain;
- generate a continuous calendar from available source dates;
- validate data and reconcile source-to-fact values after every analytical refresh;
- record successful and failed pipeline executions;
- support environment-specific configuration and scheduled runs;
- maintain supported Microsoft Fabric item definitions in GitHub with automated CI checks and controlled `Development -> Test` deployment.

## Architecture

```mermaid
flowchart LR
    OData["Northwind OData Service"]
    NB["Notebook (PySpark)<br/>Notebook_1"]
    STG["Staging Tables<br/>dbo.stg_*"]
    PROMOTE["T-SQL Transactional Promotion<br/>dbo.usp_promote_northwind_staging"]
    SOURCE["Active Tables<br/>dbo.*"]
    MODEL["Dimensional Model<br/>analytics schema"]
    DATE["Continuous Date Dimension<br/>analytics.DimDate"]
    DQ["Data Quality Framework<br/>DataQualityRunLog"]
    LOG["Operational Monitoring<br/>PipelineRunLog"]
    VAR["Variable Library<br/>vl_northwind_config"]
    PIPE["Data Factory Pipeline<br/>pl_northwind_full_load"]
    GIT["GitHub Source Control (main)"]
    CI["GitHub Actions CI (Pytest + Ruff)"]
    DEPLOY["Deployment Pipeline<br/>Development to Test"]

    OData --> NB
    VAR --> PIPE
    PIPE --> NB
    NB --> STG
    STG --> PROMOTE
    PIPE --> PROMOTE
    PROMOTE --> SOURCE
    SOURCE --> MODEL
    SOURCE --> DATE
    PIPE --> MODEL
    MODEL --> DQ
    DATE --> DQ
    PIPE --> LOG
    NB -. source control .-> GIT
    PIPE -. source control .-> GIT
    SOURCE -. source control .-> GIT
    VAR -. source control .-> GIT
    GIT --> CI
    CI -. manual gate .-> DEPLOY
```

## Key Engineering Decisions

| Decision | Rationale & Rejected Alternatives |
| --- | --- |
| **Staging + Transactional Promotion (`dbo.stg_*` + `dbo.usp_promote_northwind_staging` truncate-and-reload in a single transaction) instead of direct pre-extraction `TRUNCATE`** | Isolates external OData API timeouts and network drops inside transient staging tables so active `dbo.*` tables remain complete and queryable throughout extraction, promoting in one rollback-safe T-SQL transaction. *Rejected:* truncating active `dbo.*` tables before extraction, which left downstream queries exposed to empty or partial tables on mid-stream API failures. |
| **Order Freight allocated to lowest `ProductID` line instead of repeating across lines** | Source `Orders.Freight` exists at order grain (`830` orders) while `FactSales` is at order-product-line grain (`2,155` rows). Storing freight once per order on the lowest `ProductID` line (`0` on remaining lines) keeps `SUM(OrderFreight)` strictly additive (`64,942.69` = `64,942.69`, diff `0.00`) within a single fact table. *Rejected:* repeating header freight on every detail line (inflating sums) or splitting order metrics across two separate fact tables. |
| **Controlled full-load strategy instead of incremental CDC** | Northwind is a static, lightweight (`2,155` line rows) OData sample dataset with no change-tracking watermarks or CDC endpoints; full-load staging overwrite plus transactional promotion delivers deterministic idempotency with minimal operational complexity. *Rejected:* building custom watermark state tracking or synthetic diffing without source CDC support. |
| **Recreated Type 1 dimensions instead of SCD Type 2** | Matches the static Northwind source where historical attribute-versioning metadata (`ValidFrom`/`ValidTo`) does not exist, keeping `analytics.usp_refresh_analytical_model` concise and deterministic. *Rejected:* implementing SCD Type 2 effective-dating pipelines for attributes that never change in the source dataset. |

## Why Staging?

In an earlier iteration, active source tables (`dbo.*`) were truncated prior to external ingestion. If the public OData API dropped the connection, timed out, or failed mid-extraction, the active tables could be left empty or only partially populated - breaking downstream analytical queries and dimensional refreshes until the next successful run.

To eliminate this single point of failure, the pipeline implements a **Staging + Transactional Promotion (truncate-and-reload in a single transaction)** pattern:

1. **Fault Isolation (`Notebook_1` -> `dbo.stg_*`):** The PySpark Notebook extracts all eight OData entities and writes them strictly to dedicated staging tables (`dbo.stg_*`). Any API timeout, network drop, or schema issue fails cleanly inside the staging layer without touching active production tables.
2. **Pre-Promotion Integrity:** Active `dbo.*` tables remain intact, complete, and queryable throughout the entire extraction phase.
3. **Transactional Promotion (`dbo.usp_promote_northwind_staging`):** Once extraction succeeds, a T-SQL stored procedure validates the staged payload, truncates the active tables, and inserts the staged records inside a single database transaction. If any error occurs during promotion, the transaction rolls back automatically, preserving the last known good dataset.

## Microsoft Fabric Components

| Component | Name | Purpose |
|---|---|---|
| Notebook (PySpark) | `Notebook_1` | Python/PySpark script extracting OData and writing to staging tables |
| Warehouse | `NorthwindWarehouse` | Stores staging tables, active source tables, dimensional tables, stored procedures, quality results, and pipeline logs |
| Data Factory Pipeline | `pl_northwind_full_load` | Orchestrates Notebook, T-SQL promotion, and validation |
| Variable Library | `vl_northwind_config` | Stores environment-specific configuration |
| Task Flow | `Northwind Orchestration Flow` | Documents logical dependencies between Development workspace items |
| Deployment Pipeline | `Northwind Orchestration Deployment` | Promotes selected changes from Development to Test |
| GitHub repository | `fabric-northwind-orchestration` | Stores version-controlled Fabric item definitions, CI workflows, tests, and documentation |

## Source Data

The project uses the public Northwind OData service:

```text
https://services.odata.org/v4/northwind/northwind.svc/
```

Ingested tables: `Categories`, `Customers`, `Employees`, `Order_Details`, `Orders`, `Products`, `Shippers`, `Suppliers`. OData navigation columns and unnecessary binary columns are removed before loading into the staging layer.

## Orchestration Flow

Success path:

```text
Ingest Northwind to Staging (Notebook_1)
-> Promote Staging to Active Layer (dbo.usp_promote_northwind_staging)
-> Refresh Analytical Model
-> Validate Data Quality
-> Log Pipeline Success
```

### Failure handling

The pipeline implements explicit failure paths for all operational stages:

- **Ingestion / promotion failure path:**
  ```text
  Ingest Northwind to Staging / Promote Staging
  -> Log Pipeline Failure
  -> Terminate Pipeline as Failed
  ```
- **Analytical-model refresh failure path:**
  ```text
  Refresh Analytical Model
  -> Log Analytical Model Failure
  -> Terminate Model Refresh as Failed
  ```
- **Data quality failure path:**
  ```text
  Validate Data Quality (T-SQL exception on check failure)
  -> Log Pipeline Failure
  -> Terminate Pipeline as Failed
  ```

Error information is recorded in `dbo.PipelineRunLog` before termination, while staging preserves active `dbo.*` tables if extraction fails.

## Full-Load Strategy

1. `Notebook_1` overwrites the eight staging tables (`dbo.stg_*`) with freshly extracted OData records.
2. Once ingestion completes successfully, `pl_northwind_full_load` executes `dbo.usp_promote_northwind_staging`.
3. Inside a single explicit transaction, the procedure validates the staged tables, truncates the eight active source tables, and promotes the staged data into `dbo.Order_Details`, `dbo.Orders`, `dbo.Products`, `dbo.Categories`, `dbo.Customers`, `dbo.Employees`, `dbo.Shippers`, and `dbo.Suppliers`.

Repeated successful runs rebuild the active source layer with stable row counts, no duplicates, and no partial loads exposed to downstream consumers.

## Warehouse Design

The project uses an intentional `dbo` (staging + active source) and `analytics` (dimensional model) schema separation tailored for this Warehouse-focused orchestration solution rather than Bronze/Silver/Gold lakehouse schemas:

- **Staging tables (`dbo.stg_*`):** `stg_Categories`, `stg_Customers`, `stg_Employees`, `stg_Order_Details`, `stg_Orders`, `stg_Products`, `stg_Shippers`, `stg_Suppliers`.
- **Active source tables (`dbo.*`):** `Categories`, `Customers`, `Employees`, `Order_Details`, `Orders`, `Products`, `Shippers`, `Suppliers`.
- **Analytical dimensions (`analytics.*`):** `DimCategory`, `DimCustomer`, `DimDate`, `DimEmployee`, `DimProduct`, `DimShipper`, `DimSupplier`.
- **Analytical fact (`analytics.*`):** `FactSales`.

## Dimensional Model

### FactSales grain

- **Grain:** One order-product line (`OrderKey + ProductKey`).
- **Validated count:** `2,155` source rows and `2,155` fact rows.

### Date dimension

`analytics.DimDate` is generated as a continuous calendar from the minimum and maximum source dates found across `Orders.OrderDate`, `Orders.RequiredDate`, and `Orders.ShippedDate`:

- **Validated date range:** `1996-07-04` to `1998-06-11` (`708` calendar rows).
- **Fact date roles:** `OrderDateKey` (required), `RequiredDateKey` (required), `ShippedDateKey` (nullable for unshipped orders).

### Product relationships

`analytics.DimProduct` references `analytics.DimCategory` (`CategoryKey`) and `analytics.DimSupplier` (`SupplierKey`), validated with zero missing references.

### Sales measures and freight allocation

`analytics.FactSales` stores `Quantity`, `UnitPrice`, `DiscountRate`, gross sales (`Quantity * UnitPrice`), net sales (`Quantity * UnitPrice * (1 - DiscountRate)`), and `OrderFreight`.

Source freight exists at order grain (`830` orders), while `FactSales` uses line grain (`2,155` rows). To preserve an additive `SUM(OrderFreight)`, the analytical refresh assigns order freight to the line with the lowest `ProductID` and sets remaining lines of that order to `0`:

```text
Source freight: 64,942.69
FactSales freight: 64,942.69
Difference: 0.00
Orders with invalid freight allocation: 0
```

## Stored Procedures

| Procedure | Purpose |
|---|---|
| `dbo.usp_promote_northwind_staging` | Validates staging data, truncates active tables, and inserts staged records inside one transaction |
| `analytics.usp_refresh_analytical_model` | Rebuilds `DimDate`, analytical dimensions, and `FactSales` with in-transaction key, RI, and reconciliation controls |
| `dbo.usp_validate_northwind_data_quality` | Executes and logs the 11 post-refresh checks into `dbo.DataQualityRunLog` |
| `dbo.usp_log_northwind_pipeline_success` | Records successful pipeline executions |
| `dbo.usp_log_northwind_pipeline_failure` | Records failed pipeline executions and error details |

## Analytical Refresh Controls

`analytics.usp_refresh_analytical_model` executes inside a database transaction and validates key uniqueness, fact-table grain, dimensional RI, date relationships, source date chronology, sales calculations, source-to-fact row reconciliation, and order-level freight allocation before committing (rolling back and rethrowing on any failure).

## Data Quality Framework

Post-refresh check results are written to `dbo.DataQualityRunLog`. Each successful run records **11 logged checks (8 static row-count checks, 3 date-integrity checks)**, complementing the in-transaction key, RI, and reconciliation controls enforced inside `analytics.usp_refresh_analytical_model`:

| Check | Category | Expected value |
|---|---|---:|
| `DimCategory row count` | Row count | 8 |
| `DimCustomer row count` | Row count | 91 |
| `DimDate row count` | Row count (dynamic range) | 708 (validated snapshot) |
| `DimEmployee row count` | Row count | 9 |
| `DimProduct row count` | Row count | 77 |
| `DimShipper row count` | Row count | 3 |
| `DimSupplier row count` | Row count | 29 |
| `FactSales row count` | Row count | 2,155 |
| `Missing required fact date keys` | Date integrity | 0 |
| `Invalid fact date relationships` | Date integrity | 0 |
| `Invalid source date chronology` | Date integrity | 0 |

If any logged check fails, the result is written to `DataQualityRunLog`, the procedure raises a T-SQL exception, the pipeline routes to its DQ failure branch (`PipelineRunLog`), and the execution is marked as failed.

## Pipeline Monitoring

Operational history is persisted in `dbo.PipelineRunLog` (`run_id`, pipeline name, `environment_name`, start/end timestamps, `RunStatus`, `ErrorMessage`, log timestamp). Both successful and failed executions are retained as audit evidence that failure branches and validation controls operated as designed.

## Environment Configuration & Environments

The Variable Library exposes `vl_northwind_config.environment_name`, resolved dynamically in the pipeline via `@pipeline().libraryVariables.vl_northwind_config_environment_name`:

| Stage | Workspace | Active Variable Set Value |
|---|---|---|
| Development | `Fabric Northwind Orchestration` | `Development` (Default) |
| Test | `Fabric Northwind Orchestration Test` | `Test` |

Deployment Pipeline (`Northwind Orchestration Deployment`) provisions `Development -> Test` (no Production stage provisioned).

### Warehouse schema compatibility (Deployment Incident)

During hardening, Deployment Pipeline detected schema drift in `analytics.DimDate` in Test, and generated `ALTER COLUMN` statements failed. The Test `DimDate` table was rebuilt via a controlled migration preserving all 708 rows (`1996-07-04` to `1998-06-11`), aligning column types/nullability, validating `DateKey` uniqueness and `IsWeekend`, and dropping the temporary backup table. Subsequent selective deployment of `NorthwindWarehouse` succeeded.

## Scheduling & Task Flow

- **Schedule (Development):** Daily at `06:00 AM` (`Warsaw` time zone; verify UTC offset after daylight-saving transitions), with failure notifications enabled.
- **Task Flow:** The Development workspace Task Flow (`Develop -> General -> Get data -> Store`) documents the logical dependency chain `vl_northwind_config -> pl_northwind_full_load -> Notebook_1 -> NorthwindWarehouse` without executing physical data movement.

## Validated Results

### Source tables

| Source table | Records | Null keys | Duplicate keys |
|---|---:|---:|---:|
| Categories | 8 | 0 | 0 |
| Customers | 91 | 0 | 0 |
| Employees | 9 | 0 | 0 |
| Order_Details (`OrderID + ProductID`) | 2,155 | 0 | 0 |
| Orders | 830 | 0 | 0 |
| Products | 77 | 0 | 0 |
| Shippers | 3 | 0 | 0 |
| Suppliers | 29 | 0 | 0 |

### Analytical tables

| Analytical table | Records |
|---|---:|
| `DimCategory` | 8 |
| `DimCustomer` | 91 |
| `DimDate` | 708 |
| `DimEmployee` | 9 |
| `DimProduct` | 77 |
| `DimShipper` | 3 |
| `DimSupplier` | 29 |
| `FactSales` | 2,155 |

### Business values

| Metric | Validated value |
|---|---:|
| Distinct orders | 830 |
| Distinct products in `FactSales` | 77 |
| `FactSales` grain rows | 2,155 |
| Total gross sales | 1,354,458.59 |
| Total net sales | 1,265,792.93 |
| Total quantity | 51,317 |
| Source freight | 64,942.69 |
| `FactSales` freight | 64,942.69 |
| Freight difference | 0.00 |
| Orders with invalid freight allocation | 0 |

> **Precision Note:** Net sales (`1,265,792.93`) may vary slightly across Northwind implementations (e.g., `~1,265,793.04` in some classic SQL Server references), likely due to floating-point vs. fixed-decimal rounding differences on unit prices or discount rates during OData extraction and type conversion (unverified).

### Date validation

| Metric | Validated value |
|---|---|
| Minimum date | 1996-07-04 |
| Maximum date | 1998-06-11 |
| Continuous date rows / Expected | 708 / 708 |
| Weekend rows | 202 |

## Validated Test Execution

The final Test pipeline execution completed with all activities succeeding (`Ingest Northwind to Staging`, `Promote Staging to Active Layer`, `Refresh Analytical Model`, `Validate Data Quality`, `Log Pipeline Success`), recorded in `dbo.PipelineRunLog` as `RunStatus = Succeeded`, `EnvironmentName = Test`, `ErrorMessage = NULL`, and all 11 logged quality checks `Passed`.

## CI/CD

- **Automated Continuous Integration (`.github/workflows/ci.yml`):** Triggers on every `push`, installs `requirements-dev.txt`, and executes **`Pytest`** (`tests/`) plus **`Ruff`** (`pyproject.toml`) to prevent regressions before promotion.
- **GitHub Integration:** Versions `Notebook_1`, `NorthwindWarehouse` (`.sqlproj`, schemas, tables, stored procedures), `pl_northwind_full_load`, and `vl_northwind_config` (including hardened refresh commit `2c66f97`).
- **Deployment Pipeline (`Development -> Test`):** Manual promotion gate after green CI on `main`; Notebook target Warehouses, procedure connections, and Variable Library value sets must be verified per environment before running.

## Security and Operational Practices

- Anonymous auth is used solely for the public Northwind OData endpoint; no credentials, tokens, or private connection strings are stored in Git.
- Development and Test use isolated Warehouse items with workspace access restricted to the project administrator.
- Environment configuration is centralized in `vl_northwind_config`, and operational runs (including historical failures) are logged in `dbo.PipelineRunLog`.

## Reproduction Guide

1. Provision the Development workspace, connect to GitHub (`main`), and synchronize the four Fabric item folders.
2. Verify `NorthwindWarehouse` (`dbo.stg_*` and `dbo.usp_promote_northwind_staging`), `Notebook_1` staging target, `pl_northwind_full_load` connections, and the `Development` Variable Library set.
3. Run the Development pipeline and verify source counts, key/RI controls, 11 logged DQ checks, `PipelineRunLog`, and sales/freight reconciliation.
4. Configure scheduling and notifications.
5. Provision the Test workspace, activate the `Test` Variable Library set, confirm green GitHub Actions CI (`Pytest` + `Ruff`) on `main`, and promote reviewed items via `Northwind Orchestration Deployment`.
6. Re-verify environment-specific Notebook/procedure connections in Test, run the Test pipeline, and confirm `PipelineRunLog` and `DataQualityRunLog`.

## Known Limitations

- **Full-load strategy:** Uses staging plus truncate-and-reload transactional promotion rather than incremental CDC (Northwind is a static demonstration dataset).
- **Arbitrary product/category freight attribution:** Allocating order freight to the lowest `ProductID` line guarantees accurate `SUM(OrderFreight)` at the order and overall totals (`64,942.69`), but slicing freight by product or category reflects an arbitrary tie-breaker rather than a weight- or revenue-proportional allocation.
- **Static row-count expectations:** 8 of the 11 logged DQ checks assert fixed dimension/fact row counts tied to the validated Northwind snapshot.
- **Preview Warehouse deployment:** Schema comparison and `ALTER COLUMN` generation in Deployment Pipelines use preview functionality; target schema drift can require manual migration before deployment.
- **Environment-specific bindings:** Notebook target Warehouses and stored-procedure connections require manual verification after deployment.
- **Scope exclusions:** Production is not provisioned, dimensions are Type 1 (no SCD Type 2 history), and no Power BI report/Fabric App is included.
- **Trial capacity:** Fabric Trial workspaces expire unless assigned to eligible capacity; historical test failures remain in `PipelineRunLog` by design.

## Repository Structure

```text
fabric-northwind-orchestration/
|-- .github/
|   +-- workflows/
|       +-- ci.yml
|-- NorthwindWarehouse.Warehouse/
|   |-- analytics/
|   |   |-- StoredProcedures/
|   |   +-- Tables/
|   |-- dbo/
|   |   |-- StoredProcedures/
|   |   +-- Tables/
|   +-- NorthwindWarehouse.sqlproj
|-- Notebook_1.Notebook/
|-- pl_northwind_full_load.DataPipeline/
|-- vl_northwind_config.VariableLibrary/
|-- tests/
|-- deployment-pipeline.png
|-- workspace-overview.png
|-- LICENSE
|-- README.md
|-- pyproject.toml
+-- requirements-dev.txt
```

## Key Skills Demonstrated

- Microsoft Fabric Data Factory, Warehouse, PySpark Notebooks, Variable Library, Task Flow
- Staging & Transactional Promotion (truncate-and-reload in a single T-SQL transaction)
- Dimensional modeling, continuous `DimDate`, fact grain control, deterministic freight allocation
- Source-to-fact reconciliation, in-transaction RI/key validation, logged DQ controls, operational monitoring
- CI/CD with GitHub Actions (`Pytest`, `Ruff`, `pyproject.toml`), SQL project versioning, Fabric Deployment Pipelines (`Dev -> Test`), schema-drift remediation

## License

This project is licensed under the [MIT License](LICENSE).

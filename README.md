# UAE Digital & Islamic Banking Data Platform

![AWS Serverless](https://img.shields.io/badge/AWS-S3%20%7C%20Glue%20%7C%20Athena%20v3-FF9900?style=flat-square&logo=amazon-aws&logoColor=white)
![Apache Iceberg](https://img.shields.io/badge/Table%20Format-Apache%20Iceberg-1E88E5?style=flat-square)
![dbt Core](https://img.shields.io/badge/Transformation-dbt%20Core-FF694B?style=flat-square&logo=dbt&logoColor=white)
![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC?style=flat-square&logo=terraform&logoColor=white)
![CI/CD](https://img.shields.io/badge/CI%2FCD-GitHub%20Actions%20%2B%20SQLFluff-2088FF?style=flat-square&logo=github-actions&logoColor=white)

An end-to-end, serverless **Banking Lakehouse** engineered for the **UAE financial sector** (Retail, SME, Sharia-compliant Islamic Banking, and Crypto wallets). Built with **Terraform**, **AWS Glue**, **Amazon Athena Engine v3 (Trino)**, **Apache Iceberg**, and **dbt Core**, combining **Medallion Architecture** with **Data Mesh Data Products**, **SCD Type 2 regulatory auditability**, **Model Contracts**, and a deterministic **AI Context Layer** for Text-to-SQL agents.

> **Looking to deploy and run this platform from scratch?** Follow the complete step-by-step instructions in **[`docs/SETUP_AND_RUNBOOK.md`](docs/SETUP_AND_RUNBOOK.md)**.

---

## Table of Contents
1. [Business Context & Domain Requirements](#business-context--domain-requirements)
2. [System Architecture](#system-architecture)
3. [Medallion & Data Mesh Design](#medallion--data-mesh-design)
4. [Key Architectural Decisions & Engineering Trade-offs](#key-architectural-decisions--engineering-trade-offs)
5. [Verified Live AWS Results](#verified-live-aws-results)
6. [Repository Structure](#repository-structure)
7. [Quickstart Summary](#quickstart-summary)
8. [Roadmap](#roadmap)

---

## Business Context & Domain Requirements

Digital banks operating in the United Arab Emirates face strict operational and regulatory constraints that directly shape this platform's design:

- **Sharia vs. Conventional Book Segregation:** Islamic banking products (`ISLAMIC_MUDARABAH`, Ujrah fees) must be accounted for and reported separately from `CONVENTIONAL` and `CRYPTO` books.
- **Multi-Currency Normalization to AED:** Cross-currency transactions and balances (USD, EUR, GBP, SAR, AED) must be standardized to **AED** using daily FX rates with weekend/holiday fallback logic.
- **CBUAE AML & KYC Auditability:** Regulatory audits require full point-in-time historical tracking (**SCD Type 2**) of customer KYC status and AML risk tier changes, plus automated detection of smurfing patterns near the `50,000 AED` reporting threshold.
- **UAE Data Residency & FinOps:** Infrastructure is designed around serverless AWS services (no idle 24/7 clusters) targeting `me-central-1` (UAE) regional residency.

---

## System Architecture

```mermaid
flowchart LR
    subgraph IAC["Infrastructure as Code"]
        TF[Terraform<br/>S3, Glue Catalog, Glue Job,<br/>Athena Workgroup, IAM]
    end

    subgraph INGEST["Batch Ingestion (Day 1 & Day 2)"]
        PY[Synthetic Banking Generator<br/>Python + Faker]
        GLUE[AWS Glue PySpark Job<br/>Landing -> Bronze Parquet]
    end

    subgraph BRONZE["Bronze Layer (uae_bank_bronze)"]
        B1[(Immutable Parquet<br/>Partitioned by _batch_date<br/>customers_kyc, accounts,<br/>transactions, fx_rates)]
    end

    subgraph SILVER["Silver Layer (uae_bank_silver)"]
        S1[Staging Deduplication & Typing<br/>stg_customers_kyc, stg_accounts,<br/>stg_transactions, stg_fx_rates]
        S2[(SCD Type 2 Snapshots<br/>Apache Iceberg<br/>snp_customers_kyc, snp_accounts)]
        S3[(int_transactions_enriched<br/>Apache Iceberg Incremental MERGE<br/>FX to AED + AML Flags)]
    end

    subgraph GOLD["Gold Data Products — Apache Iceberg (uae_bank_gold)"]
        G1[(dp_customer_360<br/>Incremental MERGE + Contract)]
        G2[(dp_islamic_vs_conventional_kpis<br/>Book Segregation + Contract)]
        G3[(dp_aml_compliance_alerts<br/>Smurfing & High-Risk + Contract)]
    end

    subgraph GOV["Governance, Quality & AI Context"]
        AU[(uae_bank_audit<br/>65 dbt Tests as Audit Views)]
        AI[AI Context Layer<br/>semantic_catalog.json<br/>ai_system_context.md]
        CI[GitHub Actions CI/CD<br/>SQLFluff + Governance Guardrails]
    end

    subgraph EXP["Downstream Exposures"]
        C1[Executive BI Dashboard]
        C2[CBUAE AML Regulatory Feed]
        C3[Banking AI Text-to-SQL Agent]
    end

    PY --> GLUE --> B1 --> S1
    S1 --> S2
    S1 --> S3
    S2 --> G1
    S3 --> G1 & G2 & G3
    G1 & G2 & G3 --> AU
    G1 & G2 & G3 --> AI
    G2 --> C1
    G1 & G3 --> C2
    AI --> C3
```

---

## Medallion & Data Mesh Design

### 1. Ingestion & Bronze Layer (`uae_bank_bronze`)
- **Synthetic Core Banking Simulation:** Generates realistic multi-day batches (`day1` initial load + `day2` incremental batch containing 15 mutated KYC risk upgrades to `HIGH`, 30 new customers/accounts, ~2,500 new transactions, and intentional source anomalies such as duplicate records and missing IBANs).
- **AWS Glue PySpark ETL:** Converts landing data into compressed Parquet partitioned by `_batch_date` and injects technical audit metadata (`_ingested_at`, `_source_system`, `_source_file`).
- **Non-blocking Bronze Observability:** `dbt source freshness` monitors ingestion SLAs (`warn_after: 24h`, `error_after: 48h`). Known raw anomalies (10 duplicate customers, 20 duplicate transactions, 467 null IBANs) are configured as `severity: warn` so raw lineage is preserved and audited in `uae_bank_audit` without breaking ingestion.

### 2. Silver Layer (`uae_bank_silver`)
- **Deterministic Deduplication & Precision Typing (`stg_*`):** Uses window functions (`ROW_NUMBER()` ordered by `_batch_date`, `updated_at`, `_ingested_at`) to eliminate source duplicates, casts monetary values from `DOUBLE` to `DECIMAL(18, 2)` to eliminate floating-point drift, and validates UAE IBAN syntax (`^AE[0-9]{21}$`).
- **Incremental Apache Iceberg Enrichment (`int_transactions_enriched`):** Partitioned by `transaction_month` using `incremental_strategy='merge'`. Joins daily FX rates (with fallback to latest available rate for weekends/holidays) to compute `amount_aed`, flags orphan accounts/customers, and sets CBUAE high-value AML flags (`>= 50,000 AED`).
- **SCD Type 2 Snapshots (`snp_customers_kyc`, `snp_accounts`):** Stored as Apache Iceberg tables using `strategy='check'` on regulatory columns (`aml_risk_rating`, `kyc_status`, `segment`, `account_status`), automatically maintaining `dbt_valid_from` and `dbt_valid_to` audit windows.

### 3. Gold Data Products (`uae_bank_gold`)
Each Gold table is materialized as **Apache Iceberg**, tagged with Data Mesh metadata (`domain`, `owner`, `tier`, `sla_hours`), and protected by strict **dbt Model Contracts (`contract: {enforced: true}`)**:

| Data Product | Domain | Materialization | Purpose |
| :--- | :--- | :--- | :--- |
| **`dp_customer_360`** | Retail & Wealth | Iceberg Incremental `MERGE` (`on_schema_change='fail'`) | Single active customer view sourced from SCD2 (`dbt_valid_to IS NULL`), total balances in AED, Islamic/Crypto flags, and transaction activity. |
| **`dp_aml_compliance_alerts`** | Financial Crime / CBUAE | Iceberg Table | Automated detection of `SMURFING_SUSPECT` (>3 daily txns in 45k–55k AED) and `HIGH_RISK_LARGE_TXN` (`HIGH` risk customers with txns >= 100k AED). |
| **`dp_islamic_vs_conventional_kpis`** | Finance & Sharia | Iceberg Table | Daily segregated reporting of posted transaction counts, active customers, volume (AED), and fees/Ujrah across `ISLAMIC`, `CONVENTIONAL`, and `CRYPTO`. |

### 4. Banking-Grade Data Quality (`uae_bank_audit`)
A **65-test automated suite** combining `dbt_utils`, `dbt_expectations`, custom generic tests, and cross-layer singular SQL assertions:
- **Custom Reusable Generic Test (`valid_uae_iban`):** Validates official UAE IBAN structure (`^AE[0-9]{21}$`) across any model column.
- **Zero Financial Leakage (`assert_silver_gold_volume_reconciliation.sql`):** Proves exact `0.00 AED` difference between Silver `POSTED` transactions and Gold segregated KPIs.
- **SCD Type 2 Integrity (`assert_scd2_no_overlapping_windows.sql`):** Uses `LEAD()` window checks to guarantee every customer has strictly 1 active version and zero overlapping date ranges.
- **Incremental Completeness (`assert_gold_customer_360_covers_active_kyc.sql`):** Full outer join verifying the incremental Iceberg `MERGE` never drops or orphans any active KYC customer.

### 5. Deterministic AI Context Layer (`ai_context/`)
To prevent LLM Text-to-SQL hallucinations and unauthorized access to uncleaned Bronze PII, `scripts/build_ai_context.py` parses dbt's compiled `manifest.json` + `catalog.json` to emit:
- **`ai_context/semantic_catalog.json`**: Machine-readable schema for MCP servers, Amazon Bedrock, or RAG pipelines.
- **`ai_context/ai_system_context.md`**: Ready-to-inject system prompt containing Trino/Athena SQL guardrails, exact Athena data types, primary keys, lineage, and allowed enum values inferred directly from `accepted_values` tests.
- **`scripts/validate_ai_context.py`**: CI governance check ensuring only contracted `uae_bank_gold` Data Products are exposed to AI consumers.

---

## Key Architectural Decisions & Engineering Trade-offs

| Decision | Problem Solved | Engineering Rationale |
| :--- | :--- | :--- |
| **Apache Iceberg on S3 + Athena v3** | Traditional Hive/Parquet tables on S3 lack ACID updates, making `MERGE` and SCD Type 2 slow and fragile. | Iceberg enables true `MERGE INTO`, time travel, and atomic commits on serverless S3 at pennies per run. |
| **`+store_failures_as: view` in `uae_bank_audit`** | Athena v3 Iceberg tables store `timestamp(6)` (microseconds), which throws `NOT_SUPPORTED` when copied into Hive Parquet audit tables (`timestamp(3)`). | Storing test failure audits as **views** resolves the precision mismatch natively and eliminates orphan Parquet files in S3. |
| **`strategy='check'` for SCD2 Snapshots** | Source batches often bump `updated_at` timestamps without real KYC attribute changes. | Checking business columns (`aml_risk_rating`, `kyc_status`, `segment`) prevents noisy false history versions. |
| **`on_schema_change='fail'` on Incremental Contracts** | Default `ignore` silently drops new columns and violates downstream contracts. | Enforces explicit schema review before breaking BI dashboards or CBUAE compliance feeds. |
| **Serverless FinOps Architecture** | Always-on MPP clusters (Redshift/EMR) inflate idle costs in dev/portfolio setups. | S3 + Glue + Athena Engine v3 pay strictly per query/job execution (~$0 idle cost). |

---

## Verified Live AWS Results

Metrics recorded from live end-to-end execution across Day 1 + Day 2 batches in AWS:

| Metric | Verified Output |
| :--- | :--- |
| **dbt DAG Resources** | `8` models · `2` SCD2 snapshots · `4` sources · `3` downstream exposures |
| **Data Quality Suite** | **`65` tests executed → `62 PASS`, `3 expected Bronze WARNs`, `0 ERROR`** |
| **Silver-to-Gold Reconciliation** | **`0.00 AED` variance** |
| **Gold Book Segregation (`dp_islamic_vs_conventional_kpis`)** | `CONVENTIONAL`: 10,726 txns (`24,761,058.30 AED`) · `ISLAMIC`: 5,262 txns (`12,140,572.34 AED`) · `CRYPTO`: 5,469 txns (`11,630,259.34 AED`) |
| **CI/CD Quality Gates** | `SQLFluff` (Athena dialect) **0 errors** · `validate_ai_context.py` **PASS** |

---

## Repository Structure

```text
uae-banking-data-platform/
├── .github/
│   └── workflows/
│       └── ci.yml                       # GitHub Actions: SQLFluff + AI Governance + Manual AWS dbt Build
├── ai_context/                          # Auto-generated semantic layer for AI Text-to-SQL agents
│   ├── ai_system_context.md
│   └── semantic_catalog.json
├── docs/
│   └── SETUP_AND_RUNBOOK.md             # Full step-by-step deployment & operations guide
├── infra/ (or terraform/)               # Terraform IaC (S3, Glue DBs/Jobs, Athena Workgroup, IAM)
├── ingestion/
│   ├── generate_synthetic_data.py       # Multi-day synthetic UAE banking data generator (Day 1 / Day 2)
│   └── glue_landing_to_bronze.py        # AWS Glue PySpark ETL job (Landing -> Bronze Parquet)
├── dbt_banking/
│   ├── .sqlfluff                        # Athena dialect SQL linter configuration
│   ├── dbt_project.yml                  # Medallion schemas, Iceberg defaults, audit view config
│   ├── packages.yml                     # dbt_utils & dbt_expectations
│   ├── profiles.yml.example             # Safe dbt Athena connection template
│   ├── models/
│   │   ├── bronze/sources.yml           # Source freshness & non-blocking raw quality monitors
│   │   ├── silver/                      # Deduplicated staging + Iceberg incremental enriched model
│   │   └── gold/                        # 3 contracted Iceberg Data Products + exposures.yml
│   ├── snapshots/                       # SCD Type 2 Iceberg snapshots (KYC & Accounts)
│   └── tests/                           # Custom UAE IBAN generic test + 3 singular assertions
└── scripts/
    ├── build_ai_context.py              # Deterministic manifest.json + catalog.json -> AI Context
    └── validate_ai_context.py           # CI guardrail blocking Bronze leakage & missing contracts
```

*(Note: verify your Terraform folder name matches `terraform/` or `infra/` in the tree above before committing.)*

---

## Quickstart Summary

> For full AWS IAM, Terraform, Glue Job, and troubleshooting steps, see **[`docs/SETUP_AND_RUNBOOK.md`](docs/SETUP_AND_RUNBOOK.md)**.

```bash
# 1. Setup virtual environment & install dependencies
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install dbt-core dbt-athena-community boto3 pandas faker sqlfluff

# 2. Configure dbt profile from template
cp dbt_banking/profiles.yml.example dbt_banking/profiles.yml
# Edit dbt_banking/profiles.yml with your Terraform S3 bucket & Athena Workgroup

# 3. Execute full Medallion pipeline, SCD2 snapshots, 65 tests & lineage docs
cd dbt_banking
dbt deps --profiles-dir .
dbt source freshness --profiles-dir .
dbt run --select silver --profiles-dir .
dbt snapshot --profiles-dir .
dbt run --select gold --profiles-dir .
dbt test --profiles-dir .
dbt docs generate --profiles-dir .

# 4. Build & verify AI Context Layer + SQL linting
cd ..
python scripts/build_ai_context.py
python scripts/validate_ai_context.py
sqlfluff lint dbt_banking/models dbt_banking/tests
```

---

## Roadmap

- [x] **v1.0.0 — Core Serverless Lakehouse & Governance**
  - Terraform IaC, Synthetic Ingestion + AWS Glue PySpark ETL, Medallion + Apache Iceberg, SCD Type 2 Snapshots, Contracted Gold Data Products, 65-test Data Quality Suite, Deterministic AI Context Layer, GitHub Actions CI/CD.
- [ ] **v1.1.0 — Executive & AML Interactive Dashboards** *(Next)*
  - Streamlit + Plotly live dashboards connected to `uae_bank_gold` via AWS Athena (Book Segregation, Customer 360, AML Alert Monitor).
- [ ] **v1.2.0 — Governed Banking AI Text-to-SQL Agent** *(Next)*
  - LLM-powered analyst consuming `ai_context/` with `sqlglot` AST guardrails enforcing read-only Gold-only SQL execution.
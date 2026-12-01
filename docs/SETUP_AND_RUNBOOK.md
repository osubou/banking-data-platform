# Deployment & Operations Runbook (`SETUP_AND_RUNBOOK.md`)

Complete step-by-step guide to provision the AWS serverless infrastructure, ingest Day 1 & Day 2 banking batches, execute the dbt Medallion + Apache Iceberg pipeline, regenerate the AI Context Layer, configure CI/CD, and tear down resources cleanly.

---

## 1. Prerequisites

Ensure the following tools are installed locally:

| Tool | Recommended Version | Purpose |
| :--- | :--- | :--- |
| **Python** | `3.11+` | Synthetic ingestion, dbt Core, AI Context scripts, SQLFluff |
| **AWS CLI v2** | Latest | AWS authentication, Glue Job triggers, Athena verification |
| **Terraform** | `1.6+` | Infrastructure as Code provisioning |
| **Git** | Latest | Version control & GitHub Actions |

Verify your AWS CLI identity before starting:

```bash
aws sts get-caller-identity
```

---

## 2. Clone Repository & Python Environment

```bash
git clone [https://github.com/](https://github.com/)<YOUR_GITHUB_USER>/uae-banking-data-platform.git
cd uae-banking-data-platform

python -m venv .venv
```

Activate the virtual environment:
- **Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`
- **Linux / macOS:** `source .venv/bin/activate`

Install dependencies:

```bash
pip install --upgrade pip
pip install dbt-core dbt-athena-community boto3 pandas faker pyarrow sqlfluff
```

---

## 3. Provision AWS Infrastructure with Terraform

Navigate to your Terraform directory (`terraform/` or `infra/`), initialize, review the plan, and apply:

```bash
cd terraform  # adjust if your folder is named infra/
terraform init
terraform plan
terraform apply
```

Take note of the Terraform outputs (you will need them in the next steps):
- **Data Lake S3 Bucket:** e.g. `uae-bank-dp-dev-xxxxxxxx`
- **Glue Job Name:** e.g. `uae-bank-dp-dev-landing-to-bronze`
- **Athena Workgroup:** e.g. `uae-bank-dp-dev-wg`
- **Glue Databases created:** `uae_bank_bronze`, `uae_bank_silver`, `uae_bank_gold`, `uae_bank_audit`

Return to the repository root:

```bash
cd ..
```

---

## 4. Configure dbt Connection (`profiles.yml`)

Copy the provided template and fill in your Terraform S3 bucket, workgroup, and AWS region:

```bash
cp dbt_banking/profiles.yml.example dbt_banking/profiles.yml
```

Edit `dbt_banking/profiles.yml`:

```yaml
uae_banking_analytics:
  target: dev
  outputs:
    dev:
      type: athena
      s3_staging_dir: s3://<YOUR_BUCKET_NAME>/athena-results/
      s3_data_dir: s3://<YOUR_BUCKET_NAME>/dbt-tables/
      s3_data_naming: schema_table
      region_name: <YOUR_AWS_REGION> # e.g. me-central-1
      schema: uae_bank_silver
      database: awsdatacatalog
      work_group: uae-bank-dp-dev-wg
      threads: 4
      num_retries: 2
```

Install dbt packages (`dbt_utils`, `dbt_expectations`) and validate the connection:

```bash
cd dbt_banking
dbt deps --profiles-dir .
dbt debug --profiles-dir .
cd ..
```

---

## 5. Run Day 1 Ingestion (Initial Load -> Bronze)

### 5.1 Generate Day 1 synthetic data to S3 `landing/`
```bash
python ingestion/generate_synthetic_data.py \
  --bucket <YOUR_BUCKET_NAME> \
  --batch-date 2026-11-28 \
  --mode day1
```

### 5.2 Execute AWS Glue PySpark Job (`landing/` -> `bronze/`)
```bash
aws glue start-job-run \
  --job-name uae-bank-dp-dev-landing-to-bronze \
  --arguments '{"--BATCH_DATE":"2026-11-28"}'
```

Wait until the Glue Job state reaches `SUCCEEDED`, then verify Bronze freshness and initial dbt build:

```bash
cd dbt_banking
dbt source freshness --profiles-dir .
dbt run --select silver --profiles-dir .
dbt snapshot --profiles-dir .
dbt test --select silver --profiles-dir .
cd ..
```

---

## 6. Run Day 2 Ingestion (Incremental MERGE & SCD Type 2 History)

Day 2 injects **15 KYC risk upgrades** (`HIGH` / `ENHANCED_DUE_DILIGENCE`), **30 new customers/accounts**, and **~2,500 new transactions** to prove Iceberg `MERGE` and SCD2 version closing end-to-end.

### 6.1 Upload Day 2 & trigger Glue Job
```bash
python ingestion/generate_synthetic_data.py \
  --bucket <YOUR_BUCKET_NAME> \
  --batch-date 2026-11-29 \
  --mode day2

aws glue start-job-run \
  --job-name uae-bank-dp-dev-landing-to-bronze \
  --arguments '{"--BATCH_DATE":"2026-11-29"}'
```

### 6.2 Run full Medallion pipeline, SCD2 update & Gold Iceberg Data Products
Once the Glue Job finishes (`SUCCEEDED`):

```bash
cd dbt_banking
dbt run --select silver --profiles-dir .
dbt snapshot --profiles-dir .
dbt run --select gold --profiles-dir .
dbt test --profiles-dir .
```

**Expected `dbt test` outcome:**
- **`ERROR=0`** across all 65 tests (62 `PASS` + 3 expected `WARN` in Bronze capturing injected raw duplicates and missing IBANs).

### 6.3 Optional SQL Verification in AWS Athena

Verify SCD Type 2 closed historical versions (`dbt_valid_to IS NOT NULL`):
```sql
SELECT
    count(*) AS total_rows,
    count_if(dbt_valid_to IS NULL) AS active_customers,
    count_if(dbt_valid_to IS NOT NULL) AS historical_versions
FROM uae_bank_silver.snp_customers_kyc;
```

Verify Sharia/Conventional/Crypto book segregation in Gold:
```sql
SELECT
    banking_book,
    count(*) AS report_days,
    sum(posted_txn_count) AS posted_txns,
    sum(total_volume_aed) AS total_volume_aed
FROM uae_bank_gold.dp_islamic_vs_conventional_kpis
GROUP BY banking_book
ORDER BY banking_book;
```

---

## 7. Generate Lineage Docs & Deterministic AI Context Layer

From `dbt_banking/`:

```bash
# 1. Compile manifest.json and query Glue Catalog for real Athena types (catalog.json)
dbt docs generate --profiles-dir .

# 2. Rebuild semantic_catalog.json and ai_system_context.md in ../ai_context/
cd ..
python scripts/build_ai_context.py

# 3. Validate AI Governance guardrails
python scripts/validate_ai_context.py
```

To inspect the interactive DAG (Sources → Silver → SCD2 → Gold Iceberg → Exposures) locally:

```bash
cd dbt_banking
dbt docs serve --profiles-dir . --port 8080
```

---

## 8. Local CI Quality Checks & GitHub Actions Setup

Run the exact same checks executed on every Pull Request:

```bash
python -m py_compile scripts/build_ai_context.py scripts/validate_ai_context.py
python scripts/validate_ai_context.py
sqlfluff lint dbt_banking/models dbt_banking/tests
```

### Enabling Manual AWS Builds in GitHub Actions (`workflow_dispatch`)
The `quality-and-governance` job runs automatically on every push/PR with zero AWS credentials required. To also run `dbt-athena-build` manually from the **Actions** tab, add the following in **GitHub Repository → Settings → Secrets and variables → Actions**:

- **Repository Secrets:**
  - `AWS_ACCESS_KEY_ID`
  - `AWS_SECRET_ACCESS_KEY`
- **Repository Variables:**
  - `AWS_REGION` (e.g. `me-central-1`)

---

## 9. FinOps & Clean Teardown ($0 Monthly Cost)

Because this stack is 100% serverless (S3 + Glue + Athena), idle compute cost is **$0**. When you no longer need the cloud environment, empty the S3 bucket and destroy all resources via Terraform:

```bash
# 1. Empty the Data Lake bucket (required before Terraform can delete a non-empty bucket)
aws s3 rm s3://<YOUR_BUCKET_NAME> --recursive

# 2. Destroy all provisioned AWS resources
cd terraform
terraform destroy
```
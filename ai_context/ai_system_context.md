# UAE Banking Data Platform — AI System Context (Gold Layer)

- **Generated (UTC):** `2026-12-01T21:15:21+00:00`
- **SQL Dialect:** AWS Athena Engine v3 (Trino SQL)
- **Source of Truth:** Auto-generated from `dbt` `manifest.json` + `catalog.json`.

## Governance & SQL Guardrails
- Query ONLY certified Gold Data Products in schema uae_bank_gold.
- NEVER query uae_bank_bronze directly (contains raw duplicates and uncleaned PII/IBANs).
- All monetary KPIs are normalized to AED (United Arab Emirates Dirham).
- Respect banking book segregation: ISLAMIC, CONVENTIONAL, and CRYPTO must not be silently merged without explicit user request.
- Use exact allowed_values listed on enum columns; never invent filter strings.

## Certified Gold Data Products

### `dp_aml_compliance_alerts`
- **Athena Table:** `"awsdatacatalog"."uae_bank_gold"."dp_aml_compliance_alerts"`
- **Storage / Mode:** `iceberg` | `table` | Contract Enforced: `True` | Tests: `5`
- **Grain / Unique Key:** `alert_id`
- **Upstream Sources:** `int_transactions_enriched`
- **Business Meaning:** Data Product Gold (Iceberg): alertas regulatorias de prevención de blanqueo (smurfing y movimientos altos de clientes HIGH risk).

| Column | Athena Type | Not Null | Allowed Values / Notes |
| :--- | :--- | :---: | :--- |
| `alert_id` | `string` | Yes | Identificador único determinista de la alerta AML. |
| `customer_id` | `string` | Yes | Cliente sobre el que se dispara la alerta. |
| `alert_date` | `date` | Yes | Fecha en la que se detectó el patrón sospechoso. |
| `alert_rule` | `string` | No | Allowed: `SMURFING_SUSPECT`, `HIGH_RISK_LARGE_TXN` — Regla AML disparada (SMURFING_SUSPECT o HIGH_RISK_LARGE_TXN). |
| `alert_severity` | `string` | No | Severidad asignada a la alerta (HIGH o CRITICAL). |
| `customer_aml_risk_rating` | `string` | No | Nivel de riesgo AML del cliente en el momento del análisis. |
| `triggered_txn_count` | `bigint` | No | Número de transacciones involucradas en la alerta. |
| `triggered_amount_aed` | `decimal(18,2)` | No | Importe agregado en AED que disparó la alerta. |

### `dp_customer_360`
- **Athena Table:** `"awsdatacatalog"."uae_bank_gold"."dp_customer_360"`
- **Storage / Mode:** `iceberg` | `incremental` | Contract Enforced: `True` | Tests: `6`
- **Grain / Unique Key:** `customer_id`
- **Upstream Sources:** `int_transactions_enriched, snp_customers_kyc, stg_accounts, stg_fx_rates`
- **Business Meaning:** Data Product Gold (Iceberg incremental MERGE): vista consolidada vigente por cliente con saldos en AED y actividad transaccional.

| Column | Athena Type | Not Null | Allowed Values / Notes |
| :--- | :--- | :---: | :--- |
| `customer_id` | `string` | Yes | Identificador único del cliente. |
| `full_name` | `string` | No | Nombre completo del cliente según último registro KYC vigente. |
| `emirate` | `string` | No | Emirato de residencia en EAU. |
| `segment` | `string` | No | Segmento comercial (RETAIL_MASS, RETAIL_AFFLUENT, PRIVATE_WEALTH, SME). |
| `aml_risk_rating` | `string` | Yes | Allowed: `LOW`, `MEDIUM`, `HIGH` — Clasificación de riesgo AML vigente (LOW, MEDIUM, HIGH). |
| `kyc_status` | `string` | No | Estado KYC vigente. |
| `total_accounts` | `bigint` | No | Número total de cuentas asociadas al cliente. |
| `total_balance_aed` | `decimal(18,2)` | Yes | Saldo consolidado de todas las cuentas convertido a AED. |
| `has_islamic_account` | `boolean` | No | Indica si el cliente opera con cuenta ISLAMIC_MUDARABAH. |
| `has_crypto_wallet` | `boolean` | No | Indica si el cliente tiene wallet cripto activa. |
| `posted_txn_count` | `bigint` | No | Total de transacciones POSTED del cliente. |
| `total_txn_volume_aed` | `decimal(18,2)` | No | Volumen acumulado de transacciones POSTED en AED. |
| `last_txn_date` | `date` | No | Fecha de la última transacción POSTED. |
| `last_ingested_at` | `timestamp` | No | Marca de agua incremental para el MERGE de Iceberg. |

### `dp_islamic_vs_conventional_kpis`
- **Athena Table:** `"awsdatacatalog"."uae_bank_gold"."dp_islamic_vs_conventional_kpis"`
- **Storage / Mode:** `iceberg` | `table` | Contract Enforced: `True` | Tests: `5`
- **Grain / Unique Key:** `report_date + banking_book`
- **Upstream Sources:** `int_transactions_enriched, stg_accounts`
- **Business Meaning:** Data Product Gold (Iceberg): segregación contable diaria de volumen y comisiones entre banca Islámica, Convencional y Cripto.

| Column | Athena Type | Not Null | Allowed Values / Notes |
| :--- | :--- | :---: | :--- |
| `report_date` | `date` | Yes | Fecha contable del reporte. |
| `banking_book` | `string` | Yes | Allowed: `ISLAMIC`, `CONVENTIONAL`, `CRYPTO` — Libro contable segregado (ISLAMIC, CONVENTIONAL, CRYPTO). |
| `posted_txn_count` | `bigint` | No | Número de transacciones contabilizadas (POSTED). |
| `active_customers` | `bigint` | No | Clientes distintos con actividad en esa fecha y libro. |
| `total_volume_aed` | `decimal(18,2)` | No | Volumen total transaccionado en AED. |
| `total_fees_aed` | `decimal(18,2)` | No | Total de comisiones / Ujrah en AED. |

## Downstream Consumers (Exposures)

- **UAE Banking AI Analyst (Text-to-SQL)** (`ml`, maturity: `medium`): consumes `dp_customer_360`, `dp_islamic_vs_conventional_kpis`, `dp_aml_compliance_alerts`. Agente de IA generativa autorizado únicamente para consultar los Data Products certificados de uae_bank_gold mediante el AI Context Layer generado desde dbt.
- **CBUAE AML & Smurfing Regulatory Feed** (`application`, maturity: `high`): consumes `dp_aml_compliance_alerts`, `dp_customer_360`. Extracción diaria para el equipo de Compliance y prevención de blanqueo (AML) con alertas de smurfing y transacciones de alto importe en clientes de riesgo.
- **Executive Book Segregation Dashboard (BI)** (`dashboard`, maturity: `high`): consumes `dp_islamic_vs_conventional_kpis`. Panel ejecutivo de dirección financiera que compara volumen en AED, ticket medio y actividad diaria de los libros ISLAMIC, CONVENTIONAL y CRYPTO.

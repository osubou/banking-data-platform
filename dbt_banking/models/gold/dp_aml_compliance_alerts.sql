{{
    config(
        materialized='table',
        table_type='iceberg',
        format='parquet',
        tags=['gold', 'data_product', 'aml_compliance']
    )
}}

with posted_txns as (
    select
        customer_id,
        transaction_date,
        amount_aed,
        customer_aml_risk_rating
    from {{ ref('int_transactions_enriched') }}
    where status = 'POSTED'
),

smurfing_alerts as (
    -- Regla 1: Más de 3 operaciones en un mismo día cerca del umbral regulatorio (45k - 55k AED)
    select
        concat('SMURFING_', customer_id, '_', cast(transaction_date as varchar)) as alert_id,
        customer_id,
        transaction_date as alert_date,
        'SMURFING_SUSPECT' as alert_rule,
        'HIGH' as alert_severity,
        max(customer_aml_risk_rating) as customer_aml_risk_rating,
        count(*) as triggered_txn_count,
        sum(amount_aed) as triggered_amount_aed
    from posted_txns
    where amount_aed between 45000 and 55000
    group by customer_id, transaction_date
    having count(*) > 3
),

high_risk_large_alerts as (
    -- Regla 2: Clientes con riesgo AML HIGH y operaciones >= 100,000 AED
    select
        concat('HIGHRISK_', customer_id, '_', cast(transaction_date as varchar)) as alert_id,
        customer_id,
        transaction_date as alert_date,
        'HIGH_RISK_LARGE_TXN' as alert_rule,
        'CRITICAL' as alert_severity,
        max(customer_aml_risk_rating) as customer_aml_risk_rating,
        count(*) as triggered_txn_count,
        sum(amount_aed) as triggered_amount_aed
    from posted_txns
    where
        customer_aml_risk_rating = 'HIGH'
        and amount_aed >= 100000
    group by customer_id, transaction_date
),

all_alerts as (
    select * from smurfing_alerts
    union all
    select * from high_risk_large_alerts
)

select
    cast(alert_id as varchar) as alert_id,
    cast(customer_id as varchar) as customer_id,
    cast(alert_date as date) as alert_date,
    cast(alert_rule as varchar) as alert_rule,
    cast(alert_severity as varchar) as alert_severity,
    cast(customer_aml_risk_rating as varchar) as customer_aml_risk_rating,
    cast(triggered_txn_count as bigint) as triggered_txn_count,
    cast(round(triggered_amount_aed, 2) as decimal(18, 2)) as triggered_amount_aed
from all_alerts

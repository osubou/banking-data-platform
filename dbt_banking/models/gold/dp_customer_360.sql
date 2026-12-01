{{
    config(
        materialized='incremental',
        table_type='iceberg',
        format='parquet',
        incremental_strategy='merge',
        unique_key='customer_id',
        on_schema_change='fail',
        tags=['gold', 'data_product', 'retail_wealth']
    )
}}

with current_customers as (
    -- Estado vigente del cliente desde el Snapshot SCD Type 2
    select
        customer_id,
        full_name,
        emirate,
        segment,
        aml_risk_rating,
        kyc_status,
        _ingested_at
    from {{ ref('snp_customers_kyc') }}
    where dbt_valid_to is null
),

latest_fx as (
    -- Último tipo de cambio disponible por divisa para valorar saldos en AED
    select
        base_currency,
        rate_to_aed
    from (
        select
            base_currency,
            rate_to_aed,
            row_number() over (
                partition by base_currency
                order by rate_date desc, updated_at desc
            ) as rn
        from {{ ref('stg_fx_rates') }}
    )
    where rn = 1
),

{% if is_incremental() %}
    changed_customers as (
    -- Flujo incremental: solo clientes con cambios recientes en KYC o nuevas transacciones
        select customer_id
        from current_customers
        where _ingested_at >= (select max(last_ingested_at) from {{ this }})

        union

        select distinct customer_id
        from {{ ref('int_transactions_enriched') }}
        where _ingested_at >= (select max(last_ingested_at) from {{ this }})
    ),
{% endif %}

account_summary as (
    select
        a.customer_id,
        count(*) as total_accounts,
        sum(
            a.current_balance * coalesce(
                case when a.currency = 'AED' then cast(1.000000 as decimal(18, 6)) end,
                fx.rate_to_aed,
                cast(1.000000 as decimal(18, 6))
            )
        ) as total_balance_aed,
        max(case when a.account_type = 'ISLAMIC_MUDARABAH' then 1 else 0 end) = 1 as has_islamic_account,
        max(case when a.account_type = 'CRYPTO_WALLET' then 1 else 0 end) = 1 as has_crypto_wallet
    from {{ ref('stg_accounts') }} as a
    left join latest_fx as fx
        on a.currency = fx.base_currency
    group by a.customer_id
),

txn_summary as (
    select
        customer_id,
        count(*) as posted_txn_count,
        sum(amount_aed) as total_txn_volume_aed,
        max(transaction_date) as last_txn_date,
        max(_ingested_at) as last_txn_ingested_at
    from {{ ref('int_transactions_enriched') }}
    where status = 'POSTED'
    group by customer_id
)

select
    cast(c.customer_id as varchar) as customer_id,
    cast(c.full_name as varchar) as full_name,
    cast(c.emirate as varchar) as emirate,
    cast(c.segment as varchar) as segment,
    cast(c.aml_risk_rating as varchar) as aml_risk_rating,
    cast(c.kyc_status as varchar) as kyc_status,
    cast(coalesce(a.total_accounts, 0) as bigint) as total_accounts,
    cast(round(coalesce(a.total_balance_aed, 0), 2) as decimal(18, 2)) as total_balance_aed,
    cast(coalesce(a.has_islamic_account, false) as boolean) as has_islamic_account,
    cast(coalesce(a.has_crypto_wallet, false) as boolean) as has_crypto_wallet,
    cast(coalesce(t.posted_txn_count, 0) as bigint) as posted_txn_count,
    cast(round(coalesce(t.total_txn_volume_aed, 0), 2) as decimal(18, 2)) as total_txn_volume_aed,
    cast(t.last_txn_date as date) as last_txn_date,
    cast(greatest(c._ingested_at, coalesce(t.last_txn_ingested_at, c._ingested_at)) as timestamp) as last_ingested_at
from current_customers as c
left join account_summary as a
    on c.customer_id = a.customer_id
left join txn_summary as t
    on c.customer_id = t.customer_id
{% if is_incremental() %}
    where c.customer_id in (select customer_id from changed_customers)
{% endif %}

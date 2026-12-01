{{
    config(
        materialized='incremental',
        table_type='iceberg',
        format='parquet',
        incremental_strategy='merge',
        unique_key='transaction_id',
        partitioned_by=['transaction_month'],
        tags=['silver', 'iceberg', 'aml']
    )
}}

with tx as (
    select *
    from {{ ref('stg_transactions') }}
    {% if is_incremental() %}
        where _ingested_at >= (
            select coalesce(max(_ingested_at), timestamp '1900-01-01 00:00:00')
            from {{ this }}
        )
    {% endif %}
),

fx_daily as (
    select
        rate_date,
        base_currency,
        rate_to_aed
    from (
        select
            rate_date,
            base_currency,
            rate_to_aed,
            row_number() over (
                partition by rate_date, base_currency
                order by updated_at desc
            ) as rn
        from {{ ref('stg_fx_rates') }}
    )
    where rn = 1
),

fx_latest as (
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

enriched as (
    select
        t.transaction_id,
        t.account_id,
        t.customer_id,
        t.transaction_type,
        t.channel,
        t.direction,
        t.status,
        t.merchant_category,
        t.currency,
        t.amount,
        t.fee_amount,
        t.gross_amount,
        coalesce(
            case when t.currency = 'AED' then cast(1.000000 as decimal(18, 6)) end,
            fx_d.rate_to_aed,
            fx_l.rate_to_aed
        ) as fx_rate_to_aed,
        cast(
            round(
                t.amount * coalesce(
                    case when t.currency = 'AED' then cast(1.000000 as decimal(18, 6)) end,
                    fx_d.rate_to_aed,
                    fx_l.rate_to_aed
                ),
                2
            ) as decimal(18, 2)
        ) as amount_aed,
        cast(
            round(
                t.fee_amount * coalesce(
                    case when t.currency = 'AED' then cast(1.000000 as decimal(18, 6)) end,
                    fx_d.rate_to_aed,
                    fx_l.rate_to_aed
                ),
                2
            ) as decimal(18, 2)
        ) as fee_amount_aed,
        (t.currency <> 'AED') as is_cross_currency,
        (a.account_id is null) as is_orphan_account,
        (c.customer_id is null) as is_orphan_customer,
        c.aml_risk_rating as customer_aml_risk_rating,
        c.emirate as customer_emirate,
        c.segment as customer_segment,
        t.transaction_ts,
        t.transaction_date,
        t.transaction_month,
        t._batch_date,
        t._ingested_at
    from tx as t
    left join fx_daily as fx_d
        on
            t.currency = fx_d.base_currency
            and t.transaction_date = fx_d.rate_date
    left join fx_latest as fx_l
        on t.currency = fx_l.base_currency
    left join {{ ref('stg_accounts') }} as a
        on t.account_id = a.account_id
    left join {{ ref('stg_customers_kyc') }} as c
        on t.customer_id = c.customer_id
)

select
    *,
    (coalesce(amount_aed, 0) >= 50000) as is_high_value_aml_flag
from enriched

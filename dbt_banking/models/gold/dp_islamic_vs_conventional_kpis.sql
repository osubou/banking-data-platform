{{
    config(
        materialized='table',
        table_type='iceberg',
        format='parquet',
        tags=['gold', 'data_product', 'finance_sharia']
    )
}}

with txns_by_book as (
    select
        t.transaction_date,
        case
            when a.account_type = 'ISLAMIC_MUDARABAH' then 'ISLAMIC'
            when a.account_type = 'CRYPTO_WALLET' then 'CRYPTO'
            else 'CONVENTIONAL'
        end as banking_book,
        t.customer_id,
        t.amount_aed,
        t.fee_amount_aed
    from {{ ref('int_transactions_enriched') }} as t
    inner join {{ ref('stg_accounts') }} as a
        on t.account_id = a.account_id
    where t.status = 'POSTED'
)

select
    cast(transaction_date as date) as report_date,
    cast(banking_book as varchar) as banking_book,
    cast(count(*) as bigint) as posted_txn_count,
    cast(count(distinct customer_id) as bigint) as active_customers,
    cast(round(sum(amount_aed), 2) as decimal(18, 2)) as total_volume_aed,
    cast(round(sum(fee_amount_aed), 2) as decimal(18, 2)) as total_fees_aed
from txns_by_book
group by transaction_date, banking_book

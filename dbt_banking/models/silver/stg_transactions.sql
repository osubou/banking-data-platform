with ranked as (
    select
        trim(transaction_id) as transaction_id,
        trim(account_id) as account_id,
        trim(customer_id) as customer_id,
        upper(trim(transaction_type)) as transaction_type,
        upper(trim(channel)) as channel,
        upper(trim(direction)) as direction,
        cast(amount as decimal(18, 2)) as amount,
        cast(coalesce(fee_amount, 0) as decimal(18, 2)) as fee_amount,
        upper(trim(currency)) as currency,
        upper(trim(status)) as status,
        coalesce(upper(trim(merchant_category)), 'UNSPECIFIED') as merchant_category,
        transaction_ts,
        cast(transaction_ts as date) as transaction_date,
        date_format(transaction_ts, '%Y-%m') as transaction_month,
        _batch_date,
        _ingested_at,
        _source_system,
        _source_file,
        row_number() over (
            partition by trim(transaction_id)
            order by _batch_date desc, _ingested_at desc
        ) as _rn
    from {{ source('bronze_core_banking', 'transactions') }}
    where transaction_id is not null
)

select
    transaction_id,
    account_id,
    customer_id,
    transaction_type,
    channel,
    direction,
    amount,
    fee_amount,
    cast(amount + fee_amount as decimal(18, 2)) as gross_amount,
    currency,
    status,
    merchant_category,
    transaction_ts,
    transaction_date,
    transaction_month,
    _batch_date,
    _ingested_at,
    _source_system,
    _source_file
from ranked
where _rn = 1

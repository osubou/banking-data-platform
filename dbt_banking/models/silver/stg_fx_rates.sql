with ranked as (
    select
        try_cast(substr(trim(rate_date), 1, 10) as date) as rate_date,
        upper(trim(base_currency)) as base_currency,
        upper(trim(quote_currency)) as quote_currency,
        cast(try_cast(rate_to_aed as double) as decimal(18, 6)) as rate_to_aed,
        cast(try_cast(rate_to_usd as double) as decimal(18, 6)) as rate_to_usd,
        updated_at,
        _batch_date,
        _ingested_at,
        row_number() over (
            partition by
                try_cast(substr(trim(rate_date), 1, 10) as date),
                upper(trim(base_currency)),
                upper(trim(quote_currency))
            order by _batch_date desc, updated_at desc, _ingested_at desc
        ) as _rn
    from {{ source('bronze_core_banking', 'fx_rates') }}
    where try_cast(rate_to_aed as double) > 0
)

select
    rate_date,
    base_currency,
    quote_currency,
    rate_to_aed,
    rate_to_usd,
    updated_at,
    _batch_date,
    _ingested_at
from ranked
where _rn = 1

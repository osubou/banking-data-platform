with cleaned_accounts as (
    select
        trim(account_id) as account_id,
        trim(customer_id) as customer_id,
        nullif(upper(regexp_replace(trim(iban), '\s+', '')), '') as iban,
        upper(trim(account_type)) as account_type,
        upper(trim(currency)) as currency,
        upper(trim(account_status)) as account_status,
        cast(current_balance as decimal(18, 2)) as current_balance,
        try_cast(substr(trim(opened_at), 1, 10) as date) as opened_at,
        updated_at,
        _batch_date,
        _ingested_at,
        _source_system,
        _source_file,
        row_number() over (partition by account_id order by _batch_date desc, updated_at desc, _ingested_at desc) as _rn
    from {{ source('bronze_core_banking', 'accounts') }}
    where account_id is not null
)

select
    account_id,
    customer_id,
    iban,
    (iban is null) as is_iban_missing,
    case
        when iban is null then false
        else regexp_like(iban, '^AE[0-9]{21}$')
    end as is_valid_uae_iban,
    account_type,
    currency,
    account_status,
    current_balance,
    opened_at,
    updated_at,
    _batch_date,
    _ingested_at,
    _source_system,
    _source_file
from cleaned_accounts
where _rn = 1

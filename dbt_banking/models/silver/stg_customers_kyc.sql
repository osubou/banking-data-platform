with ranked as (
    select
        trim(customer_id) as customer_id,
        trim(full_name) as full_name,
        upper(trim(nationality)) as nationality,
        trim(emirate) as emirate,
        upper(trim(segment)) as segment,
        upper(trim(aml_risk_rating)) as aml_risk_rating,
        upper(trim(kyc_status)) as kyc_status,
        try_cast(substr(trim(onboarding_date), 1, 10) as date) as onboarding_date,
        updated_at,
        _batch_date,
        _ingested_at,
        _source_system,
        _source_file,
        row_number() over (
            partition by trim(customer_id)
            order by _batch_date desc, updated_at desc, _ingested_at desc
        ) as _rn
    from {{ source('bronze_core_banking', 'customers_kyc') }}
    where customer_id is not null
)

select
    customer_id,
    full_name,
    nationality,
    emirate,
    segment,
    aml_risk_rating,
    kyc_status,
    onboarding_date,
    updated_at,
    _batch_date,
    _ingested_at,
    _source_system,
    _source_file
from ranked
where _rn = 1

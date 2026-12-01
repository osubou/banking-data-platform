with ordered_versions as (
    select
        customer_id,
        dbt_valid_from,
        dbt_valid_to,
        lead(dbt_valid_from) over (
            partition by customer_id
            order by dbt_valid_from
        ) as next_valid_from,
        count_if(dbt_valid_to is null) over (
            partition by customer_id
        ) as active_versions_count
    from {{ ref('snp_customers_kyc') }}
)

select
    customer_id,
    cast(dbt_valid_from as varchar) as dbt_valid_from,
    cast(dbt_valid_to as varchar) as dbt_valid_to,
    cast(next_valid_from as varchar) as next_valid_from,
    active_versions_count
from ordered_versions
where
    active_versions_count <> 1
    or (
        next_valid_from is not null
        and (dbt_valid_to is null or dbt_valid_to > next_valid_from)
    )

with active_kyc as (
    select customer_id
    from {{ ref('snp_customers_kyc') }}
    where dbt_valid_to is null
),

gold_c360 as (
    select customer_id
    from {{ ref('dp_customer_360') }}
)

select
    coalesce(k.customer_id, g.customer_id) as customer_id,
    case
        when g.customer_id is null then 'MISSING_IN_GOLD_C360'
        when k.customer_id is null then 'ORPHAN_IN_GOLD_C360'
    end as discrepancy_type
from active_kyc as k
full outer join gold_c360 as g
    on k.customer_id = g.customer_id
where
    k.customer_id is null
    or g.customer_id is null

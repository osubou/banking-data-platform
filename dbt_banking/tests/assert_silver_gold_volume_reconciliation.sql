with silver_total as (
    select cast(round(coalesce(sum(amount_aed), 0), 2) as decimal(18, 2)) as total_aed
    from {{ ref('int_transactions_enriched') }}
    where
        status = 'POSTED'
        and not is_orphan_account
),

gold_total as (
    select cast(round(coalesce(sum(total_volume_aed), 0), 2) as decimal(18, 2)) as total_aed
    from {{ ref('dp_islamic_vs_conventional_kpis') }}
)

select
    s.total_aed as silver_total_aed,
    g.total_aed as gold_total_aed,
    abs(s.total_aed - g.total_aed) as diff_aed
from silver_total as s
cross join gold_total as g
where abs(s.total_aed - g.total_aed) > cast(0.00 as decimal(18, 2))

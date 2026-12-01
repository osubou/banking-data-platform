{% snapshot snp_customers_kyc %}

{{
    config(
        unique_key='customer_id',
        strategy='check',
        check_cols=['full_name', 'emirate', 'segment', 'aml_risk_rating', 'kyc_status'],
        invalidate_hard_deletes=True,
        table_type='iceberg',
        format='parquet'
    )
}}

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
    _ingested_at
from {{ ref('stg_customers_kyc') }}

{% endsnapshot %}
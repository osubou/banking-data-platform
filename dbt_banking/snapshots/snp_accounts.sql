{% snapshot snp_accounts %}

{{
    config(
        unique_key='account_id',
        strategy='check',
        check_cols=['iban', 'account_type', 'account_status', 'currency'],
        invalidate_hard_deletes=True,
        table_type='iceberg',
        format='parquet'
    )
}}

select
    account_id,
    customer_id,
    iban,
    is_iban_missing,
    is_valid_uae_iban,
    account_type,
    currency,
    account_status,
    current_balance,
    opened_at,
    updated_at,
    _batch_date,
    _ingested_at
from {{ ref('stg_accounts') }}

{% endsnapshot %}
select
    id,
    user_id,
    account_id,
    import_batch_id,
    transaction_date,
    direction,
    amount,
    currency,
    description_clean,
    reference_number,
    category_id,
    categorisation_source,
    is_transfer,
    created_at
from {{ source('finpath_oltp', 'financial_transactions') }}

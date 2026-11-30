select
    id,
    user_id,
    name,
    account_type,
    institution_name,
    masked_account_number,
    currency,
    opening_balance,
    opening_balance_date,
    is_active,
    created_at,
    updated_at
from {{ source('finpath_oltp', 'financial_accounts') }}

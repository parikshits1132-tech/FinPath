select
    id,
    user_id,
    secured_asset_id,
    name,
    liability_type,
    principal_outstanding,
    interest_rate_annual,
    emi_amount,
    currency,
    as_of_date,
    created_at
from {{ source('finpath_oltp', 'liabilities') }}

select
    id,
    user_id,
    name,
    asset_class,
    current_value,
    currency,
    valuation_date,
    created_at
from {{ source('finpath_oltp', 'assets') }}

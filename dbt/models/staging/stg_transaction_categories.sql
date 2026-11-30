select
    id,
    user_id,
    parent_id,
    name,
    kind,
    is_system,
    created_at
from {{ source('finpath_oltp', 'transaction_categories') }}

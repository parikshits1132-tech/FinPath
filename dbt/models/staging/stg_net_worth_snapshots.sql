select
    id,
    user_id,
    snapshot_month,
    currency,
    accounts_cash_total,
    accounts_debt_total,
    assets_total,
    liabilities_total,
    total_assets,
    total_liabilities,
    net_worth,
    is_estimated,
    is_incremental,
    computed_at
from {{ source('finpath_oltp', 'net_worth_snapshots') }}

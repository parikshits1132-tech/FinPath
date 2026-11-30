with snapshots as (

    select *
    from {{ ref('stg_net_worth_snapshots') }}

)

select
    s.user_id,
    s.snapshot_month,
    d.year,
    d.month,
    d.quarter,
    d.year_month,
    s.accounts_cash_total,
    s.accounts_debt_total,
    s.assets_total,
    s.liabilities_total,
    s.total_assets,
    s.total_liabilities,
    s.net_worth,
    s.is_estimated,
    s.is_incremental,
    s.computed_at
from snapshots s
join {{ ref('dim_date') }} d
    on d.date_day = s.snapshot_month

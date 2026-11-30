with transactions as (

    select *
    from {{ ref('stg_financial_transactions') }}
    -- Own-account and credit-card bill payments are excluded from cash flow.
    where is_transfer = false

),

monthly as (

    select
        t.user_id,
        date_trunc('month', t.transaction_date)::date as month_start,
        t.category_id,
        c.name as category_name,
        c.kind as category_kind,
        sum(case when t.direction = 'credit' then t.amount else 0 end) as credit_amount,
        sum(case when t.direction = 'debit' then t.amount else 0 end) as debit_amount,
        sum(case when t.direction = 'credit' then t.amount else -t.amount end) as net_amount,
        count(*) as transaction_count
    from transactions t
    left join {{ ref('stg_transaction_categories') }} c
        on c.id = t.category_id
    group by 1, 2, 3, 4, 5

)

select
    m.user_id,
    m.month_start,
    d.year,
    d.month,
    d.quarter,
    d.year_month,
    m.category_id,
    m.category_name,
    m.category_kind,
    m.credit_amount,
    m.debit_amount,
    m.net_amount,
    m.transaction_count
from monthly m
join {{ ref('dim_date') }} d
    on d.date_day = m.month_start

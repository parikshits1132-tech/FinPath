with date_spine as (

    select generate_series(
        '2015-01-01'::date,
        '2035-12-31'::date,
        interval '1 day'
    )::date as date_day

)

select
    date_day,
    extract(year from date_day)::int as year,
    extract(month from date_day)::int as month,
    to_char(date_day, 'Mon') as month_short,
    trim(to_char(date_day, 'Month')) as month_name,
    extract(quarter from date_day)::int as quarter,
    extract(day from date_day)::int as day_of_month,
    to_char(date_day, 'YYYY-MM') as year_month,
    date_trunc('month', date_day)::date as month_start,
    (date_day = date_trunc('month', date_day)::date) as is_month_start
from date_spine

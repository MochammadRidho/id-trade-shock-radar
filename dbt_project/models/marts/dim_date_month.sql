with dates as (
    select period_date from {{ ref('int_partner_monthly_clean') }}
    union
    select period_date from {{ ref('int_commodity_pv_paired') }}
    union
    select period_date from {{ ref('stg_price_indices') }} where period_type = 'monthly' and period_date is not null
    union
    select period_date from {{ ref('int_logistics_monthly_clean') }}
)

select
    period_date,
    year(period_date) as year_num,
    month(period_date) as month_num,
    quarter(period_date) as quarter_num,
    strftime(period_date, '%Y-%m') as year_month,
    strftime(period_date, '%Y') || '-Q' || cast(quarter(period_date) as varchar) as year_quarter
from dates
order by period_date
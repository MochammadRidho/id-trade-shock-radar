with base as (
    select
        period_date,
        flow,
        commodity_scope,
        partner_key,
        partner_name_clean,
        region_group,
        is_residual_other,
        sum(value_usd_mn) as value_usd_mn
    from {{ ref('int_partner_monthly_clean') }}
    group by 1, 2, 3, 4, 5, 6, 7
),

with_shares as (
    select
        *,
        sum(value_usd_mn) over (partition by period_date, flow, commodity_scope) as total_slice_usd_mn,
        100.0 * value_usd_mn / nullif(sum(value_usd_mn) over (partition by period_date, flow, commodity_scope), 0) as partner_share_pct
    from base
)

select
    md5(concat_ws('|', cast(cur.period_date as varchar), cur.flow, cur.commodity_scope, cur.partner_key)) as trade_key,
    cur.period_date,
    cur.flow,
    cur.commodity_scope,
    cur.partner_key,
    cur.partner_name_clean,
    cur.region_group,
    cur.is_residual_other,
    cur.value_usd_mn,
    cur.total_slice_usd_mn,
    cur.partner_share_pct,
    mom.value_usd_mn as prev_month_usd_mn,
    100.0 * (cur.value_usd_mn - mom.value_usd_mn) / nullif(mom.value_usd_mn, 0) as mom_pct,
    yoy.value_usd_mn as prev_year_usd_mn,
    100.0 * (cur.value_usd_mn - yoy.value_usd_mn) / nullif(yoy.value_usd_mn, 0) as yoy_pct
from with_shares cur
left join with_shares mom
    on cur.flow = mom.flow
   and cur.commodity_scope = mom.commodity_scope
   and cur.partner_key = mom.partner_key
   and cur.period_date = mom.period_date + interval '1 month'
left join with_shares yoy
    on cur.flow = yoy.flow
   and cur.commodity_scope = yoy.commodity_scope
   and cur.partner_key = yoy.partner_key
   and cur.period_date = yoy.period_date + interval '12 months'

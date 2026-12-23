with base as (
    select
        period_date,
        entity_type,
        flow,
        commodity_scope,
        entity_name_clean,
        region_island,
        is_residual_other,
        sum(value_usd_mn) as value_usd_mn
    from {{ ref('int_logistics_monthly_clean') }}
    group by 1, 2, 3, 4, 5, 6, 7
)

select
    md5(concat_ws('|', cast(period_date as varchar), entity_type, flow, commodity_scope, lower(region_island), lower(entity_name_clean))) as logistics_key,
    *,
    100.0 * value_usd_mn / nullif(sum(value_usd_mn) over (partition by period_date, entity_type, flow, commodity_scope), 0) as entity_share_pct
from base
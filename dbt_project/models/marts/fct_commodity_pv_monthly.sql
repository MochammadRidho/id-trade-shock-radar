with base as (
    select
        period_date,
        commodity_scope,
        commodity_key,
        commodity_name_clean,
        value_usd_mn,
        weight_k_ton,
        unit_value_usd_per_ton,
        match_status
    from {{ ref('int_commodity_pv_paired') }}
)

select
    md5(concat_ws('|', cast(cur.period_date as varchar), cur.commodity_scope, cur.commodity_key)) as pv_key,
    cur.period_date,
    cur.commodity_scope,
    cur.commodity_key,
    cur.commodity_name_clean,
    cur.match_status,
    cur.value_usd_mn,
    cur.weight_k_ton,
    cur.unit_value_usd_per_ton,
    yoy.value_usd_mn as prev_year_value_usd_mn,
    yoy.weight_k_ton as prev_year_weight_k_ton,
    yoy.unit_value_usd_per_ton as prev_year_uv_usd_per_ton,
    case when cur.value_usd_mn > 0 and yoy.value_usd_mn > 0
         then ln(cur.value_usd_mn) - ln(yoy.value_usd_mn) end as ln_value_yoy,
    case when cur.unit_value_usd_per_ton > 0 and yoy.unit_value_usd_per_ton > 0
         then ln(cur.unit_value_usd_per_ton) - ln(yoy.unit_value_usd_per_ton) end as ln_uv_yoy,
    case when cur.weight_k_ton > 0 and yoy.weight_k_ton > 0
         then ln(cur.weight_k_ton) - ln(yoy.weight_k_ton) end as ln_weight_yoy,
    100.0 * (cur.value_usd_mn - yoy.value_usd_mn) / nullif(yoy.value_usd_mn, 0) as value_yoy_pct
from base cur
left join base yoy
    on cur.commodity_scope = yoy.commodity_scope
   and cur.commodity_key = yoy.commodity_key
   and cur.period_date = yoy.period_date + interval '12 months'
   
with val as (
    select
        period_date,
        commodity_scope,
        lower(commodity_name_clean) as commodity_norm,
        commodity_name_clean,
        value_num as value_usd_mn
    from {{ ref('stg_commodity_pv') }}
    where role = 'pv_value'
      and period_type = 'monthly'
      and period_date is not null
      and not is_subtotal_row
),

wt as (
    select
        period_date,
        commodity_scope,
        lower(commodity_name_clean) as commodity_norm,
        commodity_name_clean,
        value_num as weight_k_ton
    from {{ ref('stg_commodity_pv') }}
    where role = 'pv_weight'
      and period_type = 'monthly'
      and period_date is not null
      and not is_subtotal_row
)

select
    coalesce(v.period_date, w.period_date) as period_date,
    coalesce(v.commodity_scope, w.commodity_scope) as commodity_scope,
    md5(concat_ws('|', coalesce(v.commodity_scope, w.commodity_scope), coalesce(v.commodity_norm, w.commodity_norm))) as commodity_key,
    coalesce(v.commodity_name_clean, w.commodity_name_clean) as commodity_name_clean,
    v.value_usd_mn,
    w.weight_k_ton,
    case
        when v.value_usd_mn > 0 and w.weight_k_ton > 0
            then (v.value_usd_mn * 1000.0) / w.weight_k_ton
        else null
    end as unit_value_usd_per_ton,
    case
        when v.period_date is not null and w.period_date is not null then 'matched'
        when v.period_date is not null then 'value_only'
        else 'weight_only'
    end as match_status
from val v
full outer join wt w
    on v.period_date = w.period_date
   and v.commodity_scope = w.commodity_scope
   and v.commodity_norm = w.commodity_norm
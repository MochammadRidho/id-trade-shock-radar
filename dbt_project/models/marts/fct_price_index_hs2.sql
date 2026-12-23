with base as (
    select
        period_date,
        flow,
        var_id,
        role,
        hs2_code,
        hs2_label_clean,
        index_value
    from {{ ref('stg_price_indices') }}
    where period_type = 'monthly'
      and period_date is not null
      and index_value is not null
)

select
    md5(concat_ws('|', cast(cur.period_date as varchar), cast(cur.var_id as varchar), coalesce(cur.hs2_code, cur.hs2_label_clean))) as idx_key,
    cur.period_date,
    cur.flow,
    cur.var_id,
    cur.role,
    cur.hs2_code,
    cur.hs2_label_clean,
    cur.index_value,
    100.0 * (cur.index_value - yoy.index_value) / nullif(yoy.index_value, 0) as index_yoy_pct
from base cur
left join base yoy
    on cur.var_id = yoy.var_id
   and coalesce(cur.hs2_code, cur.hs2_label_clean) = coalesce(yoy.hs2_code, yoy.hs2_label_clean)
   and cur.period_date = yoy.period_date + interval '12 months'
   
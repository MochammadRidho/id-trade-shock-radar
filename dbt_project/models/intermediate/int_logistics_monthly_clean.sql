select
    period_date,
    year_num,
    month_num,
    var_id,
    entity_type,
    flow,
    commodity_scope,
    entity_name_clean,
    region_island,
    is_residual_other,
    value_usd_k,
    value_usd_mn
from {{ ref('stg_logistics_geo') }}
where period_type = 'monthly'
  and period_date is not null
  and not is_subtotal_row
  and value_usd_mn is not null
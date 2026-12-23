select
    period_date,
    year_num,
    month_num,
    var_id,
    flow,
    commodity_scope,
    md5(lower(partner_name_clean)) as partner_key,
    partner_name_clean,
    partner_granularity,
    case
        when is_residual_other then 'Residual / Others'
        else region_group_raw
    end as region_group,
    is_residual_other,
    value_usd_k,
    value_usd_mn
from {{ ref('stg_partner_trade') }}
where period_type = 'monthly'
  and period_date is not null
  and not is_subtotal_row
  and value_usd_mn is not null